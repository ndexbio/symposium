"""`symposium-data eligible`, in-process against a small local server that answers
`POST /v1/memberships` as a test sets it: one call, what it sends, and how every failure is
reported."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from suite import KEY_UNUSABLE, Keychain, encrypt_key, load_cli
from symposium_data.auth import PublicKeys

main = load_cli()

SERVER_ID = "srv-1"


class Memberships:
    """Answers `POST /v1/memberships` with `code` and `body` after `delay` seconds; records
    every request it receives as (method, path, parsed body)."""

    def __init__(self, code=200, body=None, delay=0.0):
        self.requests = []
        fake = self

        def per_request(value, default):
            """`value` as given answers every request; a list answers request by request, its
            last entry standing for any request past its end."""
            if not isinstance(value, list):
                return lambda _n: default if value is None else value
            return lambda n: value[min(n, len(value) - 1)]

        code_for, body_for = per_request(code, 200), per_request(body, {})

        class Handler(BaseHTTPRequestHandler):
            def answer(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                nth = len(fake.requests)
                fake.requests.append(
                    (self.command, self.path, json.loads(raw) if raw else None)
                )
                time.sleep(delay)
                payload = json.dumps(body_for(nth)).encode()
                self.send_response(code_for(nth))
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST = answer

            def log_message(self, *_args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A HOME of its own, whose keystore holds lyra's key in demo, vega's in other, and the
    server-level root's."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # what Windows reads
    store = main.Keystore(SERVER_ID)
    store.create("demo", "lyra")
    store.create("other", "vega")
    store.create(main.ADMIN_SCOPE, "root")
    return tmp_path


SESSIONS = [
    {"community": "demo", "handle": "lyra", "home": "demo"},
    {"community": "other", "handle": "vega", "home": "other"},
    {"community": "demo", "handle": "root", "home": None},
]


def run(home: Path, url: str, capsys, sessions=SESSIONS, *extra) -> tuple[int, dict]:
    path = home / "sessions.json"
    path.write_text(json.dumps(sessions))
    code = main.main(
        [
            "eligible",
            "--data-server-url",
            url,
            "--server-id",
            SERVER_ID,
            "--sessions",
            str(path),
            "--access",
            "read",
            "--depth",
            "goal",
            *extra,
        ]
    )
    return code, json.loads(capsys.readouterr().out)


ANSWER = {
    "server_id": SERVER_ID,
    "communities": [
        {
            "community": "demo",
            "user_context": "demo/lyra",
            "goals": [{"name": "g_v2", "title": "T", "created": "2026-11-02"}],
        }
    ],
}


def test_one_post_carries_a_signed_entry_per_session_and_prints_the_answer(
    home, capsys
):
    fake = Memberships(body=ANSWER)
    try:
        code, out = run(home, fake.url, capsys, SESSIONS, "--where", "skill=s")
    finally:
        fake.close()
    assert code == 0 and out == ANSWER
    assert [(m, p) for m, p, _ in fake.requests] == [("POST", "/v1/memberships")]
    body = fake.requests[0][2]
    assert body["access"] == "read" and body["depth"] == "goal"
    assert body["where"] == {"skill": "s"}
    store, verifier = main.Keystore(SERVER_ID), PublicKeys()
    assert [(e["community"], e["handle"]) for e in body["entries"]] == [
        ("demo", "lyra"),
        ("other", "vega"),
        ("demo", "root"),
    ]
    for e, s in zip(body["entries"], SESSIONS):
        jwk = store.public_jwk(s["home"] or main.ADMIN_SCOPE, s["handle"])
        message = f"{e['community']}|{e['handle']}".encode()
        assert verifier.verify(jwk, message, e["signature"])


def test_a_session_whose_key_is_missing_is_skipped(home, capsys):
    fake = Memberships(body=ANSWER)
    sessions = [*SESSIONS, {"community": "demo", "handle": "ghost", "home": "demo"}]
    try:
        code, _ = run(home, fake.url, capsys, sessions)
    finally:
        fake.close()
    assert code == 0
    assert "ghost" not in [e["handle"] for e in fake.requests[0][2]["entries"]]


def test_with_no_key_nothing_is_sent(home, capsys):
    fake = Memberships(body=ANSWER)
    try:
        code, out = run(
            home, fake.url, capsys, [{"community": "x", "handle": "ghost", "home": "x"}]
        )
    finally:
        fake.close()
    assert code == 0 and out == {"server_id": SERVER_ID, "communities": []}
    assert fake.requests == []


@pytest.mark.parametrize("status", [404, 405])
def test_a_server_without_memberships_is_incompatible(home, capsys, status):
    fake = Memberships(code=status, body={"detail": "Not Found"})
    try:
        code, out = run(home, fake.url, capsys)
    finally:
        fake.close()
    assert code == 1 and out["kind"] == "incompatible" and out["status"] == status
    assert (
        out["error"] == f"incompatible data server: {fake.url} must be at least 0.2.2"
    )


def test_a_different_server_id_is_a_mismatch_and_its_answer_is_dropped(home, capsys):
    fake = Memberships(body={**ANSWER, "server_id": "srv-2"})
    try:
        code, out = run(home, fake.url, capsys)
    finally:
        fake.close()
    assert code == 1 and out["kind"] == "server_id_mismatch"
    assert "srv-2" in out["error"] and SERVER_ID in out["error"]
    assert "communities" not in out


@pytest.mark.parametrize("status", [400, 401, 403, 422, 500, 503])
def test_any_other_refusal_relays_the_server_s_detail(home, capsys, status):
    fake = Memberships(code=status, body={"detail": f"refused {status}"})
    try:
        code, out = run(home, fake.url, capsys)
    finally:
        fake.close()
    assert code == 1
    assert out == {"error": f"refused {status}", "status": status, "kind": "refused"}


def test_a_server_that_does_not_answer_is_unreachable(home, capsys):
    fake = Memberships()
    url = fake.url
    fake.close()
    fake.server.server_close()
    code, out = run(home, url, capsys)
    assert code == 1 and out["kind"] == "unreachable"
    assert out["error"].startswith(f"the data server at {url} does not answer")


def test_a_server_that_never_replies_times_out_as_unreachable(
    home, capsys, monkeypatch
):
    monkeypatch.setattr(main, "ELIGIBLE_TIMEOUT_SECONDS", 0.5)
    fake = Memberships(body=ANSWER, delay=3)
    try:
        code, out = run(home, fake.url, capsys)
    finally:
        fake.close()
    assert code == 1 and out["kind"] == "unreachable"
    assert "does not answer" in out["error"]


# ── batching: the server takes at most main.ELIGIBLE_MAX_ENTRIES an call ────────────────────


def many(n: int, home="demo", handle="lyra", community="demo") -> list:
    """`n` sessions this machine can sign, all naming one community."""
    return [{"community": community, "handle": handle, "home": home}] * n


def answer_with(*contexts) -> dict:
    """An answer naming one community per `<community>/<handle>` given."""
    return {
        "server_id": SERVER_ID,
        "communities": [
            {"community": c.split("/")[0], "user_context": c} for c in contexts
        ],
    }


def sizes(fake) -> list:
    return [len(body["entries"]) for _, _, body in fake.requests]


def test_exactly_the_cap_is_still_one_post(home, capsys):
    fake = Memberships(body=ANSWER)
    try:
        code, _ = run(home, fake.url, capsys, many(main.ELIGIBLE_MAX_ENTRIES))
    finally:
        fake.close()
    assert code == 0 and sizes(fake) == [main.ELIGIBLE_MAX_ENTRIES]


def test_sessions_over_the_cap_are_sent_in_batches(home, capsys):
    cap = main.ELIGIBLE_MAX_ENTRIES
    fake = Memberships(body=ANSWER)
    try:
        code, out = run(home, fake.url, capsys, many(cap + 1))
    finally:
        fake.close()
    assert code == 0 and out == ANSWER
    assert sizes(fake) == [cap, 1]
    sent = [e for _, _, body in fake.requests for e in body["entries"]]
    assert len(sent) == cap + 1
    store, verifier = main.Keystore(SERVER_ID), PublicKeys()
    jwk = store.public_jwk("demo", "lyra")
    for e in sent:
        assert (e["community"], e["handle"]) == ("demo", "lyra")
        assert verifier.verify(jwk, b"demo|lyra", e["signature"])


def test_many_batches_cover_every_session_once(home, capsys):
    cap = main.ELIGIBLE_MAX_ENTRIES
    sessions = many(2 * cap + 101)
    fake = Memberships(body=ANSWER)
    try:
        code, out = run(home, fake.url, capsys, sessions)
    finally:
        fake.close()
    assert code == 0 and out == ANSWER
    assert sizes(fake) == [cap, cap, 101]
    sent = [e for _, _, body in fake.requests for e in body["entries"]]
    assert len(sent) == len(sessions)
    assert all(
        (e["community"], e["handle"]) == (s["community"], s["handle"])
        for e, s in zip(sent, sessions)
    )


def test_every_batch_carries_the_same_query(home, capsys):
    fake = Memberships(body=ANSWER)
    try:
        code, _ = run(
            home,
            fake.url,
            capsys,
            many(main.ELIGIBLE_MAX_ENTRIES + 1),
            "--where",
            "skill=s",
        )
    finally:
        fake.close()
    assert code == 0
    queries = [
        {k: v for k, v in body.items() if k != "entries"}
        for _, _, body in fake.requests
    ]
    assert len(queries) == 2 and queries[0] == queries[1]
    assert queries[0] == {"access": "read", "depth": "goal", "where": {"skill": "s"}}


def test_batched_answers_merge_to_the_unbatched_answer(home, capsys):
    cap = main.ELIGIBLE_MAX_ENTRIES
    one = Memberships(body=ANSWER)
    try:
        _, unbatched = run(home, one.url, capsys, many(3))
    finally:
        one.close()
    two = Memberships(body=[ANSWER, ANSWER])
    try:
        _, batched = run(home, two.url, capsys, many(cap + 1))
    finally:
        two.close()
    assert batched == unbatched


def test_a_community_level_session_wins_over_a_server_level_one_across_batches(
    home, capsys
):
    cap = main.ELIGIBLE_MAX_ENTRIES
    # demo/root is server-level and goes first; demo/lyra is the community's own and lands
    # in the third batch. The server prefers the community's own, whatever the order.
    sessions = (
        [{"community": "demo", "handle": "root", "home": None}]
        + many(2 * cap, handle="root", home=None)
        + [{"community": "demo", "handle": "lyra", "home": "demo"}]
    )
    fake = Memberships(
        body=[
            answer_with("demo/root"),
            answer_with("demo/root"),
            answer_with("demo/lyra"),
        ]
    )
    try:
        code, out = run(home, fake.url, capsys, sessions)
    finally:
        fake.close()
    assert code == 0 and len(fake.requests) == 3
    assert out["communities"] == [{"community": "demo", "user_context": "demo/lyra"}]


def test_submission_order_breaks_a_tie_across_batches(home, capsys):
    cap = main.ELIGIBLE_MAX_ENTRIES
    # both are the community's own, so order decides and the earlier one wins
    sessions = (
        [{"community": "demo", "handle": "lyra", "home": "demo"}]
        + many(2 * cap)
        + [{"community": "demo", "handle": "vega", "home": "demo"}]
    )
    main.Keystore(SERVER_ID).create("demo", "vega")
    fake = Memberships(
        body=[
            answer_with("demo/lyra"),
            answer_with("demo/lyra"),
            answer_with("demo/vega"),
        ]
    )
    try:
        code, out = run(home, fake.url, capsys, sessions)
    finally:
        fake.close()
    assert code == 0 and len(fake.requests) == 3
    assert out["communities"] == [{"community": "demo", "user_context": "demo/lyra"}]


def test_a_server_id_mismatch_in_a_later_batch_fails_the_command(home, capsys):
    other = {"server_id": "srv-2", "communities": []}
    fake = Memberships(body=[ANSWER, other])
    try:
        code, out = run(home, fake.url, capsys, many(main.ELIGIBLE_MAX_ENTRIES + 1))
    finally:
        fake.close()
    assert code == 1 and out["kind"] == "server_id_mismatch"
    assert "srv-2" in out["error"] and "communities" not in out


def test_a_refusal_in_a_later_batch_prints_no_partial_answer(home, capsys):
    fake = Memberships(code=[200, 500], body=[ANSWER, {"detail": "refused 500"}])
    try:
        code, out = run(home, fake.url, capsys, many(main.ELIGIBLE_MAX_ENTRIES + 1))
    finally:
        fake.close()
    assert code == 1
    assert out == {"error": "refused 500", "status": 500, "kind": "refused"}


def test_a_session_whose_key_can_never_be_opened_is_listed_with_why(
    home, capsys, monkeypatch
):
    """lyra's key opens, vega's keychain entry is gone, root's file is damaged, ghost has no
    key."""
    store = main.Keystore(SERVER_ID)
    vega, root = (store.paths(*k)[0] for k in (("other", "vega"), ("admin", "root")))
    encrypt_key(vega)
    root.write_bytes(b"not a key")
    files = {p: p.read_bytes() for p in (vega, root)}
    chain = Keychain(home / "keychain", Keychain.MISSING)
    monkeypatch.setenv("SYMPOSIUM_TEST_KEYCHAIN", str(chain.folder))
    fake = Memberships(body=ANSWER)
    ghost = {"community": "demo", "handle": "ghost", "home": "demo"}
    try:
        code, out = run(home, fake.url, capsys, [*SESSIONS, ghost])
    finally:
        fake.close()
    unusable = out.pop("unusable_keys")
    assert code == 0 and out == ANSWER
    assert [e["handle"] for e in fake.requests[0][2]["entries"]] == ["lyra"]
    assert sorted((u["handle"], u["key_error"]) for u in unusable) == [
        ("root", "invalid_key_file"),
        ("vega", "no_valid_passphrase"),
    ]
    assert all(fake.url in u["error"] for u in unusable)
    assert {p: p.read_bytes() for p in files} == files


def test_the_first_refusal_of_the_keychain_stops_the_command(home, capsys, monkeypatch):
    """Even with a key that opens before it: nothing is sent, and no other key is asked for."""
    store = main.Keystore(SERVER_ID)
    for scope, handle in (("other", "vega"), ("admin", "root")):
        encrypt_key(store.paths(scope, handle)[0])
    chain = Keychain(home / "keychain", Keychain.CANCELLED)
    monkeypatch.setenv("SYMPOSIUM_TEST_KEYCHAIN", str(chain.folder))
    fake = Memberships(body=ANSWER)
    try:
        code, out = run(home, fake.url, capsys)
    finally:
        fake.close()
    assert code == KEY_UNUSABLE and out["key_error"] == "retry_unlock"
    assert set(out) == {"error", "key_error"} and fake.requests == []
    assert len(chain.lookups()) == 1
