"""What the CLI reports when the server is not the one it speaks to, runs another
release, or is not operational, against a small local server that answers like one; and
the CLI's own pieces: what it says of a key that cannot be opened, citations, secret files, `--access` and the generated reference."""

import json
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import keystore
import main
import pytest
from suite import CLI_DIR, KEY_UNUSABLE, Keychain, encrypt_key


class FakeServer:
    """Answers /v1/status with `status`, and every other route with a 501."""

    def __init__(self, status: dict):
        payload = json.dumps(status).encode()
        refusal = json.dumps(
            {"detail": "the server is not operational: admin key missing"}
        ).encode()

        class Handler(BaseHTTPRequestHandler):
            def answer(self):
                body, code = (
                    (payload, 200) if self.path == "/v1/status" else (refusal, 501)
                )
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = answer

            def log_message(self, *_args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()


def admin_context(directory: Path, url: str):
    (directory / ".symposium").mkdir()
    (directory / ".symposium" / "context.json").write_text(
        json.dumps(
            {
                "community": "demo",
                "data-server-url": url,
                "handle": "demo-admin",
                "home": None,
                "server_id": "fake",
            }
        )
    )


@pytest.mark.parametrize("api", ["2", None])
def test_a_server_speaking_another_api_version_is_refused(cli, tmp_path, api):
    fake = FakeServer({"api": api, "server_id": "fake", "mode": "operational"})
    try:
        admin_context(tmp_path, fake.url)
        code, out = cli(tmp_path, "users", "list")
    finally:
        fake.close()
    assert code == 1
    assert "API version 1" in out["error"] and f"speaks version {api}" in out["error"]
    assert "development checkout" in out["error"]  # no compat.json outside the bundle


def test_a_non_operational_server_is_reported_with_its_reason(cli, tmp_path):
    fake = FakeServer(
        {
            "api": "1",
            "server_id": "fake",
            "mode": "non-operational",
            "reason": "admin key missing",
        }
    )
    try:
        admin_context(tmp_path, fake.url)
        code, out = cli(tmp_path, "communities", "list")
        status = cli.ok(tmp_path, "status")
    finally:
        fake.close()
    assert code == 1 and out["status"] == 501
    assert "admin key missing" in out["error"]
    assert "/symposium admin-config" in out["error"] and "root key" in out["error"]
    assert status["mode"] == "non-operational"  # status answers in either mode


def test_a_server_of_another_release_is_refused(monkeypatch):
    """A bundle names the data server it was built for: a server of another release line
    answers with which skill it needs."""
    assert main.same_release("0.2.0", "0.2.3") is True
    assert main.same_release("0.2.0", "0.1.2") is False
    assert main.same_release("development checkout", "0.1.2") is None
    fake = FakeServer(
        {"api": "1", "version": "0.1.2", "server_id": "fake", "mode": "operational"}
    )
    monkeypatch.setattr(main, "image_version", lambda: "0.2.0")
    try:
        server = main.DataServer(fake.url, "demo")
        with pytest.raises(main.CommandError, match="runs version 0.1.2") as refused:
            server.users("demo")
    finally:
        fake.close()
    assert "skill released for data server 0.1.2" in str(refused.value)


def test_access_values_take_the_three_collection_forms():
    parse = main.rbac.parse_access
    assert parse("community-member:*") == {
        "role": "community-member",
        "collections": ["*"],
    }
    assert parse("community-member:") == {"role": "community-member", "collections": []}
    assert parse("community-observer:c1,c2") == {
        "role": "community-observer",
        "collections": ["c1", "c2"],
    }
    assert parse("gate-keeper") == {"role": "gate-keeper", "collections": None}
    for bad in ("community-member", "gate-keeper:*", "researcher", "admin"):
        with pytest.raises(main.rbac.AccessError):
            parse(bad)
    with pytest.raises(main.rbac.AccessError, match=r"<role>:\*"):
        parse("community-observer")


def test_usage_errors_are_json_too(cli, tmp_path):
    code, out = cli(tmp_path, "purge")
    assert code == 1 and "--cite" in out["error"] and out["usage"].startswith("usage:")


URL = "https://data.example.org"
REASONS = [
    keystore.RETRY_UNLOCK,
    keystore.NO_VALID_PASSPHRASE,
    keystore.INVALID_KEY_FILE,
]


@pytest.mark.parametrize("scope", ["demo", "admin"])
@pytest.mark.parametrize("reason", REASONS)
def test_a_key_problem_says_what_to_do_by_its_reason(reason, scope):
    error = keystore.KeystoreError("m", reason, "s", scope, "lyra", "User canceled")
    problem = main.key_problem(error, URL)
    said = str(problem)
    assert problem.report() == {"error": said, "key_error": reason}
    assert "lyra" in said and URL in said and "\n" not in said
    assert "`/symposium setup --invite-file <file>`" in said
    if scope == "admin":
        assert "(server-level)" in said and "in admin" not in said
        assert "rebind-key --handle lyra --server --out <file>" in said
        assert f"admin-config --handle lyra --data-server-url {URL} --new-key" in said
    else:
        assert f"in demo on {URL}" in said
        assert "rebind-key --handle lyra --community demo --out <file>" in said
    if reason == keystore.RETRY_UNLOCK:
        assert "Run the command again, and unlock the keychain" in said
        assert "(User canceled)" in said and "Retrying will not help" not in said
    else:
        assert "Retrying will not help" in said and "Run the command again" not in said
        damaged = reason == keystore.INVALID_KEY_FILE
        assert ("the key file is damaged" in said) == damaged
        assert ("its passphrase is missing" in said) != damaged


def test_an_error_with_no_reason_keeps_its_own_message():
    problem = main.key_problem(keystore.KeystoreError("no key here"), URL)
    assert problem.report() == {"error": "no key here"}


class ChallengeServer:
    """Answers `/v1/status` as an operational server and gives challenges; a registration
    drops the connection, or answers `refusal`."""

    def __init__(self, refusal: tuple | None = None):
        status = {"api": main.API_VERSION, "mode": "operational", "server_id": "fake"}
        registrations = self.registrations = []

        class Handler(BaseHTTPRequestHandler):
            def answer(self, code, body):
                payload = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                self.answer(200, status)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.path == "/v1/registrations":
                    registrations.append(self.path)
                    if refusal is None:
                        self.close_connection = True
                        return
                    self.answer(*refusal)
                else:
                    self.answer(200, {"nonce": "n"})

            def log_message(self, *_args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()


@pytest.fixture
def locked(tmp_path, monkeypatch):
    """lyra's session in demo, in the working directory, with an encrypted key.
    -> (its key file, the keychain, a function that points the session at a server)"""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    chain = Keychain(tmp_path / "keychain")
    monkeypatch.setenv("SYMPOSIUM_TEST_KEYCHAIN", str(chain.folder))
    store = keystore.Keystore("fake")
    store.create("demo", "lyra")
    path = store.paths("demo", "lyra")[0]
    encrypt_key(path)
    invite = tmp_path / "lyra.invite"
    invite.write_text(json.dumps({"invite": "secret"}))

    def at(url: str):
        folder = tmp_path / ".symposium"
        folder.mkdir(exist_ok=True)
        (folder / "context.json").write_text(
            json.dumps(
                {
                    "community": "demo",
                    "data-server-url": url,
                    "handle": "lyra",
                    "home": "demo",
                    "server_id": "fake",
                    "invite_file": str(invite),
                }
            )
        )

    return path, chain, at


@pytest.mark.parametrize("reason", Keychain.REFUSALS)
def test_a_signed_in_command_reports_its_key_and_exits_4(locked, capsys, reason):
    path, chain, at = locked
    chain.answer(Keychain.REFUSALS[reason])
    before = path.read_bytes()
    server = ChallengeServer()
    try:
        at(server.url)
        code = main.main(["owner", "whoami"])
    finally:
        server.close()
    out = json.loads(capsys.readouterr().out)
    assert code == KEY_UNUSABLE and out["key_error"] == reason
    assert "lyra in demo" in out["error"] and server.url in out["error"]
    assert path.read_bytes() == before


@pytest.mark.parametrize("reason", Keychain.REFUSALS)
def test_joining_over_an_unusable_key_reports_a_server_that_drops_out(
    locked, capsys, reason
):
    path, chain, at = locked
    chain.answer(Keychain.REFUSALS[reason])
    before = path.read_bytes()
    server = ChallengeServer()
    try:
        at(server.url)
        code = main.main(["owner", "register"])
    finally:
        server.close()
    out = json.loads(capsys.readouterr().out)
    assert server.registrations  # it went on to join
    assert code == 1 and "key_error" not in out and "status" not in out
    assert path.read_bytes() == before
    assert sorted(p.name for p in path.parent.iterdir()) == [
        "lyra.ed25519.pem",
        "lyra.pub.jwk",
    ]


def test_citations_and_file_ids_name_a_version():
    file_id = "0b4f1c2e-1111-4a5b-9c8d-123456789abc"
    assert main.parse_ref(f"symposium-data:{file_id}@v3", None) == (file_id, "3")
    assert main.parse_ref(file_id, None) == (file_id, "latest")
    assert main.parse_ref(file_id, "2") == (file_id, "2")
    for bad, version in (("not-a-ref", None), (f"symposium-data:{file_id}@v3", "2")):
        with pytest.raises(main.CommandError):
            main.parse_ref(bad, version)


def test_secret_files_are_owner_only(tmp_path):
    path = tmp_path / "deep" / "lyra.invite"
    main.write_secret(path, {"invite": "sdi_x"})
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    main.write_secret(path, {"invite": "sdi_y"})  # overwritten, still owner-only
    assert json.loads(path.read_text()) == {"invite": "sdi_y"}


def test_the_committed_reference_is_current():
    generated = main.reference(main.build_parser(main.Commands()))
    committed = (CLI_DIR / "reference" / "COMMANDS.md").read_text()
    assert generated == committed, "run `cli.py --reference` and commit the result"
