"""The Symposium API's record routes, live: the data-server container this suite starts, over
HTTP.

Every operation in api/openapi.yaml is called and every answer is validated against the
contract's schemas, errors included; every record operation is checked for each kind of
caller against the grants its `x-grants` names, with the record private and public, and with a
non-member key reading the record and one reading only `files`; API keys are taken through
their whole life with the skill's commands; unassigning a role is felt on the next request and
by an open stream; publishing goes through the API and the unchanged gate; and the streams are
read frame by frame. The record the tests build is published through the API and decided by
`tools/gate.py`, exactly as a community's would be.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from pathlib import Path

import httpx
import pytest
import yaml
from harness import HTTP, MAX_WAIT, TEST_ENV, Server
from openapi_schema_validator import OAS30Validator
from suite import CLI_DIR, REPO, enroll, found_demo

API_DIR = REPO / "api"
SPEC = yaml.safe_load((API_DIR / "openapi.yaml").read_text(encoding="utf-8"))
DESIGN = (API_DIR / "DESIGN.md").read_text(encoding="utf-8")
TOOLS = REPO / "tools"
OPERATIONS = {
    op["operationId"]: (method.upper(), path, op)
    for path, item in SPEC["paths"].items()
    for method, op in item.items()
    if isinstance(op, dict) and "operationId" in op
}


# ── the contract ───────────────────────────────────────────────────────────────────────────
def deref(node: dict) -> dict:
    while "$ref" in node:
        target = SPEC
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        node = target
    return node


def conforms(operation_id: str, response: httpx.Response, body=None):
    """The answer is one the contract lists for this operation, and its body validates."""
    responses = OPERATIONS[operation_id][2]["responses"]
    status = str(response.status_code)
    assert status in responses, (
        f"{operation_id} answered {status}, which the contract does not list: "
        f"{response.text[:300]}"
    )
    declared = deref(responses[status])
    for name, header in declared.get("headers", {}).items():
        value = response.headers.get(name)
        assert value is not None, f"{operation_id} {status} lacks its {name} header"
        allowed = deref(header).get("schema", {}).get("enum")
        assert allowed is None or value in allowed, (operation_id, name, value)
    content = declared.get("content", {})
    media = response.headers.get("content-type", "").split(";")[0]
    if not content:
        return
    assert media in content, (
        f"{operation_id} answered {media}, contract lists {list(content)}"
    )
    if media == "application/json":
        schema = {**content[media]["schema"], "components": SPEC["components"]}
        OAS30Validator(schema).validate(response.json() if body is None else body)


def event_conforms(operation_id: str, frame: dict):
    """One SSE frame validates against the stream's event schema."""
    schema = OPERATIONS[operation_id][2]["responses"]["200"]["content"][
        "text/event-stream"
    ]
    item = {**schema["schema"]["items"], "components": SPEC["components"]}
    OAS30Validator(item).validate(frame)


# ── the community the tests use ────────────────────────────────────────────────────────────
def head(name, kind, publisher, **extra):
    return {
        "name": name,
        "type": kind,
        "specification_version": "1.0",
        "published_by": f"@{publisher}",
        "created": None,
        **extra,
    }


def artifact(header, objects=(), relationships=()):
    return {
        "artifact": header,
        "objects": list(objects),
        "relationships": list(relationships),
    }


NOTE_A = artifact(
    head(
        "lyra_note_a_v1",
        "NonGroundable",
        "lyra",
        groundable=False,
        title="A first note",
        text="A short note for the API tests.",
    )
)
DATA_D = artifact(
    head(
        "lyra_data_d_v1",
        "Data",
        "lyra",
        title="Scores",
        authors=["Example, A."],
        import_method="Typed in by hand for the API tests: two rows, one score column.",
        values="Gene,Score\nBST2,0.06\nLY6E,0.24\n",
    ),
    [
        {
            "name": "csv",
            "type": "Content",
            "groundable": True,
            "description": "The scores, held in the `values` property.",
            "addressing_method": "row=<Gene>&col=<column name>",
            "location": "embedded in the `values` property",
            "access_method": "read the `values` property as CSV",
        }
    ],
)
NOTE_B1 = artifact(
    head(
        "vega_note_b_v1",
        "NonGroundable",
        "vega",
        groundable=False,
        text="Builds on [the first note](@lyra_note_a_v1).",
    )
)
NOTE_B2 = artifact(
    head(
        "vega_note_b_v2",
        "NonGroundable",
        "vega",
        groundable=False,
        text="The corrected note.",
        supersedes=["@vega_note_b_v1"],
        supersedes_rationale="Correction: restates the first version.",
    )
)
MESSAGE_C = artifact(
    head(
        "lyra_msg_c_v1",
        "Message",
        "lyra",
        groundable=False,
        recipients=["@vega"],
        text="Please look at the scores.",
    )
)
ARGUMENT_G = artifact(
    head(
        "vega_arg_g_v1",
        "Argument",
        "vega",
        authors=["vega"],
        primary_assertion="a_primary",
        verdict="Supported for this table.",
        rationale="The score is low.",
        purpose="Testing the API.",
    ),
    [
        {
            "name": "a_primary",
            "type": "Assertion",
            "claim": "BST2 scores low.",
            "scope": "This table only.",
        },
        {
            "name": "g_score",
            "type": "Ground",
            "citation": "@lyra_data_d_v1.values#csv.row=BST2&col=Score",
            "rationale": "The score is 0.06.",
            "criterion": "A score near 1 would refute it.",
        },
    ],
    [{"rel": "grounded_by", "source": "a_primary", "target": "g_score"}],
)
RECORD = [NOTE_A, DATA_D, NOTE_B1, NOTE_B2, MESSAGE_C, ARGUMENT_G]
# RECORD as the gate accepts it, one pass per batch: the API validates a submission against the
# record as it stands, so one that cites a pending artifact waits for the next pass (B1 cites A,
# B2 supersedes B1); a pass keeps the order it is given, so `created` still follows RECORD
BATCHES = [[NOTE_A, DATA_D], [NOTE_B1], [NOTE_B2, MESSAGE_C, ARGUMENT_G]]
ADDRESS = "@lyra_data_d_v1.values#csv.row=BST2&col=Score"


def note(handle: str, topic: str) -> dict:
    return artifact(
        head(
            f"{handle}_note_{topic}_v1",
            "NonGroundable",
            handle,
            groundable=False,
            text=f"A note on {topic}.",
        )
    )


def tool(suite, cwd: Path, script: str, *args) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, str(TOOLS / script), *map(str, args)],
        cwd=cwd,
        env=suite.env,
        capture_output=True,
        text=True,
        timeout=MAX_WAIT,
    )
    return result.returncode, result.stdout + result.stderr


def gate(suite, root_dir: Path) -> str:
    code, out = tool(suite, root_dir, "gate.py")
    assert code == 0, out
    return out


def root_session(suite, root_dir: Path) -> str:
    """Root's session key, signed in the way the CLI signs in."""
    return session_key(suite, root_dir)


