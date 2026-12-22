"""The keystore (keystore.py): new keys are plain files; a key file Skill 0.4.3 or earlier
encrypted is converted when it is opened; and each way that fails has its reason. The keychain
is the suites' stand-in."""

import json
import os
import stat
import sys

import keystore
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from suite import Keychain, encrypt_key
from symposium_data.auth import PublicKeys

SERVER = "server:1"
ACCOUNT = f"{SERVER}/demo/lyra"
PLAIN = b"-----BEGIN PRIVATE KEY-----"


@pytest.fixture
def chain(tmp_path, monkeypatch):
    chain = Keychain(tmp_path / "keychain")
    monkeypatch.setenv("SYMPOSIUM_TEST_KEYCHAIN", str(chain.folder))
    return chain


@pytest.fixture
def store(tmp_path, chain):
    return keystore.Keystore(SERVER, root=tmp_path / "keys")


@pytest.fixture
def encrypted(store):
    """lyra's key in demo, encrypted. -> (its file, its bytes, its public JWK)"""
    jwk = store.create("demo", "lyra")
    path = store.paths("demo", "lyra")[0]
    return path, encrypt_key(path), jwk


def owner_only(path):
    # Windows has no such mode bits: the user profile's permissions hold there
    return os.name == "nt" or stat.S_IMODE(path.stat().st_mode) == 0o600


def names(path):
    return sorted(p.name for p in path.parent.iterdir())


def test_new_keys_are_plain_and_never_load_keyring(store, monkeypatch):
    monkeypatch.setitem(sys.modules, "keyring", None)  # importing it now fails
    jwk = store.create("demo", "lyra")
    path = store.paths("demo", "lyra")[0]
    assert store.create("demo", "lyra") == jwk  # kept unless replaced
    assert path.read_bytes().startswith(PLAIN) and owner_only(path)
    assert store.handles("demo") == ["lyra"] and store.handles("admin") == []
    assert keystore.thumbprint(jwk) == PublicKeys().thumbprint(jwk)
    assert PublicKeys().verify(jwk, b"n", store.sign("demo", "lyra", b"n"))
    staged = store.stage("demo", "lyra")
    assert PublicKeys().verify(staged, b"n", store.sign_staged("demo", "lyra", b"n"))
    store.discard("demo", "lyra")
    new = store.create("demo", "lyra", replace=True)
    assert new != jwk and owner_only(path)
    assert PublicKeys().verify(new, b"n", store.sign("demo", "lyra", b"n"))


def test_an_encrypted_key_is_converted_the_first_time_it_is_opened(
    store, encrypted, chain
):
    path, _, jwk = encrypted
    chain.answer({ACCOUNT: Keychain.PASSPHRASE})
    assert PublicKeys().verify(jwk, b"n", store.sign("demo", "lyra", b"n"))
    assert path.read_bytes().startswith(PLAIN) and owner_only(path)
    assert store.public_jwk("demo", "lyra") == jwk
    assert names(path) == ["lyra.ed25519.pem", "lyra.pub.jwk"]
    assert chain.lookups() == [ACCOUNT]
    assert PublicKeys().verify(jwk, b"n", store.sign("demo", "lyra", b"n"))
    assert chain.lookups() == [ACCOUNT]  # plain now: the keychain is not asked again


def another_key_type() -> bytes:
    return X25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(Keychain.PASSPHRASE.encode()),
    )


FAILURES = {
    "cancelled": (Keychain.CANCELLED, None, keystore.RETRY_UNLOCK),
    "no prompt possible": (
        {"*": {"error": "User interaction is not allowed."}},
        None,
        keystore.RETRY_UNLOCK,
    ),
    "an error of several lines": (
        {"*": {"error": "Denied.\n  Try later.\n"}},
        None,
        keystore.RETRY_UNLOCK,
    ),
    "no keychain here": (None, None, keystore.RETRY_UNLOCK),
    "no entry": (Keychain.MISSING, None, keystore.NO_VALID_PASSPHRASE),
    "an empty entry": ({"*": ""}, None, keystore.NO_VALID_PASSPHRASE),
    "a wrong passphrase": (
        {"*": "another-passphrase"},
        None,
        keystore.NO_VALID_PASSPHRASE,
    ),
    "not an Ed25519 key": (
        Keychain.OPENS,
        another_key_type,
        keystore.NO_VALID_PASSPHRASE,
    ),
    "damaged past the header": (
        Keychain.OPENS,
        lambda: keystore.ENCRYPTED + b"\nnot a key\n",
        keystore.NO_VALID_PASSPHRASE,
    ),
}


