"""Key storage for the symposium-data CLI. Nobody handles a raw private key.

    ~/.symposium/keys/<server-id>/admin/<handle>.ed25519.pem         a server-level user's key
    ~/.symposium/keys/<server-id>/<community>/<handle>.ed25519.pem   a user's key, per community
    … each with <handle>.pub.jwk beside it (the public JWK, not a secret)

Keys are keyed by the server's id, not its URL: a server reached through a new address is the
same identity domain. `admin` is a privileged name no community takes, so a server-level
user's key and a community user's key never share a directory. A private key is a plain PKCS#8
file, mode 0600, in directories of mode 0700: the same on every operating system.

Skill 0.4.3 and earlier encrypted each key with a passphrase of its own, held in the OS
keychain. `Keystore.convert_encrypted_key` rewrites such a file as a plain one the first time it
is opened, and is the only code that reads a passphrase or loads the `keyring` package. It and
the package are transitional: they go together, once support for those keys ends.

A key that cannot be opened raises a KeystoreError whose `reason` says why; the caller words what
the user should do. Nothing here prints a private key or a passphrase.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import tempfile
from pathlib import Path

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

KEYRING_SERVICE = "symposium-data"
ADMIN_SCOPE = "admin"
ENCRYPTED = b"-----BEGIN ENCRYPTED PRIVATE KEY-----"

# why a key that is here cannot be opened (KeystoreError.reason)
RETRY_UNLOCK = "retry_unlock"  # the keychain did not answer: unlock it and try again
NO_VALID_PASSPHRASE = (
    "no_valid_passphrase"  # it answered, and nothing it holds opens it
)
INVALID_KEY_FILE = "invalid_key_file"  # a plain key file that holds no key


class KeystoreError(Exception):
    """A key that cannot be used. `reason` is one of the three above for a key file that is here
    and cannot be opened, else None (no key, or a file that cannot be read); `detail` is the
    underlying error's text."""

    def __init__(
        self,
        message: str,
        reason: str | None = None,
        server_id: str | None = None,
        scope: str | None = None,
        handle: str | None = None,
        detail: str = "",
    ):
        super().__init__(message)
        self.reason, self.detail = reason, detail
        self.server_id, self.scope, self.handle = server_id, scope, handle


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def thumbprint(jwk: dict) -> str:
    """The RFC 7638 thumbprint of an OKP key: the fingerprint the server reports."""
    canonical = json.dumps(
        {"crv": jwk["crv"], "kty": jwk["kty"], "x": jwk["x"]},
        separators=(",", ":"),
        sort_keys=True,
    )
    return b64u(hashlib.sha256(canonical.encode()).digest())


def plain_pem(key: Ed25519PrivateKey) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def opened(data: bytes, passphrase: bytes | None) -> Ed25519PrivateKey | None:
    """The Ed25519 key a PEM file's bytes hold, or None when they hold none that `passphrase`
    opens."""
    try:
        key = serialization.load_pem_private_key(data, password=passphrase)
    except (ValueError, TypeError, UnsupportedAlgorithm):
        return None
    return key if isinstance(key, Ed25519PrivateKey) else None