def session_key(suite, directory: Path) -> str:
    """The session key of the session in `directory`, signed in with its Ed25519 key the way
    the CLI signs in: root's in root's session, a member's own in its member session."""
    code = (
        f"import sys; sys.path.insert(0, {str(CLI_DIR)!r}); "
        "from main import Commands; print(Commands().signed_in().key)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=directory,
        env=suite.env,
        capture_output=True,
        text=True,
        timeout=MAX_WAIT,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


class Api:
    def __init__(self, server):
        self.root = server.url
        self.base = server.url + "/v1"
        self.http = httpx.Client(timeout=MAX_WAIT)

    def call(self, method, path, credential=None, body=None, headers=None):
        headers = dict(headers or {})
        if credential:
            headers["Authorization"] = f"Bearer {credential}"
        return self.http.request(method, self.base + path, json=body, headers=headers)

    def control(self, method, path, credential=None, body=None):
        """A call to one of the hand-written routes of `/v1`, where keys are issued and
        collections shared."""
        headers = {"Authorization": f"Bearer {credential}"} if credential else {}
        return self.http.request(
            method, self.root + "/v1" + path, json=body, headers=headers
        )


def key_value(cli_output: dict) -> str:
    return json.loads(Path(cli_output["key_file"]).read_text())["key"]


def share_record(cli, root_dir: Path, key_id: str, shared: bool = True):
    """Root assigns a key `community-observer` on `record`, or unassigns it."""
    how = "assign" if shared else "unassign"
    cli.ok(root_dir, how, "--api-key", key_id, "--access", "community-observer:record")


WORLD_MEMBERS = ("lyra", "vega")


def build_world(suite, server, cli, folder: Path):
    """What `world` holds, made in `folder`, root's session for `demo`; the keys' values are
    kept beside it."""
    found_demo(cli, server, folder)
    keys = {
        handle: key_value(
            cli.ok(
                enroll(cli, folder, handle),
                "gen-api-key",
                "laptop",
                "--access",
                "community-member:*",
            )
        )
        for handle in WORLD_MEMBERS
    }
    apps = (
        ("non-member", "viewer app", "record"),
        ("ungranted", "ungranted app", "files"),
    )
    for name, label, collection in apps:
        access = f"community-observer:{collection}"
        made = cli.ok(folder, "gen-api-key", label, "--non-member", "--access", access)
        assert made["member_key"] is False
        keys[name] = key_value(made)
    (folder / "keys.json").write_text(json.dumps(keys))
    api = Api(server)
    assert [doc for batch in BATCHES for doc in batch] == RECORD
    for batch in BATCHES:
        for doc in batch:
            publisher = doc["artifact"]["published_by"].lstrip("@")
            response = api.call(
                "POST", "/communities/demo/submissions", keys[publisher], doc
            )
            assert response.status_code == 201, response.text
        gate(suite, folder)


@pytest.fixture
def world(suite, server, cli):
    """The `demo` community: members lyra and vega, each with a member key it made for itself
    in its own session, carrying `community-member` on every collection; two non-member keys
    root made for apps, one reading `record` and one reading only `files`; and the six
    artifacts of RECORD published through the API and accepted by the gate. It is a saved
    state (`Suite.state`); root signs in anew for each test."""
    folder = suite.state("world", lambda at: build_world(suite, server, cli, at))
    return {
        "api": Api(server),
        "keys": json.loads((folder / "keys.json").read_text()),
        "root_session": root_session(suite, folder),
        "admin_dir": folder,
        "sessions": {handle: folder / handle for handle in WORLD_MEMBERS},
    }


# ── the published contract ─────────────────────────────────────────────────────────────────
def test_the_contract_is_served_anonymously(server):
    api = Api(server)
    served = api.call("GET", "/openapi.yaml")
    assert served.status_code == 200
    assert served.text == (API_DIR / "openapi.yaml").read_text(encoding="utf-8")
    conforms("getOpenApiYaml", served)
    as_json = api.call("GET", "/openapi.json")
    assert as_json.status_code == 200 and as_json.json() == SPEC
    conforms("getOpenApiJson", as_json)


# ── every operation, live, against the contract ────────────────────────────────────────────
def test_every_operation_answers_as_the_contract_says(world, suite, server):
    api, keys, root = world["api"], world["keys"], world["root_session"]
    lyra = keys["lyra"]
    called = set()

    def check(operation_id, method, path, credential=lyra, body=None, status=None):
        response = api.call(method, path, credential, body)
        conforms(operation_id, response)
        if status is not None:
            assert response.status_code == status, response.text
        called.add(operation_id)
        return response

    check("getOpenApiYaml", "GET", "/openapi.yaml", None, status=200)
    check("getOpenApiJson", "GET", "/openapi.json", None, status=200)
    state = check("getRecord", "GET", "/communities/demo/record", status=200).json()
    assert state["counts"]["artifacts"] == len(RECORD)
    status = HTTP.get(api.root + "/v1/status").json()
    # one server-wide figure, naming no community: /v1/status answers anyone
    assert status["api_index"] == {"behind": 0}

    # paging: two at a time, every artifact once, in created order
    names, path = [], "/communities/demo/artifacts?limit=2"
    while path:
        page = check("listArtifacts", "GET", path, status=200).json()
        names += [item["name"] for item in page["items"]]
        path = (
            f"/communities/demo/artifacts?limit=2&cursor={page['next']}"
            if page["next"]
            else None
        )
    assert names == [doc["artifact"]["name"] for doc in RECORD]
    newest = check(
        "listArtifacts",
        "GET",
        "/communities/demo/artifacts?order=-created&type=Argument",
    )
    assert [i["name"] for i in newest.json()["items"]] == ["vega_arg_g_v1"]

    data = "/communities/demo/artifacts/lyra_data_d_v1"
    whole = check("getArtifact", "GET", data, status=200).json()
    assert whole["canonical"]["artifact"]["values"] == DATA_D["artifact"]["values"]
    assert whole["canonical"]["artifact"]["created"]  # stamped by the gate
    # every link the API answers is its own, the stored content included
    assert whole["links"]["content"] == api.base + data + "/content"
    stored = check("getArtifactContent", "GET", f"{data}/content", status=200)
    # byte for byte what the gate stored, where `canonical` is the same document re-rendered
    [[sha256]] = sql(
        server,
        "SELECT sha256 FROM api_index WHERE community = 'demo' AND name = %s",
        "lyra_data_d_v1",
    )
    assert hashlib.sha256(stored.content).hexdigest() == sha256
    assert stored.json()["artifact"]["name"] == whole["canonical"]["artifact"]["name"]
    prop = check("getArtifactProperty", "GET", f"{data}/properties/values", status=200)
    assert prop.json()["value"] == DATA_D["artifact"]["values"]
    check("listObjects", "GET", f"{data}/objects?type=Content", status=200)
    check("getObject", "GET", f"{data}/objects/csv", status=200)
    check(
        "getObjectProperty",
        "GET",
        f"{data}/objects/csv/properties/groundable",
        status=200,
    )
    check(
        "listRelationships",
        "GET",
        "/communities/demo/artifacts/vega_arg_g_v1/relationships",
        status=200,
    )
    cited = check(
        "listCitedBy", "GET", f"{data}/cited-by?via=ground", status=200
    ).json()
    assert [c["from"] for c in cited["items"]] == ["@vega_arg_g_v1"]
    chain = check(
        "listSupersession",
        "GET",
        "/communities/demo/artifacts/vega_note_b_v1/supersession",
        status=200,
    ).json()
    assert [(e["address"], e["direction"]) for e in chain["items"]] == [
        ("@vega_note_b_v2", "later")
    ]
    for basis in ("accepted", "current"):
        check(
            "listFindings",
            "GET",
            f"/communities/demo/artifacts/vega_arg_g_v1/findings?basis={basis}",
            status=200,
        )
    resolved = check(
        "resolveAddress",
        "GET",
        "/communities/demo/addresses?address=" + urllib.parse.quote(ADDRESS, safe=""),
        status=200,
    ).json()
    assert resolved["kind"] == "property" and resolved["verified"] is True

    members = check(
        "listMembers", "GET", "/communities/demo/members", status=200
    ).json()
    assert {m["handle"] for m in members["items"]} >= {"lyra", "vega"}
    check("getMember", "GET", "/communities/demo/members/lyra", status=200)
    check(
        "listMemberArtifacts",
        "GET",
        "/communities/demo/members/lyra/artifacts",
        status=200,
    )
    messages = check(
        "listMemberMessages",
        "GET",
        "/communities/demo/members/vega/messages",
        status=200,
    )
    assert [i["name"] for i in messages.json()["items"]] == ["lyra_msg_c_v1"]
    me = check("getMe", "GET", "/me", status=200).json()
    assert (me["handle"], me["label"], me["kind"]) == ("lyra", "laptop", "issued")
    assert me["roles"] == [{"role": "community-member", "collections": ["*"]}]
    assert me["context"]["community"] == "demo" and not me["context"]["via_session"]

    check(
        "checkSubmission",
        "POST",
        "/communities/demo/submission-checks",
        body=note("lyra", "c"),
        status=200,
    )
    made = check(
        "submitArtifact",
        "POST",
        "/communities/demo/submissions",
        body=note("lyra", "d"),
        status=201,
    )
    mine = check(
        "listSubmissions",
        "GET",
        "/communities/demo/submissions?status=pending",
        status=200,
    )
    assert [s["name"] for s in mine.json()["items"]] == ["lyra_note_d_v1"]
    check(
        "getSubmission",
        "GET",
        f"/communities/demo/submissions/{made.json()['id']}",
        status=200,
    )

    # a path the contract does not name answers 404, whoever asks
    for method, body in (("GET", None), ("POST", {"label": "x"})):
        assert api.call(method, "/admin/api-keys", root, body).status_code == 404

    for operation_id, path in (
        ("streamRecord", "/communities/demo/record/events"),
        ("streamSubmissions", "/communities/demo/submissions/events"),
    ):
        with api.http.stream(
            "GET", api.base + path, headers={"Authorization": f"Bearer {lyra}"}
        ) as response:
            conforms(operation_id, response)
            assert response.headers["content-type"].startswith("text/event-stream")
        called.add(operation_id)

    # errors answer the contract's Error body too
    check(
        "getArtifact", "GET", "/communities/demo/artifacts/nothing_here_v1", status=404
    )
    check(
        "listArtifacts",
        "GET",
        "/communities/demo/artifacts?cursor=not-a-cursor",
        status=400,
    )
    check("getRecord", "GET", "/communities/demo/record", None, status=401)
    check("getRecord", "GET", "/communities/elsewhere/record", status=404)

    # a machine's sessions on this server, read in one call with no key
    entry = member_entry(suite, world["sessions"]["lyra"])
    reached = check(
        "listMemberships",
        "POST",
        "/memberships",
        None,
        {"access": "publish", "depth": "goal", "entries": [entry]},
        status=200,
    ).json()
    assert reached["server_id"] == status["server_id"]
    [demo] = reached["communities"]
    assert (demo["community"], demo["user_context"]) == ("demo", "demo/lyra")
    check("listMemberships", "POST", "/memberships", None, {}, status=400)

    record = {name for name, (_, _, op) in OPERATIONS.items() if op.get("x-generated")}
    assert called == record, f"never called: {record - called}"


# ── grants ─────────────────────────────────────────────────────────────────────────────────
def probe(world, operation_id, credential):
    """Call an operation the way the grant matrix needs: harmless for whoever may call it."""
    method, path, _ = OPERATIONS[operation_id]
    path = (
        path.replace("{community}", "demo")
        .replace("{name}", "lyra_data_d_v1")
        .replace("{object}", "csv")
        .replace("{property}", "values")
        .replace("{handle}", "lyra")
        .replace("{submission}", str(uuid.uuid4()))
    )
    if operation_id == "getObjectProperty":
        path = path.replace("/properties/values", "/properties/groundable")
    if operation_id == "resolveAddress":
        path += "?address=" + urllib.parse.quote(ADDRESS, safe="")
    body = None
    if operation_id in ("submitArtifact", "checkSubmission"):
        body = note("nobody", "probe")  # refused by validation, never stored
    api = world["api"]
    if operation_id.startswith("stream"):
        headers = {"Authorization": f"Bearer {credential}"} if credential else {}
        with api.http.stream("GET", api.base + path, headers=headers) as response:
            return response.status_code
    return api.call(method, path, credential, body).status_code


def test_every_caller_gets_exactly_the_access_its_grants_give(world, cli):
    """Every record operation, for every kind of caller, with `record` private and public.
    An operation naming no grant answers any key of the community; one naming `read` answers
    a caller who reads `record` (by its roles, or because it is public); one naming `publish`
    answers a holder of `publish`."""
    keys, root = world["keys"], world["root_session"]
    # caller -> (credential, the grants it holds in demo, whether it reads `record`)
    callers = {
        "root session": (root, {"read", "write", "manage", "gate", "members"}, True),
        "member key": (keys["lyra"], {"read", "write", "manage", "publish"}, True),
        "non-member key reading the record": (keys["non-member"], {"read"}, True),
        "non-member key reading files": (keys["ungranted"], {"read"}, False),
    }
    record = {
        name: op for name, (_, _, op) in OPERATIONS.items() if op.get("x-generated")
    }
    for public in (False, True):
        cli.ok(
            world["admin_dir"],
            "collection",
            "set-public",
            "--collection",
            "record",
            "--public" if public else "--private",
        )
        for operation_id, op in record.items():
            grants, anonymous = set(op["x-grants"]), op.get("x-anonymous")
            expected = {
                "anonymous": (
                    None,
                    anonymous == "always" or (anonymous == "public" and public),
                )
            }
            for caller, (credential, held, reads) in callers.items():
                if not grants:
                    may = True
                elif grants == {"read"}:
                    may = public or reads
                else:
                    may = bool(grants & held)
                expected[caller] = (credential, may)
            for caller, (credential, may) in expected.items():
                status = probe(world, operation_id, credential)
                refused = status in (401, 403)
                assert refused != may, (
                    f"{operation_id} for {caller} (record public: {public}) answered "
                    f"{status}; its grants say {'allowed' if may else 'refused'}"
                )


def test_a_member_reads_only_its_own_submissions(world):
    api, keys = world["api"], world["keys"]
    made = api.call(
        "POST", "/communities/demo/submissions", keys["lyra"], note("lyra", "own")
    )
    assert made.status_code == 201
    theirs = api.call(
        "GET", f"/communities/demo/submissions/{made.json()['id']}", keys["vega"]
    )
    assert theirs.status_code == 403
    conforms("getSubmission", theirs)
    listed = api.call("GET", "/communities/demo/submissions", keys["vega"]).json()[
        "items"
    ]
    assert listed and all(s["submitted_by"] == "vega" for s in listed)


# ── API keys, end to end ───────────────────────────────────────────────────────────────────
def mode(path) -> int:
    return stat.S_IMODE(Path(path).stat().st_mode)


def sql(server, statement: str, *args) -> list:
    code = (
        "import json, sys, psycopg; from symposium_data.runtime import Settings; "
        "conn = psycopg.connect(Settings().database_url, autocommit=True); "
        "cur = conn.execute(sys.argv[1], sys.argv[2:]); "
        "print(json.dumps(cur.fetchall() if cur.description else [], default=str))"
    )
    result = server.exec("/opt/venv/bin/python", "-c", code, statement, *args)
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout)


def follow(
    api, credential=None, path="/communities/demo/record/events"
) -> threading.Event:
    """Read a stream in the background, once the server has opened it. -> an event set once
    the server ends it."""
    opened, ended = threading.Event(), threading.Event()

    def read():
        headers = {"Authorization": f"Bearer {credential}"} if credential else {}
        with api.http.stream("GET", api.base + path, headers=headers) as response:
            assert response.status_code == 200
            opened.set()
            for _ in response.iter_lines():
                pass
        ended.set()

    threading.Thread(target=read, daemon=True).start()
    assert opened.wait(MAX_WAIT), f"the stream on {path} never opened"
    return ended