@pytest.mark.parametrize("case", FAILURES)
def test_a_failed_conversion_gives_its_reason_and_leaves_the_file(
    store, encrypted, chain, monkeypatch, case
):
    answers, content, reason = FAILURES[case]
    path, data, _ = encrypted
    if content is not None:
        data = content()
        path.write_bytes(data)
    if answers is None:
        monkeypatch.setitem(sys.modules, "keyring", None)
    else:
        chain.answer(answers)
    with pytest.raises(keystore.KeystoreError) as raised:
        store.convert_encrypted_key(path, data, "demo", "lyra")
    e = raised.value
    assert e.reason == reason and e.detail and "\n" not in e.detail
    assert (e.server_id, e.scope, e.handle) == (SERVER, "demo", "lyra")
    assert path.read_bytes() == data
    assert names(path) == ["lyra.ed25519.pem", "lyra.pub.jwk"]
    for secret in (Keychain.PASSPHRASE, "another-passphrase"):
        assert secret not in f"{e} {e.detail}"


def test_a_key_that_cannot_be_rewritten_still_opens(
    store, encrypted, chain, monkeypatch
):
    path, data, jwk = encrypted
    chain.answer(Keychain.OPENS)

    def full(*_args, **_kwargs):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as m:
        m.setattr(keystore.tempfile, "mkstemp", full)
        assert PublicKeys().verify(jwk, b"n", store.sign("demo", "lyra", b"n"))
    with monkeypatch.context() as m:
        m.setattr(keystore.os, "replace", full)
        assert PublicKeys().verify(jwk, b"n", store.sign("demo", "lyra", b"n"))
    assert path.read_bytes() == data
    assert names(path) == ["lyra.ed25519.pem", "lyra.pub.jwk"]
    store.sign("demo", "lyra", b"n")  # the next use converts it
    assert path.read_bytes().startswith(PLAIN)


def test_a_file_another_process_changed_is_kept(store, encrypted, chain):
    path, data, jwk = encrypted
    chain.answer(Keychain.OPENS)
    theirs = keystore.plain_pem(keystore.Ed25519PrivateKey.generate())
    path.write_bytes(theirs)  # rotated since `data` was read
    key = store.convert_encrypted_key(path, data, "demo", "lyra")
    assert PublicKeys().verify(jwk, b"n", keystore.b64u(key.sign(b"n")))
    assert path.read_bytes() == theirs
    assert names(path) == ["lyra.ed25519.pem", "lyra.pub.jwk"]


def test_what_is_wrong_with_a_file_that_is_not_encrypted(store, chain, monkeypatch):
    def error():
        with pytest.raises(keystore.KeystoreError) as raised:
            store.sign("demo", "lyra", b"n")
        return raised.value

    missing = error()
    assert missing.reason is None and "no key for 'lyra'" in str(missing)
    store.create("demo", "lyra")
    path = store.paths("demo", "lyra")[0]
    path.write_bytes(PLAIN + b"\nnot a key\n")
    assert error().reason == keystore.INVALID_KEY_FILE

    def denied(_self):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(type(path), "read_bytes", denied)
    unreadable = error()
    assert unreadable.reason is None
    assert str(path) in str(unreadable) and "Permission denied" in str(unreadable)
    assert chain.log() == []


def test_one_cancel_is_enough(store, encrypted, chain):
    _, data, _ = encrypted
    plain = store.create("demo", "vega")
    handles = ["lyra", *(f"m{n}" for n in range(299))]
    for handle in handles:
        store.paths("demo", handle)[0].write_bytes(data)
    chain.answer(Keychain.CANCELLED)
    for handle in handles:
        with pytest.raises(keystore.KeystoreError) as raised:
            store.sign("demo", handle, b"n")
        assert raised.value.reason == keystore.RETRY_UNLOCK
        assert raised.value.handle == handle
        assert "canceled" in raised.value.detail
    assert chain.lookups() == [ACCOUNT]
    assert PublicKeys().verify(plain, b"n", store.sign("demo", "vega", b"n"))


def test_a_lost_passphrase_does_not_stop_the_next_key(store, encrypted, chain):
    vega = store.create("demo", "vega")
    encrypt_key(store.paths("demo", "vega")[0])
    chain.answer({ACCOUNT: None, "*": Keychain.PASSPHRASE})
    with pytest.raises(keystore.KeystoreError) as raised:
        store.sign("demo", "lyra", b"n")
    assert raised.value.reason == keystore.NO_VALID_PASSPHRASE
    assert PublicKeys().verify(vega, b"n", store.sign("demo", "vega", b"n"))
    assert json.loads(store.paths("demo", "vega")[1].read_text()) == vega