class Keystore:
    def __init__(self, server_id: str, root: Path | None = None):
        safe = server_id.replace(":", "_").replace("/", "_")
        self.server_id = server_id
        self.root = (root or Path.home() / ".symposium" / "keys") / safe
        # the keychain's first refusal: it is asked nothing more after one, so a user who
        # cancels its prompt is not prompted again for the next key
        self.refused: str | None = None

    def paths(self, scope: str, handle: str) -> tuple[Path, Path]:
        directory = self.root / scope
        return directory / f"{handle}.ed25519.pem", directory / f"{handle}.pub.jwk"

    def exists(self, scope: str, handle: str) -> bool:
        return self.paths(scope, handle)[0].exists()

    def handles(self, scope: str) -> list[str]:
        directory = self.root / scope
        if not directory.is_dir():
            return []
        return sorted(
            p.name[: -len(".ed25519.pem")] for p in directory.glob("*.ed25519.pem")
        )

    def create(self, scope: str, handle: str, replace: bool = False) -> dict:
        """A new key pair for (scope, handle). -> its public JWK. An existing key is kept
        unless `replace`."""
        if self.exists(scope, handle) and not replace:
            return self.public_jwk(scope, handle)
        jwk = self.stage(scope, handle)
        self.commit(scope, handle)
        return jwk

    def staged_paths(self, scope: str, handle: str) -> tuple[Path, Path]:
        private_path, public_path = self.paths(scope, handle)
        return private_path.with_name(
            private_path.name + ".new"
        ), public_path.with_name(public_path.name + ".new")

    def stage(self, scope: str, handle: str) -> dict:
        """A new key pair beside the current one, for a change the server must accept first
        (registration, rotation). -> its public JWK. `commit` makes it the key; `discard`
        drops it, and the current key is untouched either way until then."""
        private_path, public_path = self.staged_paths(scope, handle)
        private_path.parent.mkdir(parents=True, exist_ok=True)
        for directory in (private_path.parent, self.root, self.root.parent):
            os.chmod(directory, 0o700)
        key = Ed25519PrivateKey.generate()
        pem = plain_pem(key)
        fd = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(pem)
        raw = key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        jwk = {"kty": "OKP", "crv": "Ed25519", "x": b64u(raw)}
        public_path.write_text(json.dumps(jwk))
        return jwk

    def commit(self, scope: str, handle: str):
        staged_private, staged_public = self.staged_paths(scope, handle)
        private_path, public_path = self.paths(scope, handle)
        os.replace(staged_public, public_path)
        os.replace(staged_private, private_path)

    def discard(self, scope: str, handle: str):
        for path in self.staged_paths(scope, handle):
            path.unlink(missing_ok=True)

    def sign_staged(self, scope: str, handle: str, message: bytes) -> str:
        return b64u(
            self.load(self.staged_paths(scope, handle)[0], scope, handle).sign(message)
        )

    def public_jwk(self, scope: str, handle: str) -> dict:
        path = self.paths(scope, handle)[1]
        if not path.exists():
            raise KeystoreError(f"no key for '{handle}' ({scope}) on this machine")
        return json.loads(path.read_text())

    def sign(self, scope: str, handle: str, message: bytes) -> str:
        return b64u(self.private_key(scope, handle).sign(message))

    def private_key(self, scope: str, handle: str) -> Ed25519PrivateKey:
        return self.load(self.paths(scope, handle)[0], scope, handle)

    def load(self, private_path: Path, scope: str, handle: str) -> Ed25519PrivateKey:
        if not private_path.exists():
            raise KeystoreError(f"no key for '{handle}' ({scope}) on this machine")
        try:
            data = private_path.read_bytes()
        except OSError as e:
            raise KeystoreError(
                f"the key file {private_path} cannot be read: {e.strerror or e}",
                None,
                self.server_id,
                scope,
                handle,
                str(e),
            ) from None
        if data.lstrip().startswith(ENCRYPTED):
            return self.convert_encrypted_key(private_path, data, scope, handle)
        key = opened(data, None)
        if key is None:
            raise self.unusable(INVALID_KEY_FILE, scope, handle)
        return key

    def convert_encrypted_key(
        self, private_path: Path, data: bytes, scope: str, handle: str
    ) -> Ed25519PrivateKey:
        """The key in `data`, an encrypted key file's bytes, opened with its passphrase from the
        OS keychain; the file is rewritten as a plain one. On an error the file is untouched.

        NO_VALID_PASSPHRASE takes the keychain's own answer, because its remedy retires the key:
        whenever the keychain did not answer, whatever the platform raised, it is RETRY_UNLOCK."""
        if self.refused is not None:
            raise self.unusable(RETRY_UNLOCK, scope, handle, self.refused)
        try:
            import keyring

            passphrase = keyring.get_password(
                KEYRING_SERVICE, self.account(scope, handle)
            )
        except Exception as e:  # each platform's keychain raises its own errors
            # on one line: a report prints it inside a sentence
            self.refused = " ".join(str(e).split()) or type(e).__name__
            raise self.unusable(RETRY_UNLOCK, scope, handle, self.refused) from None
        if not passphrase:
            raise self.unusable(
                NO_VALID_PASSPHRASE, scope, handle, "the keychain holds no passphrase"
            )
        key = opened(data, passphrase.encode())
        if key is None:
            raise self.unusable(
                NO_VALID_PASSPHRASE, scope, handle, "the passphrase does not open it"
            )
        self.rewrite(private_path, data, plain_pem(key))
        return key

    @staticmethod
    def rewrite(private_path: Path, before: bytes, pem: bytes):
        """Replace the key file, whole or not at all, while it still holds `before`: another
        process may have converted or replaced it. A file that cannot be written stays as it
        is, and its next use converts it."""
        staged = None
        try:
            # mkstemp makes the file 0600, under a name no other process uses
            fd, name = tempfile.mkstemp(
                prefix=f".{private_path.name}.", dir=private_path.parent
            )
            staged = Path(name)
            with os.fdopen(fd, "wb") as fh:
                fh.write(pem)
            if private_path.read_bytes() == before:
                os.replace(staged, private_path)
        except OSError:
            pass
        finally:
            if staged is not None:
                with contextlib.suppress(OSError):
                    staged.unlink(missing_ok=True)

    def unusable(
        self, reason: str, scope: str, handle: str, detail: str = ""
    ) -> KeystoreError:
        return KeystoreError(
            f"the key of '{handle}' ({scope}) cannot be opened: {detail or reason}",
            reason,
            self.server_id,
            scope,
            handle,
            detail,
        )

    def account(self, scope: str, handle: str) -> str:
        return f"{self.server_id}/{scope}/{handle}"