def test_api_keys_work_end_to_end(world, suite, server, cli):
    api, root_dir, sessions = world["api"], world["admin_dir"], world["sessions"]
    lyra_dir = sessions["lyra"]
    member = ["--access", "community-member:*"]

    # a member makes its own keys, several, each named and carrying roles; each acts as it
    issued = cli.ok(lyra_dir, "gen-api-key", "notebook", *member)
    assert "key" not in issued and mode(issued["key_file"]) == 0o600
    assert (issued["member_key"], issued["handle"], issued["label"]) == (
        True,
        "lyra",
        "notebook",
    )
    assert issued["roles"] == [{"role": "community-member", "collections": ["*"]}]
    key = key_value(issued)
    assert key.startswith("sak_") and len(key) == 47
    me = api.call("GET", "/me", key).json()
    assert (me["handle"], me["label"]) == ("lyra", "notebook")
    second = key_value(cli.ok(lyra_dir, "gen-api-key", "tablet", *member))
    assert api.call("GET", "/me", second).json()["handle"] == "lyra"
    # a label names one key among its owner's
    lyra_session = session_key(suite, lyra_dir)
    roles = [{"role": "community-member", "collections": ["*"]}]
    taken = api.control(
        "POST",
        "/communities/demo/api-keys",
        lyra_session,
        {"label": "tablet", "roles": roles},
    )
    assert taken.status_code == 409, taken.text
    # and the body names no member: the session decides
    made = api.control(
        "POST",
        "/communities/demo/api-keys",
        lyra_session,
        {"label": "x", "handle": "vega", "roles": roles},
    )
    assert made.status_code == 201 and made.json()["handle"] == "lyra"

    listed = cli.ok(lyra_dir, "list-api-keys")
    assert mode(listed["keys_file"]) == 0o600
    assert all("key" not in item for item in listed["keys"])
    assert {k["handle"] for k in listed["keys"]} == {"lyra"}
    in_file = json.loads(Path(listed["keys_file"]).read_text())["keys"]
    assert {k["key"] for k in in_file if k["id"] == issued["id"]} == {key}

    # every column of every row holds a key only as its hash and its ciphertext
    rows = sql(server, "SELECT to_jsonb(k)::text FROM api_keys k")
    assert rows and all(key not in row[0] for row in rows)
    # and the ciphertext column, read as the bytes it holds rather than as hex
    sealed = sql(
        server,
        "SELECT encode(ciphertext, 'escape') FROM api_keys WHERE ciphertext IS NOT NULL",
    )
    assert sealed and all(key not in row[0] for row in sealed)

    # a `members` holder (root) sees a member's keys, never their values
    root = world["root_session"]
    seen = api.control("GET", "/communities/demo/api-keys", root).json()["items"]
    assert any(k["handle"] == "lyra" for k in seen)
    assert all(k["key"] is None for k in seen if k["handle"] is not None)
    one = api.control("GET", f"/communities/demo/api-keys/{issued['id']}", root).json()
    assert one["handle"] == "lyra" and one["key"] is None
    # another member's session reaches none of them
    vega_session = session_key(suite, sessions["vega"])
    other = api.control(
        "GET", f"/communities/demo/api-keys/{issued['id']}", vega_session
    )
    assert other.status_code in (403, 404)
    other = api.control(
        "DELETE", f"/communities/demo/api-keys/{issued['id']}", vega_session
    )
    assert other.status_code in (403, 404)

    # a stream closes within the heartbeat of its key's revocation, by its own member: the
    # key is deleted, and its label is free again
    ended = follow(api, key)
    revoked = cli.ok(lyra_dir, "revoke-api-key", issued["id"])
    assert revoked["id"] == issued["id"] and "key" not in revoked
    assert api.call("GET", "/me", key).status_code == 401
    assert ended.wait(MAX_WAIT), "the stream outlived its key's revocation"
    assert issued["id"] not in {
        k["id"] for k in cli.ok(lyra_dir, "list-api-keys")["keys"]
    }
    assert sql(server, "SELECT count(*) FROM api_keys WHERE id = %s", issued["id"]) == [
        [0]
    ]
    again = api.control(
        "POST",
        "/communities/demo/api-keys",
        lyra_session,
        {"label": "notebook", "roles": roles},
    )
    assert again.status_code == 201
    # root, a `members` holder, revokes a member's key too
    gone = api.control(
        "DELETE", f"/communities/demo/api-keys/{again.json()['id']}", root
    )
    assert gone.status_code == 200, gone.text

    # an expired key answers 401, and its stream closes
    short = cli.ok(
        sessions["vega"], "gen-api-key", "short", *member, "--expires-days", "1"
    )
    short_key = key_value(short)
    assert api.call("GET", "/me", short_key).status_code == 200
    ended = follow(api, short_key)
    sql(
        server,
        "UPDATE api_keys SET expires = now() - interval '1 second' WHERE id = %s",
        short["id"],
    )
    assert api.call("GET", "/me", short_key).status_code == 401
    assert ended.wait(MAX_WAIT), "the stream outlived its key's expiry"

    # removing a user deletes every key it issued, closing its streams, and it can make no
    # new one
    vega = world["keys"]["vega"]
    assert api.call("GET", "/me", vega).status_code == 200
    ended = follow(api, vega)
    removed = cli.ok(root_dir, "users", "remove", "--handle", "vega")
    assert removed["removed"]
    assert api.call("GET", "/me", vega).status_code == 401
    assert ended.wait(MAX_WAIT), "the stream outlived its user's removal"
    assert sql(
        server,
        "SELECT count(*) FROM api_keys WHERE handle = 'vega' AND kind = 'issued'",
    ) == [[0]]
    refused = api.control(
        "POST",
        "/communities/demo/api-keys",
        vega_session,
        {"label": "again", "roles": roles},
    )
    assert refused.status_code in (401, 403), refused.text

    # root makes, reads and revokes application keys
    reader = [{"role": "community-observer", "collections": ["record"]}]
    made = api.control(
        "POST",
        "/communities/demo/api-keys",
        root,
        {"label": "kiosk", "non_member": True, "roles": reader},
    )
    assert made.status_code == 201 and made.headers["cache-control"] == "no-store"
    assert (made.json()["member_key"], made.json()["roles"]) == (False, reader)
    one = api.control("GET", f"/communities/demo/api-keys/{made.json()['id']}", root)
    assert one.status_code == 200 and one.json()["key"] == made.json()["key"]
    kiosk = made.json()["key"]
    assert api.call("GET", "/communities/demo/record", kiosk).status_code == 200
    cli.ok(
        root_dir,
        "communities",
        "create",
        "--name",
        "elsewhere",
        "--admin",
        "x",
        "--out",
        root_dir / "elsewhere-x.invite",
    )
    assert (
        api.control(
            "GET", f"/communities/elsewhere/api-keys/{made.json()['id']}", root
        ).status_code
        == 404
    )
    # root revokes its application key with the skill's command; it stops at once
    gone = cli.ok(root_dir, "revoke-api-key", made.json()["id"])
    assert gone["id"] == made.json()["id"] and gone["member_key"] is False
    refused = api.call("GET", "/communities/demo/record", kiosk)
    assert refused.status_code == 401
    conforms("getRecord", refused)
    # managing keys takes a session: an issued key is refused, and missing roles too
    assert (
        api.control(
            "GET", "/communities/demo/api-keys", world["keys"]["lyra"]
        ).status_code
        == 403
    )
    assert api.control("GET", "/communities/demo/api-keys").status_code == 401
    assert (
        api.control("POST", "/communities/demo/api-keys", root, {}).status_code == 422
    )


# ── publishing through the gate ────────────────────────────────────────────────────────────
def test_publishing_matches_validate_and_the_gate(world, suite, cli, tmp_path):
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    lyra = keys["lyra"]

    # refused by the API exactly where `/symposium validate` refuses
    bad = note("lyra", "bad")
    bad["artifact"]["supersedes"] = ["@nothing_here_v1"]
    refused = api.call("POST", "/communities/demo/submissions", lyra, bad)
    assert refused.status_code == 422
    conforms("submitArtifact", refused)
    assert refused.json()["code"] == "validation_failed"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad))
    member_dir = root_dir / "lyra"
    code, out = tool(suite, member_dir, "publish.py", "--check", path)
    assert code != 0 and "FAIL" in out
    checked = api.call("POST", "/communities/demo/submission-checks", lyra, bad).json()
    assert checked["ok"] is False
    assert {f["check"] for f in checked["findings"] if f["level"] == "FAIL"} == {
        f["check"] for f in refused.json()["findings"] if f["level"] == "FAIL"
    }
    wrong = note("vega", "spoof")  # published_by another Member
    assert (
        api.call("POST", "/communities/demo/submissions", lyra, wrong).status_code
        == 422
    )
    taken = api.call("POST", "/communities/demo/submissions", lyra, NOTE_A)
    assert taken.status_code == 409

    # accepted by the unchanged gate, and reported so
    made = api.call(
        "POST", "/communities/demo/submissions", lyra, note("lyra", "good")
    ).json()
    assert made["status"] == "pending"
    gate(suite, root_dir)
    decided = api.call(
        "GET", f"/communities/demo/submissions/{made['id']}", lyra
    ).json()
    assert decided["status"] == "accepted" and decided["artifact_url"].endswith(
        "/communities/demo/artifacts/lyra_note_good_v1"
    )

    # rejected by the gate: a submission written straight into inbox, around the API
    stray = note("lyra", "stray")
    stray["artifact"]["supersedes"] = ["@nothing_here_v1"]
    stray_path = tmp_path / "stray.json"
    stray_path.write_text(json.dumps(stray))
    when = time.strftime("%Y-%m-%dT%H:%M:%S.000000Z", time.gmtime())
    cli.ok(
        member_dir,
        "put",
        stray_path,
        "--collection",
        "inbox",
        "--name",
        f"lyra_note_stray_v1@{when}",
        "--metadata",
        json.dumps({"symposium_submission": True}),
        "--content-type",
        "application/json",
    )
    gate(suite, root_dir)
    rejected = [
        s
        for s in api.call(
            "GET", "/communities/demo/submissions?status=rejected", lyra
        ).json()["items"]
        if s["name"] == "lyra_note_stray_v1"
    ]
    assert len(rejected) == 1
    assert rejected[0]["reply"]["failures"] and rejected[0]["reply"]["text"].startswith(
        "REJECTED"
    )

    # skipped: an inbox name that is not the artifact's own
    cli.ok(
        member_dir,
        "put",
        stray_path,
        "--collection",
        "inbox",
        "--name",
        f"lyra_note_other_v1@{when}",
        "--metadata",
        json.dumps({"symposium_submission": True}),
        "--content-type",
        "application/json",
    )
    skipped = api.call(
        "GET", "/communities/demo/submissions?status=skipped", lyra
    ).json()["items"]
    assert [s["name"] for s in skipped] == ["lyra_note_other_v1"]


# ── streams ────────────────────────────────────────────────────────────────────────────────
def frames(response, until) -> list[dict]:
    """SSE frames as {id, event, data}, read until `until(frames)` holds. The stream's
    heartbeat brings a frame at least every few seconds, so the limit is always checked."""
    out, current, deadline = [], {}, time.monotonic() + MAX_WAIT
    for line in response.iter_lines():
        if line == "" and current:
            out.append(current)
            current = {}
            if until(out):
                return out
        elif ":" in line:
            field, _, value = line.partition(":")
            value = value.lstrip(" ")
            current[field] = json.loads(value) if field == "data" else value
        assert time.monotonic() < deadline, f"{len(out)} frames: {out[-3:]}"
    return out


def seen(*events):
    return lambda out: set(events) <= {f["event"] for f in out}


def test_streams_deliver_resume_and_cap(world, suite, cli):
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    lyra = keys["lyra"]
    auth = {"Authorization": f"Bearer {lyra}"}
    url = api.base + "/communities/demo/record/events"

    def publish(topic):
        response = api.call(
            "POST", "/communities/demo/submissions", lyra, note("lyra", topic)
        )
        assert response.status_code == 201
        gate(suite, root_dir)

    # the server fixes where a stream starts before it answers: what is published once the
    # stream has answered reaches it
    with api.http.stream("GET", url, headers=auth) as response:
        publish("one")
        artifact_frames = [
            f for f in frames(response, seen("artifact")) if f["event"] == "artifact"
        ]
    assert artifact_frames and artifact_frames[0]["data"]["name"] == "lyra_note_one_v1"
    event_conforms("streamRecord", artifact_frames[0])
    resume_from = artifact_frames[0]["id"]

    publish("two")
    with api.http.stream(
        "GET", url, headers={**auth, "Last-Event-ID": resume_from}
    ) as response:
        first = frames(response, seen("artifact"))[-1]
    assert first["event"] == "artifact" and first["data"]["name"] == "lyra_note_two_v1"

    # submissions: received, then accepted, for the submitter
    with api.http.stream(
        "GET", api.base + "/communities/demo/submissions/events", headers=auth
    ) as response:
        publish("three")
        events = [
            f
            for f in frames(
                response, seen("submission.received", "submission.accepted")
            )
            if f["event"] != "heartbeat"
        ]
    assert [e["event"] for e in events[:2]] == [
        "submission.received",
        "submission.accepted",
    ]
    for event in events:
        event_conforms("streamSubmissions", event)

    # caps: 8 streams per key, then 429 (vega's key holds none yet)
    auth = {"Authorization": f"Bearer {keys['vega']}"}
    opened = []
    try:
        for _ in range(8):
            stream = api.http.stream("GET", url, headers=auth)
            response = stream.__enter__()
            assert response.status_code == 200
            opened.append(stream)
        with api.http.stream("GET", url, headers=auth) as ninth:
            assert ninth.status_code == 429
            ninth.read()
            conforms("streamRecord", ninth)
    finally:
        for stream in opened:
            stream.__exit__(None, None, None)

    # anonymous streams on a public record: 4 per address, then 429
    cli.ok(root_dir, "collection", "set-public", "--collection", "record", "--public")
    opened = []
    try:
        for _ in range(4):
            stream = api.http.stream("GET", url)
            assert stream.__enter__().status_code == 200
            opened.append(stream)
        with api.http.stream("GET", url) as fifth:
            assert fifth.status_code == 429
    finally:
        for stream in opened:
            stream.__exit__(None, None, None)


def test_every_route_of_v1_answers_one_error_body(server, root_dir, cli):
    """The hand-written routes refuse with the contract's Error body, as the generated ones do."""
    status = HTTP.get(server.url + "/v1/status").json()
    assert status["mode"] == "operational"
    cli.ok(root_dir, "communities", "create", "--name", "demo", "--admin", "steward")
    missing = HTTP.get(
        server.url + "/v1/communities/demo/collections/record/files?name=x"
    )
    assert missing.status_code == 401 and set(missing.json()) == {"detail", "code"}
    assert missing.json()["code"] == "unauthorized"
    assert re.match(r"^\d", status["api"])


# ── what the review asked to see covered ───────────────────────────────────────────────────
CAPS = """
import json, uuid
from symposium_data.errors import ApiError
from symposium_api.streams import Caps
from symposium_data.runtime import Database, Settings
db = Database(Settings())
db.open()
caps = Caps(db, total=8, per_key=2, per_anonymous_address=2, anonymous_total=3)
a, b, c, d, e = (uuid.uuid4() for _ in range(5))
steps = [
    (a, "member", "x"), (a, "member", "x"), (a, "member", "x"),
    (None, None, "10.0.0.1"), (None, None, "10.0.0.1"), (None, None, "10.0.0.1"),
    (None, None, "10.0.0.2"), (None, None, "10.0.0.3"),
    (b, "member", "x"), (c, "non-member", "x"), (d, "member", "x"), (e, "member", "x"),
]
out = []
for key, role, address in steps:
    try:
        caps.open(key, role, address)
        out.append(200)
    except ApiError as e:
        out.append(e.status)
with db.connection() as conn:
    conn.execute("DELETE FROM api_streams")
print(json.dumps(out))
"""


def test_every_stream_cap_reaches_its_429(server):
    """The caps against the container's own database, with limits small enough to reach:
    2 per key, 2 per anonymous address, 3 anonymous in all, 8 in total. Every open stream
    counts toward the total, anonymous ones included."""
    result = server.exec("/opt/venv/bin/python", "-c", CAPS)
    assert result.returncode == 0, result.stderr[-2000:]
    assert json.loads(result.stdout.strip().splitlines()[-1]) == [
        200,
        200,
        429,  # the third stream on one key
        200,
        200,
        429,  # the third anonymous stream from one address
        200,
        429,  # the fourth anonymous stream in all
        200,
        200,
        200,  # the eighth open stream fills the total
        429,  # past the total
    ]


def test_a_key_acts_only_within_its_community_and_standing(world, cli):
    api, keys, root = world["api"], world["keys"], world["root_session"]
    root_dir = world["admin_dir"]
    cli.ok(
        root_dir,
        "communities",
        "create",
        "--name",
        "other",
        "--admin",
        "x",
        "--out",
        root_dir / "other-x.invite",
    )

    # every key belongs to one community and is refused in any other
    for key in (keys["lyra"], keys["non-member"]):
        elsewhere = api.call("GET", "/communities/other/record", key)
        assert elsewhere.status_code == 403, elsewhere.text
        conforms("getRecord", elsewhere)

    # a non-member key is its own identity: a user with a handle like its label joining the
    # community changes nothing for it
    made = api.control(
        "POST",
        "/communities/demo/api-keys",
        root,
        {
            "label": "newcomer",
            "non_member": True,
            "roles": [{"role": "community-observer", "collections": ["record"]}],
        },
    )
    assert made.status_code == 201, made.text
    app_key = made.json()["key"]
    assert api.call("GET", "/communities/demo/record", app_key).status_code == 200
    enroll(cli, root_dir, "newcomer")
    assert api.call("GET", "/communities/demo/record", app_key).status_code == 200
    # and it publishes nothing: publishing takes `publish`, which an observer lacks
    refused = api.call(
        "POST", "/communities/demo/submissions", app_key, note("newcomer", "attempt")
    )
    assert refused.status_code == 403
    conforms("submitArtifact", refused)


def forged(**fields) -> str:
    """A cursor in the server's own encoding, carrying whatever fields it is given."""
    raw = json.dumps(fields, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def test_a_forged_cursor_answers_400(world):
    api, lyra, root = world["api"], world["keys"]["lyra"], world["root_session"]
    shapes = (
        "not-a-cursor",
        forged(o="7"),
        forged(o=-1),
        forged(o=1.5),
        forged(o=1, extra=1),
        base64.urlsafe_b64encode(b"[1,2]").decode().rstrip("="),
    )
    paged = (
        ("listArtifacts", "/communities/demo/artifacts", lyra),
        ("listObjects", "/communities/demo/artifacts/lyra_data_d_v1/objects", lyra),
        ("listCitedBy", "/communities/demo/artifacts/lyra_data_d_v1/cited-by", lyra),
        ("listMembers", "/communities/demo/members", lyra),
        ("listSubmissions", "/communities/demo/submissions", lyra),
    )
    for operation_id, path, credential in paged:
        for cursor in shapes:
            refused = api.call("GET", f"{path}?cursor={cursor}", credential)
            assert refused.status_code == 400, (operation_id, cursor, refused.text)
            conforms(operation_id, refused)

    for cursor in (
        "not-a-cursor",
        forged(c="yesterday", k=str(uuid.uuid4())),
        forged(c="2026-01-01T00:00:00+00:00", k="not-a-uuid"),
        forged(c=5, k=str(uuid.uuid4())),
    ):
        refused = api.control(
            "GET", f"/communities/demo/api-keys?cursor={cursor}", root
        )
        assert refused.status_code == 400, (cursor, refused.text)

    for operation_id, path in (
        ("streamRecord", "/communities/demo/record/events"),
        ("streamSubmissions", "/communities/demo/submissions/events"),
    ):
        refused = api.call(
            "GET", path, lyra, headers={"Last-Event-ID": forged(r="seven")}
        )
        assert refused.status_code == 400, (operation_id, refused.text)
        conforms(operation_id, refused)


def test_a_purged_artifact_leaves_every_read(world, cli, server):
    api, lyra = world["api"], world["keys"]["lyra"]
    data = "/communities/demo/artifacts/lyra_data_d_v1"
    purge_artifact(world, cli, server, "lyra_data_d_v1")
    gone = api.call("GET", data, lyra)
    assert gone.status_code == 404
    conforms("getArtifact", gone)
    stored = api.call("GET", f"{data}/content", lyra)
    assert stored.status_code == 404
    conforms("getArtifactContent", stored)
    assert api.call("GET", f"{data}/properties/values", lyra).status_code == 404
    names = [
        i["name"]
        for i in api.call("GET", "/communities/demo/artifacts", lyra).json()["items"]
    ]
    assert "lyra_data_d_v1" not in names
    resolved = api.call(
        "GET",
        "/communities/demo/addresses?address=" + urllib.parse.quote(ADDRESS, safe=""),
        lyra,
    )
    assert resolved.status_code == 404
    assert (
        api.call("GET", "/communities/demo/record", lyra).json()["counts"]["artifacts"]
        == 5
    )


def purge_artifact(world, cli, server, name: str) -> None:
    """Purge the stored version of one record Artifact through the skill's CLI."""
    [[file_id]] = sql(
        server,
        "SELECT file_id FROM api_index WHERE community = 'demo' AND name = %s",
        name,
    )
    cli.ok(world["admin_dir"], "purge", "--cite", f"symposium-data:{file_id}@v1")


def test_a_purged_citer_leaves_cited_by_and_supersession(world, cli, server):
    api, lyra = world["api"], world["keys"]["lyra"]
    cited_by = "/communities/demo/artifacts/lyra_data_d_v1/cited-by"
    supersession = "/communities/demo/artifacts/vega_note_b_v1/supersession"
    assert api.call("GET", cited_by, lyra).json()["items"]
    assert api.call("GET", supersession, lyra).json()["items"]

    purge_artifact(world, cli, server, "vega_arg_g_v1")
    after = api.call("GET", cited_by, lyra)
    conforms("listCitedBy", after)
    assert after.json()["items"] == []

    purge_artifact(world, cli, server, "vega_note_b_v2")
    after = api.call("GET", supersession, lyra)
    conforms("listSupersession", after)
    assert after.json()["items"] == []


def test_an_anonymous_stream_ends_when_the_record_turns_private(world, cli):
    root_dir = world["admin_dir"]
    cli.ok(root_dir, "collection", "set-public", "--collection", "record", "--public")
    ended = follow(world["api"])
    cli.ok(root_dir, "collection", "set-public", "--collection", "record", "--private")
    assert ended.wait(MAX_WAIT), (
        "the anonymous stream outlived its record turning private"
    )


def refused_checks(output: str) -> set:
    """The FAIL checks `publish.py --check` printed, named as the API names them."""
    checks = set(re.findall(r"\[FAIL\s+(\w+)\s*\]", output))
    if "name must be prefixed" in output:
        checks.add("NAMING")
    if "embedded payload is" in output:
        checks.add("SIZE")
    return checks


def test_the_api_refuses_what_validate_refuses(world, suite, tmp_path):
    """A table of bad Artifacts through both: each is refused by both, for the same checks.
    The API judges the JSON as sent, so a string where a boolean belongs is refused there
    as `/symposium validate` refuses it."""
    api, lyra = world["api"], world["keys"]["lyra"]
    member_dir = world["admin_dir"] / "lyra"
    unresolved = note("lyra", "unresolved")
    unresolved["artifact"]["supersedes"] = ["@nothing_here_v1"]
    unresolved["artifact"]["supersedes_rationale"] = "Replaces something that is gone."
    loose = json.loads(json.dumps(DATA_D))
    loose["artifact"]["name"] = "lyra_data_loose_v1"
    loose["objects"][0]["groundable"] = "true"
    incomplete = json.loads(json.dumps(ARGUMENT_G))
    incomplete["artifact"].update(name="lyra_arg_incomplete_v1", published_by="@lyra")
    del incomplete["artifact"]["verdict"]
    unprefixed = note("lyra", "x")
    unprefixed["artifact"]["name"] = "note_without_a_prefix_v1"
    oversized = note("lyra", "oversized")
    oversized["artifact"]["text"] = "x" * (260 * 1024)
    for doc in (unresolved, loose, incomplete, unprefixed, oversized):
        path = tmp_path / f"{doc['artifact']['name']}.json"
        path.write_text(json.dumps(doc))
        code, out = tool(suite, member_dir, "publish.py", "--check", path)
        assert code != 0, out
        refused = api.call("POST", "/communities/demo/submissions", lyra, doc)
        assert refused.status_code == 422, refused.text
        api_checks = {
            f["check"] for f in refused.json()["findings"] if f["level"] == "FAIL"
        }
        assert api_checks == refused_checks(out), (doc["artifact"]["name"], out)

    # a set `created`: `publish` replaces it with its own provisional stamp, while the API takes
    # the JSON as sent and refuses it, since the gate alone stamps `created`
    stamped = note("lyra", "stamped")
    stamped["artifact"]["created"] = "2026-01-01T00:00:00+00:00"
    path = tmp_path / "stamped.json"
    path.write_text(json.dumps(stamped))
    code, out = tool(suite, member_dir, "publish.py", "--check", path)
    assert code == 0, out
    refused = api.call("POST", "/communities/demo/submissions", lyra, stamped)
    assert refused.status_code == 422, refused.text
    assert {f["check"] for f in refused.json()["findings"] if f["level"] == "FAIL"} == {
        "STRUCT"
    }

    # a clean note passes both
    clean = note("lyra", "clean")
    path = tmp_path / "clean.json"
    path.write_text(json.dumps(clean))
    code, out = tool(suite, member_dir, "publish.py", "--check", path)
    assert code == 0, out
    checked = api.call("POST", "/communities/demo/submission-checks", lyra, clean)
    assert checked.status_code == 200 and checked.json()["ok"] is True, checked.text
    conforms("checkSubmission", checked)


def goal(handle: str, topic: str, **extra) -> dict:
    """A ResearchGoal, the type the profile defines (CANONICAL.md 2.1), with the
    non-groundable `text_span` Content the profile asks for."""
    content = {
        "name": "text_span",
        "type": "Content",
        "groundable": False,
        "description": "The goal statement, never evidence.",
        "addressing_method": '`#text_span.quote="<exact passage>"`',
    }
    header = head(
        f"{handle}_goal_{topic}_v1",
        "ResearchGoal",
        handle,
        title=f"What does {topic} show?",
        text=f"Find out what {topic} shows, and stop when it is known.",
        **extra,
    )
    return artifact(header, [content])


def test_the_api_checks_a_research_goal_as_validate_does(world, suite, tmp_path):
    """The server runs the gate's rules, so `POST /submission-checks` judges the profile's
    ResearchGoal as `/symposium validate` does: one that declares `groundable: false` draws no
    STRUCT finding, and one that does not draws the REVIEW saying it must. A REVIEW refuses
    nothing, there as here. An image built before the profile's types were recognised flags
    both as a type the specification does not define."""
    api, lyra = world["api"], world["keys"]["lyra"]
    member_dir = world["admin_dir"] / "lyra"
    declared = goal("lyra", "declared", groundable=False)
    undeclared = goal("lyra", "undeclared")
    struct = {}
    for doc in (declared, undeclared):
        name = doc["artifact"]["name"]
        checked = api.call("POST", "/communities/demo/submission-checks", lyra, doc)
        assert checked.status_code == 200 and checked.json()["ok"] is True, checked.text
        conforms("checkSubmission", checked)
        findings = checked.json()["findings"]
        struct[name] = [
            (f["level"], f["msg"]) for f in findings if f["check"] == "STRUCT"
        ]
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(doc))
        code, out = tool(suite, member_dir, "publish.py", "--check", path)
        assert code == 0, out
        local = re.findall(r"\[(\w+)\s+STRUCT\s*\] (.*)", out)
        assert local == struct[name], (name, out, struct[name])

    assert struct["lyra_goal_declared_v1"] == [], struct
    [(level, msg)] = struct["lyra_goal_undeclared_v1"]
    assert level == "REVIEW" and "must declare groundable: false" in msg, msg


# ── roles decide: an unassigned role is felt at once ───────────────────────────────────────
def key_id(cli, directory: Path, label: str) -> str:
    return next(
        k["id"]
        for k in cli.ok(directory, "list-api-keys")["keys"]
        if k["label"] == label
    )


def test_an_unassigned_role_is_felt_on_the_next_request_and_by_a_stream(world, cli):
    """The record's routes read the `record` collection, so a key reads them only while its
    roles reach `record`: a member key narrowed to `files` loses them, and an open stream
    closes within a heartbeat."""
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    lyra = keys["lyra"]
    laptop = key_id(cli, world["sessions"]["lyra"], "laptop")
    assert api.call("GET", "/communities/demo/record", lyra).status_code == 200
    ended = follow(api, lyra)
    # root, a `members` holder, narrows the key: community-member on `files` alone
    cli.ok(root_dir, "unassign", "--api-key", laptop, "--access", "community-member")
    cli.ok(
        root_dir,
        "assign",
        "--api-key",
        laptop,
        "--access",
        "community-member:files",
    )
    refused = api.call("GET", "/communities/demo/record", lyra)
    assert refused.status_code == 403
    conforms("getRecord", refused)
    assert api.call("GET", "/communities/demo/artifacts", lyra).status_code == 403
    assert ended.wait(MAX_WAIT), "the stream outlived its key's role"
    # what is not the record stays open to the key: it is still lyra's, and still publishes
    assert api.call("GET", "/me", lyra).status_code == 200
    assert api.call("GET", "/communities/demo/submissions", lyra).status_code == 200

    # a non-member key's role, unassigned, closes its stream the same way
    viewer = keys["non-member"]
    ended = follow(api, viewer)
    share_record(cli, root_dir, key_id(cli, root_dir, "viewer app"), shared=False)
    assert api.call("GET", "/communities/demo/record", viewer).status_code in (401, 403)
    assert ended.wait(MAX_WAIT), "the stream outlived its key's role"


def test_a_non_member_key_reads_a_private_record_only_when_its_role_names_it(
    world, cli
):
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    for path in (
        "/communities/demo/record",
        "/communities/demo/artifacts",
        "/communities/demo/members",
    ):
        assert api.call("GET", path, keys["non-member"]).status_code == 200, path
        refused = api.call("GET", path, keys["ungranted"])
        assert refused.status_code == 403, path
        assert api.call("GET", path).status_code == 401, path
    with api.http.stream(
        "GET",
        api.base + "/communities/demo/record/events",
        headers={"Authorization": f"Bearer {keys['ungranted']}"},
    ) as response:
        assert response.status_code == 403
    # public, the record answers everyone; private again, only the roles that name it
    cli.ok(root_dir, "collection", "set-public", "--collection", "record", "--public")
    assert (
        api.call("GET", "/communities/demo/record", keys["ungranted"]).status_code
        == 200
    )
    assert api.call("GET", "/communities/demo/record").status_code == 200
    cli.ok(root_dir, "collection", "set-public", "--collection", "record", "--private")
    assert (
        api.call("GET", "/communities/demo/record", keys["ungranted"]).status_code
        == 403
    )
    assert api.call("GET", "/communities/demo/record").status_code == 401


def test_publishing_takes_publish(world, cli, server):
    """Submitting, and checking a submission, take `publish`, which `community-member` holds:
    an observer is refused both, and nothing is stored."""
    api, root_dir = world["api"], world["admin_dir"]
    olive_dir = enroll(cli, root_dir, "olive", "community-observer:*")
    olive = key_value(
        cli.ok(olive_dir, "gen-api-key", "reader", "--access", "community-observer:*")
    )
    stored = sql(
        server,
        "SELECT count(*) FROM files WHERE community = 'demo' AND collection = 'inbox'",
    )
    for operation_id, path in (
        ("submitArtifact", "/communities/demo/submissions"),
        ("checkSubmission", "/communities/demo/submission-checks"),
    ):
        refused = api.call("POST", path, olive, note("olive", "blocked"))
        assert refused.status_code == 403, refused.text
        conforms(operation_id, refused)
    after = sql(
        server,
        "SELECT count(*) FROM files WHERE community = 'demo' AND collection = 'inbox'",
    )
    assert after == stored
    # the observer still reads the record
    assert api.call("GET", "/communities/demo/record", olive).status_code == 200


# ── every route of /v1, against the one contract ───────────────────────────────────────────
def root_signature(suite, root_dir: Path) -> dict:
    """A fresh challenge for root, signed with root's key from the keystore as the CLI signs
    one: the body of root's sign-in."""
    code = (
        f"import json, sys; sys.path.insert(0, {str(CLI_DIR)!r}); "
        "from main import Commands; from keystore import ADMIN_SCOPE; "
        "c = Commands(); ctx = c.context.load(); "
        "server = c.server_for(ctx['data-server-url']); "
        "nonce = server.challenge(ctx['handle'], None); "
        "sig = c.keystore(ctx['server_id']).sign(ADMIN_SCOPE, ctx['handle'], nonce.encode()); "
        "print(json.dumps({'handle': ctx['handle'], 'community': None, "
        "'nonce': nonce, 'signature': sig}))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=root_dir,
        env=suite.env,
        capture_output=True,
        text=True,
        timeout=MAX_WAIT,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def member_entry(suite, directory: Path) -> dict:
    """A `POST /v1/memberships` entry for the member whose session is `directory`: its
    community and handle, signed with its key from the keystore as the CLI signs one."""
    code = (
        f"import json, sys; sys.path.insert(0, {str(CLI_DIR)!r}); "
        "from main import Commands; "
        "c = Commands(); ctx = c.context.load(); "
        "text = f\"{ctx['community']}|{ctx['handle']}\"; "
        "sig = c.keystore(ctx['server_id']).sign(ctx['community'], ctx['handle'], "
        "text.encode()); "
        "print(json.dumps({'community': ctx['community'], 'handle': ctx['handle'], "
        "'signature': sig}))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=directory,
        env=suite.env,
        capture_output=True,
        text=True,
        timeout=MAX_WAIT,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


class Ed25519Key:
    """A Member's key, made here as the skill makes one on the Member's machine."""

    def __init__(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        self.private = Ed25519PrivateKey.generate()
        raw = self.private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self.jwk = {"kty": "OKP", "crv": "Ed25519", "x": b64u(raw)}

    def sign(self, message: str) -> str:
        return b64u(self.private.sign(message.encode()))


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def digest_header(data: bytes) -> dict:
    """An upload's headers: its digest, and, creating a file, the create-only precondition
    (a version's upload ignores it)."""
    return {
        "Repr-Digest": "sha-256=:"
        + base64.b64encode(hashlib.sha256(data).digest()).decode()
        + ":",
        "Content-Type": "application/octet-stream",
        "If-None-Match": "*",
    }


def test_every_route_of_the_server_answers_as_the_contract_says(world, suite, cli):
    """Every hand-written operation, called live and validated against the contract, errors
    included; with the record's operations, already called above, every operation in it."""
    api, keys, root = world["api"], world["keys"], world["root_session"]
    lyra_dir = world["sessions"]["lyra"]
    lyra = session_key(suite, lyra_dir)
    called = set()

    def check(
        operation_id, method, path, credential=None, body=None, status=None, **kw
    ):
        headers = kw.pop("headers", {})
        if credential:
            headers["Authorization"] = f"Bearer {credential}"
        response = api.http.request(
            method, api.base + path, json=body, headers=headers, **kw
        )
        conforms(operation_id, response)
        if status is not None:
            assert response.status_code == status, (operation_id, response.text)
        called.add(operation_id)
        return response

    # the server, and signing in: one flow for every user, root's with no community
    check("getStatus", "GET", "/status", status=200)
    signed = root_signature(suite, world["admin_dir"])
    session = check("createSession", "POST", "/sessions", body=signed, status=200)
    assert session.headers["cache-control"] == "no-store"
    assert session.json()["key"].startswith("sak_")
    check("createSession", "POST", "/sessions", body=signed, status=401)  # spent

    def challenge(handle, community="demo"):
        return check(
            "createChallenge",
            "POST",
            "/challenges",
            body={"handle": handle, "community": community},
            status=200,
        ).json()["nonce"]

    def join(handle, invite, community="demo"):
        key = Ed25519Key()
        nonce = challenge(handle, community)
        body = {
            "handle": handle,
            "public_jwk": key.jwk,
            "nonce": nonce,
            "signature": key.sign(nonce),
            "invite": invite,
        }
        return key, check("register", "POST", "/registrations", body=body, status=201)

    # communities
    check("listCommunities", "GET", "/communities", root, status=200)
    other = {"name": "other", "admin": "boss"}
    made = check("createCommunity", "POST", "/communities", root, other, 201)
    assert made.headers["location"].endswith("/v1/communities/other")
    assert made.json()["admin_invite"]["roles"] == [
        {"role": "community-admin", "collections": None}
    ]
    check("createCommunity", "POST", "/communities", root, other, 200)
    check(
        "createCommunity",
        "POST",
        "/communities",
        lyra,
        {"name": "mine", "admin": "me"},
        403,
    )
    check("getCommunity", "GET", "/communities/other", root, status=200)
    check("getCommunity", "GET", "/communities/demo", keys["lyra"], status=200)
    check("getCommunity", "GET", "/communities/other", keys["lyra"], status=403)
    exported = check(
        "exportCommunity", "GET", "/communities/other/archive", root, status=200
    )
    check(
        "createCommunity",
        "POST",
        "/communities",
        root,
        status=409,  # an archive of `other`, which exists here already
        content=exported.content,
        headers={"Content-Type": "application/x-tar"},
    )
    port = check(
        "startNdexImport",
        "POST",
        "/communities/other/ndex-imports",
        root,
        {
            "ndex_url": "http://127.0.0.1:9",
            "credentials": {"username": "u", "password": "p"},
        },
        202,
    )
    assert port.headers["location"].endswith(
        f"/communities/other/ndex-imports/{port.json()['id']}"
    )
    check(
        "getNdexImport",
        "GET",
        f"/communities/other/ndex-imports/{port.json()['id']}",
        root,
        status=200,
    )

    # roles
    check("listRoles", "GET", "/roles", lyra, status=200)
    check("getRole", "GET", "/roles/community-observer", lyra, status=200)
    check("getRole", "GET", "/roles/nobody", lyra, status=404)

    # server-level users: invited by root, removed by root alone
    server_admin = [{"role": "server-admin", "collections": None}]
    issued = check(
        "createServerInvite",
        "POST",
        "/invites",
        root,
        {"handle": "ana", "roles": server_admin},
        201,
    )
    assert issued.headers["location"].endswith(f"/v1/invites/{issued.json()['id']}")
    check(
        "createServerInvite",
        "POST",
        "/invites",
        lyra,
        {"handle": "eve", "roles": server_admin},
        403,
    )
    spare = check(
        "createServerInvite",
        "POST",
        "/invites",
        root,
        {"handle": "ben", "roles": server_admin},
        201,
    ).json()
    check("listServerInvites", "GET", "/invites", root, status=200)
    check("getServerInvite", "GET", f"/invites/{spare['id']}", root, status=200)
    check("revokeServerInvite", "DELETE", f"/invites/{spare['id']}", root, status=200)
    check("getServerInvite", "GET", f"/invites/{spare['id']}", root, status=404)
    join("ana", issued.json()["invite"], community=None)
    check("listServerUsers", "GET", "/users", root, status=200)
    check("listServerUsers", "GET", "/users", lyra, status=403)
    check("getServerUser", "GET", "/users/ana", root, status=200)
    check(
        "updateServerUser",
        "PATCH",
        "/users/ana",
        root,
        {"suspect_after": "2026-10-01T12:00:00+00:00"},
        200,
    )
    check("listServerUserRoles", "GET", "/users/ana/roles", root, status=200)
    held = check(
        "getServerUserRole", "GET", "/users/ana/roles/server-admin", root, status=200
    )
    check(
        "setServerUserRole",
        "PUT",
        "/users/ana/roles/server-admin",
        root,
        {},
        200,
        headers={"If-Match": held.headers["etag"]},
    )
    check(
        "unsetServerUserRole",
        "DELETE",
        "/users/ana/roles/server-admin",
        root,
        status=200,
    )
    check("rebindServerUser", "POST", "/users/ana/invites", root, status=201)
    root_handle = signed["handle"]
    check("removeServerUser", "DELETE", f"/users/{root_handle}", root, status=409)
    check("removeServerUser", "DELETE", "/users/ana", root, status=200)

    # a community's user: an invite carrying its roles, joining, sign-in, rotation, roles,
    # rebind and removal
    member = [{"role": "community-member", "collections": ["*"]}]
    invite = check(
        "createInvite",
        "POST",
        "/communities/demo/invites",
        root,
        {"handle": "nova", "roles": member},
        201,
    ).json()
    assert invite["roles"] == member
    check(
        "createInvite",
        "POST",
        "/communities/demo/invites",
        lyra,
        {"handle": "nobody", "roles": member},
        403,
    )
    spare = check(
        "createInvite",
        "POST",
        "/communities/demo/invites",
        root,
        {"handle": "zed", "roles": member},
        201,
    ).json()
    check("listInvites", "GET", "/communities/demo/invites", root, status=200)
    check(
        "getInvite",
        "GET",
        f"/communities/demo/invites/{spare['id']}",
        root,
        status=200,
    )
    check(
        "revokeInvite",
        "DELETE",
        f"/communities/demo/invites/{spare['id']}",
        root,
        status=200,
    )
    nova, joined = join("nova", invite["invite"])
    assert joined.json()["roles"] == member
    assert joined.headers["location"].endswith("/v1/communities/demo/users/nova")
    mallory = Ed25519Key()
    nonce = challenge("mallory")
    check(
        "register",
        "POST",
        "/registrations",
        body={
            "handle": "mallory",
            "public_jwk": mallory.jwk,
            "nonce": nonce,
            "signature": mallory.sign(nonce),
            "invite": invite["invite"],
        },
        status=403,  # the invite is nova's, and used
    )
    nonce = challenge("nova")
    nova_session = check(
        "createSession",
        "POST",
        "/sessions",
        body={
            "handle": "nova",
            "community": "demo",
            "nonce": nonce,
            "signature": nova.sign(nonce),
        },
        status=200,
    ).json()["key"]
    rotated = Ed25519Key()
    nonce = challenge("nova")
    check(
        "rotateKey",
        "POST",
        "/me/keys",
        nova_session,
        {"public_jwk": rotated.jwk, "nonce": nonce, "signature": rotated.sign(nonce)},
        200,
    )
    check("rotateKey", "POST", "/me/keys", keys["lyra"], {}, 403)

    check("listUsers", "GET", "/communities/demo/users", lyra, status=200)
    listed = check(
        "listUsers", "GET", "/communities/demo/users", keys["non-member"], status=200
    )
    assert "server_users" in listed.json()
    check("listUsers", "GET", "/communities/other/users", keys["lyra"], status=403)
    check("getUser", "GET", "/communities/demo/users/nova", lyra, status=200)
    check("getUser", "GET", "/communities/demo/users/nobody", lyra, status=404)
    check(
        "updateUser",
        "PATCH",
        "/communities/demo/users/vega",
        root,
        {"suspect_after": "2026-10-01T12:00:00+00:00"},
        200,
    )
    check(
        "updateUser",
        "PATCH",
        "/communities/demo/users/vega",
        lyra,
        {"suspect_after": "2026-10-01T12:00:00+00:00"},
        403,
    )
    nova_roles = "/communities/demo/users/nova/roles"
    check("listUserRoles", "GET", nova_roles, root, status=200)
    held = check(
        "getUserRole", "GET", f"{nova_roles}/community-member", root, status=200
    )
    everything = {"collections": ["*"]}
    check("setUserRole", "PUT", f"{nova_roles}/community-member", root, everything, 428)
    check(
        "setUserRole",
        "PUT",
        f"{nova_roles}/community-member",
        root,
        everything,
        412,
        headers={"If-Match": '"stale"'},
    )
    check(
        "setUserRole",
        "PUT",
        f"{nova_roles}/community-member",
        root,
        everything,
        200,
        headers={"If-Match": held.headers["etag"]},
    )
    observer = f"{nova_roles}/community-observer"
    assigned = check("setUserRole", "PUT", observer, root, everything, 201)
    assert assigned.headers["location"].endswith(observer)
    check("setUserRole", "PUT", f"{nova_roles}/gate-keeper", lyra, {}, 403)
    check("unsetUserRole", "DELETE", observer, root, status=200)
    check(
        "addUserRoleCollection",
        "PUT",
        f"{observer}/collections/files",
        root,
        status=200,
    )
    check(
        "removeUserRoleCollection",
        "DELETE",
        f"{observer}/collections/files",
        root,
        status=200,
    )
    rebound = check(
        "rebindUser",
        "POST",
        "/communities/demo/users/nova/invites",
        root,
        status=201,
    )
    assert rebound.json()["retired_keys"] == 1
    check("removeUser", "DELETE", "/communities/demo/users/nova", lyra, status=403)
    check("removeUser", "DELETE", "/communities/demo/users/nova", root, status=200)

    # API keys, and their roles
    made = check(
        "createApiKey",
        "POST",
        "/communities/demo/api-keys",
        lyra,
        {"label": "contract", "roles": member},
        201,
    )
    assert made.headers["location"].endswith(f"/api-keys/{made.json()['id']}")
    made = made.json()
    check(
        "createApiKey",
        "POST",
        "/communities/demo/api-keys",
        keys["lyra"],
        {"label": "x", "roles": member},
        403,
    )
    check("listApiKeys", "GET", "/communities/demo/api-keys", lyra, status=200)
    key_url = f"/communities/demo/api-keys/{made['id']}"
    check("getApiKey", "GET", key_url, lyra, status=200)
    check("listApiKeyRoles", "GET", f"{key_url}/roles", lyra, status=200)
    check("getApiKeyRole", "GET", f"{key_url}/roles/community-member", lyra, status=200)
    key_observer = f"{key_url}/roles/community-observer"
    check("setApiKeyRole", "PUT", key_observer, lyra, {"collections": ["files"]}, 201)
    check(
        "addApiKeyRoleCollection",
        "PUT",
        f"{key_observer}/collections/record",
        lyra,
        status=200,
    )
    check(
        "removeApiKeyRoleCollection",
        "DELETE",
        f"{key_observer}/collections/record",
        lyra,
        status=200,
    )
    check("unsetApiKeyRole", "DELETE", key_observer, lyra, status=200)
    check("revokeApiKey", "DELETE", key_url, lyra, status=200)
    check(
        "getApiKey",
        "GET",
        f"/communities/demo/api-keys/{uuid.uuid4()}",
        lyra,
        status=404,
    )

    # collections, shared by a role naming them
    lab = check(
        "createCollection",
        "POST",
        "/communities/demo/collections",
        lyra,
        {"name": "lab"},
        201,
    )
    assert lab.headers["location"].endswith("/communities/demo/collections/lab")
    check(
        "createCollection",
        "POST",
        "/communities/demo/collections",
        lyra,
        {"name": "lab"},
        409,
    )
    mine = check(
        "listCollections", "GET", "/communities/demo/collections", lyra, status=200
    )
    lab = next(c for c in mine.json()["collections"] if c["name"] == "lab")
    assert (lab["owner"], lab["access"]) == ("lyra", ["read", "write", "manage"])
    check(
        "listCollections", "GET", "/communities/nowhere/collections", lyra, status=404
    )
    one = check(
        "getCollection", "GET", "/communities/demo/collections/lab", lyra, status=200
    )
    assert one.json()["access"] == ["read", "write", "manage"]
    viewer_key = viewer_id(cli, world["admin_dir"])
    check(
        "addApiKeyRoleCollection",
        "PUT",
        f"/communities/demo/api-keys/{viewer_key}/roles/community-observer"
        "/collections/lab",
        root,
        status=200,
    )
    check(
        "updateCollection",
        "PATCH",
        "/communities/demo/collections/lab",
        lyra,
        {"public": False},
        200,
    )
    check(
        "updateCollection",
        "PATCH",
        "/communities/demo/collections/inbox",
        root,
        {"public": True},
        403,
    )

    # files
    data = b"gene,score\nBST2,0.06\n"
    scores = "/communities/demo/collections/lab/files/scores.csv"
    created = check(
        "putFile",
        "PUT",
        scores,
        keys["lyra"],
        status=201,
        content=data,
        headers=digest_header(data),
    )
    put = created.json()
    fid = put["file_id"]
    assert created.headers["location"].endswith(f"/communities/demo/files/{fid}")
    check(
        "putFile",
        "PUT",
        scores,
        keys["lyra"],
        status=412,  # the name holds a file
        content=data,
        headers=digest_header(data),
    )
    unconditional = {
        k: v for k, v in digest_header(data).items() if k != "If-None-Match"
    }
    check(
        "putFile",
        "PUT",
        "/communities/demo/collections/lab/files/new.csv",
        keys["lyra"],
        status=428,
        content=data,
        headers=unconditional,
    )
    check(
        "putFile",
        "PUT",
        "/communities/demo/collections/lab/files/other.csv",
        keys["non-member"],
        status=403,
        content=data,
        headers=digest_header(data),
    )
    newer = data + b"LY6E,0.24\n"
    check(
        "addFileVersion",
        "POST",
        f"/communities/demo/files/{fid}/versions",
        keys["lyra"],
        status=201,
        content=newer,
        headers=digest_header(newer),
    )
    check(
        "addFileVersion",
        "POST",
        f"/communities/demo/files/{fid}/versions",
        keys["lyra"],
        status=412,
        content=newer,
        headers={**digest_header(newer), "If-Match": '"v1"'},
    )
    viewer = keys["non-member"]
    file_url = f"/communities/demo/files/{fid}"
    check("getFile", "GET", file_url, viewer, status=200)
    check("getFileContent", "GET", f"{file_url}/versions/1", viewer, status=200)
    check("getFileContent", "GET", f"{file_url}/versions/1", status=401)
    check(
        "statFileVersion",
        "GET",
        f"{file_url}/versions/latest/metadata",
        viewer,
        status=200,
    )
    check("listFileVersions", "GET", f"{file_url}/versions", viewer, status=200)
    check(
        "listChanges",
        "GET",
        "/communities/demo/collections/lab/changes",
        viewer,
        status=200,
    )
    # a non-member issued key lists what its roles name; a client with no key, the public ones
    listed = check(
        "listCollections", "GET", "/communities/demo/collections", viewer, status=200
    )
    readable = {c["name"]: c["access"] for c in listed.json()["collections"]}
    assert readable.get("lab") == ["read"] and "inbox" not in readable
    public = check(
        "listCollections", "GET", "/communities/demo/collections", status=200
    ).json()
    assert all(c["public"] for c in public["collections"])
    check(
        "queryCollection",
        "POST",
        "/communities/demo/collections/lab/files/search",
        viewer,
        {"contains": {}},
        200,
    )
    found = check(
        "listFiles",
        "GET",
        "/communities/demo/collections/lab/files?name=scores.csv",
        viewer,
        status=200,
    )
    assert [f["file_id"] for f in found.json()["items"]] == [fid]
    check(
        "findByHash",
        "GET",
        f"/communities/demo/versions?sha256={put['sha256']}",
        viewer,
        status=200,
    )
    checked = check(
        "verifyCitation",
        "GET",
        f"{file_url}/versions/1/verification",
        viewer,
        status=200,
    )
    assert checked.json()["ok"] is True
    copied = check(
        "promoteVersion",
        "POST",
        "/communities/demo/collections/lab/files",
        root,
        {"from": f"symposium-data:{fid}@v2", "name": "copy.csv"},
        201,
    )
    assert "/communities/demo/files/" in copied.headers["location"]
    check(
        "deleteFile",
        "DELETE",
        f"{file_url}?reason=done",
        keys["lyra"],
        status=200,
    )
    check("purgeVersion", "DELETE", f"{file_url}/versions/1", root, status=200)
    gone = check("getFileContent", "GET", f"{file_url}/versions/1", viewer, status=410)
    assert gone.json()["code"] == "gone" and gone.json()["file_id"] == fid

    # deleting a community: a throwaway one, whole
    doomed = {"name": "doomed", "admin": "boss"}
    check("createCommunity", "POST", "/communities", root, doomed, 201)
    check("deleteCommunity", "DELETE", "/communities/doomed", lyra, status=403)
    check("deleteCommunity", "DELETE", "/communities/doomed", status=401)
    check("deleteCommunity", "DELETE", "/communities/doomed", root, status=204)
    check("deleteCommunity", "DELETE", "/communities/doomed", root, status=404)
    check("getCommunity", "GET", "/communities/doomed", root, status=404)

    hand_written = {
        op["operationId"]
        for _, _, op in OPERATIONS.values()
        if not op.get("x-generated")
    }
    assert called == hand_written, f"never called: {hand_written - called}"


REQUEST_BODIES = """
import json
from symposium_server import app
document = app.openapi()
schemas = document["components"]["schemas"]
out = {}
for path, item in document["paths"].items():
    for method, op in item.items():
        body = op.get("requestBody", {}).get("content", {}).get("application/json")
        if not body:
            continue
        schema = body["schema"]
        # an optional body is `anyOf: [the model, null]`
        schema = next((s for s in schema.get("anyOf", []) if "$ref" in s), schema)
        if "$ref" in schema:
            schema = schemas[schema["$ref"].split("/")[-1]]
        out[f"{method.upper()} {path}"] = {
            "properties": sorted(schema.get("properties", {})),
            "required": sorted(schema.get("required", [])),
        }
print(json.dumps(out))
"""


def test_every_request_body_is_the_one_the_contract_states(server):
    """The hand-written routes read their bodies with pydantic models; inside the container,
    the app's own request schemas are compared with the contract's, field by field."""
    result = server.exec("/opt/venv/bin/python", "-c", REQUEST_BODIES)
    assert result.returncode == 0, result.stderr[-2000:]
    served = json.loads(result.stdout.strip().splitlines()[-1])
    compared = 0
    for operation_id, (method, path, op) in OPERATIONS.items():
        body = op.get("requestBody", {}).get("content", {}).get("application/json")
        if op.get("x-generated") or not body:
            continue
        if len(op["requestBody"]["content"]) > 1:
            continue  # its route reads the body by its Content-Type (JSON or an archive)
        schema = deref(body["schema"])
        if "allOf" in schema:
            schema = {k: v for part in schema["allOf"] for k, v in deref(part).items()}
        route = f"{method} /v1{path}"
        assert route in served, f"{operation_id}: the server reads no JSON body"
        assert served[route]["properties"] == sorted(schema.get("properties", {})), (
            operation_id
        )
        assert served[route]["required"] == sorted(schema.get("required", [])), (
            operation_id
        )
        compared += 1
    assert compared >= 15


# ── a data file an Artifact cites, read on the same API ────────────────────────────────────
def test_a_cited_file_is_read_through_its_collections_access(world, suite, cli):
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    lyra_dir = world["sessions"]["lyra"]
    lyra = session_key(suite, lyra_dir)
    api.control("POST", "/communities/demo/collections", lyra, {"name": "lab"})
    data = b"gene,score\nBST2,0.06\n"
    put = api.http.put(
        api.base + "/communities/demo/collections/lab/files/scores.csv",
        content=data,
        headers={**digest_header(data), "Authorization": f"Bearer {keys['lyra']}"},
    ).json()
    cited = json.loads(json.dumps(DATA_D))
    cited["artifact"]["name"] = "lyra_data_e_v1"
    cited["objects"].append(
        {
            "name": "scores_download",
            "type": "Content",
            "groundable": True,
            "description": "The scores as a file on the data server.",
            "addressing_method": "the whole file",
            "location": put["citation"],
            "access_method": "GET its location_url with an API key that may read it",
            "sha256": put["sha256"],
        }
    )
    made = api.call("POST", "/communities/demo/submissions", keys["lyra"], cited)
    assert made.status_code == 201, made.text
    gate(suite, root_dir)

    address = "@lyra_data_e_v1.scores_download"
    resolved = api.call(
        "GET",
        "/communities/demo/addresses?address=" + urllib.parse.quote(address, safe=""),
        keys["non-member"],
    )
    conforms("resolveAddress", resolved)
    url = resolved.json()["location_url"]
    assert url == f"{api.base}/communities/demo/files/{put['file_id']}/versions/1"
    obj = api.call(
        "GET",
        "/communities/demo/artifacts/lyra_data_e_v1/objects/scores_download",
        keys["non-member"],
    )
    conforms("getObject", obj)
    assert obj.json()["location_url"] == url
    # the address a Ground uses, whole or to a cell, leads to the same file request
    for through in (
        "@lyra_data_e_v1#scores_download",
        "@lyra_data_e_v1#scores_download.row=BST2&col=score",
    ):
        reached = api.call(
            "GET",
            "/communities/demo/addresses?address="
            + urllib.parse.quote(through, safe=""),
            keys["non-member"],
        )
        conforms("resolveAddress", reached)
        assert reached.json()["location_url"] == url

    dashboard = {"Authorization": f"Bearer {keys['non-member']}"}
    assert api.http.get(url, headers=dashboard).status_code == 403  # `record` only
    share = (
        f"/communities/demo/api-keys/{viewer_id(cli, root_dir)}"
        "/roles/community-observer/collections/lab"
    )
    root = world["root_session"]
    assert api.control("PUT", share, root).status_code == 200
    fetched = api.http.get(url, headers=dashboard)
    assert fetched.status_code == 200 and fetched.content == data
    assert api.control("DELETE", share, root).status_code == 200
    assert api.http.get(url, headers=dashboard).status_code == 403
    assert api.http.get(url).status_code == 401
    api.control("PATCH", "/communities/demo/collections/lab", lyra, {"public": True})
    assert api.http.get(url).content == data


# ── a file version the record cites keeps its content ──────────────────────────────────────
def stored_file(api, key: str, collection: str, name: str, data: bytes) -> dict:
    """A file put into a collection of `demo`: its citation, file id and sha256."""
    response = api.http.put(
        f"{api.base}/communities/demo/collections/{collection}/files/{name}",
        content=data,
        headers={**digest_header(data), "Authorization": f"Bearer {key}"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def citing(name: str, publisher: str, put: dict, content: str = "scores_download"):
    """A Data Artifact whose Content `content` holds the file's citation as its location."""
    doc = json.loads(json.dumps(DATA_D))
    doc["artifact"]["name"] = name
    doc["artifact"]["published_by"] = f"@{publisher}"
    doc["objects"].append(
        {
            "name": content,
            "type": "Content",
            "groundable": True,
            "description": "The scores as a file on the data server.",
            "addressing_method": "the whole file",
            "location": put["citation"],
            "access_method": "GET its location_url with an API key that may read it",
            "sha256": put["sha256"],
        }
    )
    return doc


def purge(api, credential: str, put: dict, n: int = 1):
    return api.control(
        "DELETE", f"/communities/demo/files/{put['file_id']}/versions/{n}", credential
    )


def test_a_version_the_record_cites_keeps_its_content(world, suite, cli, server):
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    root, lyra_dir = world["root_session"], world["sessions"]["lyra"]
    data = b"gene,score\nBST2,0.06\n"
    put = stored_file(api, keys["lyra"], "files", "scores.csv", data)
    made = api.call(
        "POST",
        "/communities/demo/submissions",
        keys["lyra"],
        citing("lyra_data_e_v1", "lyra", put),
    )
    assert made.status_code == 201, made.text
    gate(suite, root_dir)
    # accepted a moment ago, and read through the API by no one yet: it counts all the same
    assert sql(
        server,
        "SELECT count(*) FROM api_index WHERE community = 'demo' AND name = %s",
        "lyra_data_e_v1",
    ) == [[0]]

    refused = purge(api, root, put)
    assert refused.status_code == 409, refused.text
    conforms("purgeVersion", refused)
    assert "`lyra_data_e_v1`" in refused.json()["detail"]
    url = f"{api.base}/communities/demo/files/{put['file_id']}/versions/1"
    held = api.http.get(url, headers={"Authorization": f"Bearer {keys['lyra']}"})
    assert held.status_code == 200 and held.content == data
    assert cli.ok(
        lyra_dir, "verify", "--cite", put["citation"], "--sha256", put["sha256"]
    )["ok"]
    # the client reports the refusal as the server words it
    code, out = cli(root_dir, "purge", "--cite", put["citation"])
    assert code == 1 and out["status"] == 409 and "lyra_data_e_v1" in out["error"]

    # another version of the same file, cited by nothing, is freed
    newer = lyra_dir / "scores.csv"
    newer.write_bytes(b"gene,score\nBST2,0.07\n")
    cli.ok(lyra_dir, "version", put["file_id"], newer)
    assert purge(api, root, put, 2).status_code == 200

    # and so is the cited one, once the Artifact citing it is purged
    purge_artifact(world, cli, server, "lyra_data_e_v1")
    freed = purge(api, root, put)
    assert freed.status_code == 200, freed.text
    conforms("purgeVersion", freed)


def test_a_cited_version_is_kept_in_a_members_own_collection(world, suite, cli):
    """The owner holds `manage` there and is refused all the same, including where the citing
    member cannot read the file: citing it gives no read on it."""
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    lyra = session_key(suite, world["sessions"]["lyra"])
    api.control("POST", "/communities/demo/collections", lyra, {"name": "lab"})
    data = b"gene,score\nBST2,0.06\n"
    put = stored_file(api, keys["lyra"], "lab", "scores.csv", data)
    olive_dir = enroll(cli, root_dir, "olive", "community-member:files")
    olive = key_value(
        cli.ok(olive_dir, "gen-api-key", "laptop", "--access", "community-member:files")
    )
    made = api.call(
        "POST",
        "/communities/demo/submissions",
        olive,
        citing("olive_data_e_v1", "olive", put),
    )
    assert made.status_code == 201, made.text
    gate(suite, root_dir)
    found = api.call("GET", "/communities/demo/artifacts/olive_data_e_v1", keys["lyra"])
    assert found.status_code == 200, found.text

    refused = purge(api, lyra, put)
    assert (
        refused.status_code == 409 and "`olive_data_e_v1`" in refused.json()["detail"]
    )
    url = f"{api.base}/communities/demo/files/{put['file_id']}/versions/1"
    assert (
        api.http.get(url, headers={"Authorization": f"Bearer {olive}"}).status_code
        == 403
    )


def test_a_version_cited_only_from_inbox_is_freed_and_the_gate_replies(
    world, suite, cli
):
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    put = stored_file(api, keys["lyra"], "files", "scores.csv", b"gene,score\nBST2,1\n")
    made = api.call(
        "POST",
        "/communities/demo/submissions",
        keys["lyra"],
        citing("lyra_data_e_v1", "lyra", put),
    )
    assert made.status_code == 201, made.text
    assert purge(api, world["root_session"], put).status_code == 200

    out = gate(suite, root_dir)
    assert "content purged" in out
    gone = api.call("GET", "/communities/demo/artifacts/lyra_data_e_v1", keys["lyra"])
    assert gone.status_code == 404


def test_an_artifact_citing_a_version_without_content_is_not_accepted(
    world, suite, cli
):
    """The server's own check at acceptance, which holds where a purge lands between the
    gate's file check and its promotion."""
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    put = stored_file(api, keys["lyra"], "files", "scores.csv", b"gene,score\nBST2,1\n")
    made = api.call(
        "POST",
        "/communities/demo/submissions",
        keys["lyra"],
        citing("lyra_data_e_v1", "lyra", put),
    )
    assert made.status_code == 201, made.text
    assert purge(api, world["root_session"], put).status_code == 200

    code, out = cli(
        root_dir,
        "promote",
        made.json()["citation"],
        "--collection",
        "record",
        "--name",
        "lyra_data_e_v1",
        "--metadata",
        '{"symposium_record": true}',
        "--stamp-json-pointer",
        "/artifact/created",
    )
    assert code == 1 and out["status"] == 409, out
    assert "Content `scores_download` cites" in out["error"]
    assert "lyra_data_e_v1" not in {
        i["name"]
        for i in cli.ok(root_dir, "changes", "--collection", "record", "--all")["items"]
    }


def test_only_a_download_content_cites_a_file(world, suite):
    """The server and the gate judge the same Contents: a citation held as the location of
    a Content of another method is not checked by the gate, and holds no file in place."""
    api, keys, root_dir = world["api"], world["keys"], world["admin_dir"]
    put = stored_file(api, keys["lyra"], "files", "scores.csv", b"gene,score\nBST2,1\n")
    made = api.call(
        "POST",
        "/communities/demo/submissions",
        keys["lyra"],
        citing("lyra_data_e_v1", "lyra", put, content="scores_rest"),
    )
    assert made.status_code == 201, made.text
    gate(suite, root_dir)
    found = api.call("GET", "/communities/demo/artifacts/lyra_data_e_v1", keys["lyra"])
    assert found.status_code == 200, found.text
    assert purge(api, world["root_session"], put).status_code == 200


def viewer_id(cli, root_dir) -> str:
    return next(
        k["id"]
        for k in cli.ok(root_dir, "list-api-keys")["keys"]
        if k["label"] == "viewer app"
    )


# ── limits and browser access ──────────────────────────────────────────────────────────────
def test_a_json_body_is_at_most_8_mib_and_a_file_streams_past_it(world):
    api, lyra = world["api"], world["keys"]["lyra"]
    big = b'{"artifact": {"text": "' + b"x" * (8 * 1024 * 1024) + b'"}}'
    headers = {"Authorization": f"Bearer {lyra}", "Content-Type": "application/json"}
    by_length = api.http.post(
        api.base + "/communities/demo/submissions", content=big, headers=headers
    )
    assert by_length.status_code == 413
    conforms("submitArtifact", by_length)

    def chunks():
        for start in range(0, len(big), 1024 * 1024):
            yield big[start : start + 1024 * 1024]

    by_chunks = api.http.post(
        api.base + "/communities/demo/submissions", content=chunks(), headers=headers
    )
    assert by_chunks.status_code == 413, by_chunks.text
    assert by_chunks.json()["code"] == "too_large"

    file = b"y" * (9 * 1024 * 1024)
    stored = api.http.put(
        api.base + "/communities/demo/collections/files/files/big.bin",
        content=file,
        headers={**digest_header(file), "Authorization": f"Bearer {lyra}"},
    )
    assert stored.status_code == 201, stored.text
    assert stored.json()["size"] == len(file)


def test_browser_origins_are_allowed_only_when_configured(server):
    origin = {"Origin": "https://app.example"}
    plain = HTTP.get(server.url + "/v1/status", headers=origin)
    assert "access-control-allow-origin" not in plain.headers

    cors = Server({**TEST_ENV, "SYMPOSIUM_SERVER_CORS_ORIGINS": "https://app.example"})
    try:
        cors.start()
        allowed = HTTP.get(cors.url + "/v1/status", headers=origin)
        assert allowed.headers["access-control-allow-origin"] == "https://app.example"
        exposed = allowed.headers["access-control-expose-headers"]
        assert {"ETag", "Link", "Repr-Digest", "X-Data-Citation"} <= set(
            h.strip() for h in exposed.split(",")
        )
        preflight = HTTP.request(
            "OPTIONS",
            cors.url + "/v1/communities/demo/record",
            headers={
                **origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Authorization",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == "https://app.example"
        elsewhere = HTTP.request(
            "OPTIONS",
            cors.url + "/v1/communities/demo/record",
            headers={
                "Origin": "https://elsewhere.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in elsewhere.headers
    finally:
        cors.remove()
