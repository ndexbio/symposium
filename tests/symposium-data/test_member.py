"""The CLI's member side against a real data server, with every setup step done through
the CLI's own commands: joining by invite, files and versions,
collections, sharing by access role and API keys, lookups, verify and promote,
and what rebind-key and suspect-after do to a registered member."""

import hashlib
import json
import stat
from pathlib import Path

import pytest
from suite import KEY_UNUSABLE, Cli, Keychain, encrypt_key, enroll, key_files


def write(directory: Path, name: str, content: bytes) -> Path:
    path = directory / name
    path.write_bytes(content)
    return path


def test_registration_by_invite_file_is_idempotent(root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    again = cli.ok(lyra, "owner", "register")
    assert (
        again["registered"] is False
    )  # already registered with this key: nothing changes
    me = cli.ok(lyra, "owner", "whoami")
    assert me["handle"] == "lyra" and me["community"] == "demo"
    assert me["kind"] == "session"
    assert me["roles"] == [{"role": "community-member", "collections": ["*"]}]
    assert me["context"]["grants"]["publish"] is None
    pubkey = cli.ok(lyra, "owner", "pubkey")
    assert pubkey["fingerprint"] == me["kid"] == again["fingerprint"]
    roster = cli.ok(root_dir, "users", "list")["users"]
    assert [(m["handle"], m["registered"], m["removed"]) for m in roster] == [
        ("lyra", True, None)
    ]
    assert cli.ok(lyra, "users", "list")["users"] == roster  # any member reads it too


def test_each_command_takes_its_grant_and_a_context_without_invite_joins_none(
    root_dir, cli
):
    lyra = enroll(cli, root_dir, "lyra")
    code, out = cli(lyra, "communities", "list")
    assert code == 1 and out["status"] == 403  # communities: server admins
    code, out = cli(root_dir, "owner", "register")
    assert code == 1 and "without an invite" in out["error"]


def test_files_and_versions(root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    v1 = cli.ok(
        lyra,
        "put",
        write(lyra, "data.csv", b"gene,score\nBST2,0.91\n"),
        "--collection",
        "files",
        "--name",
        "data.csv",
        "--metadata",
        '{"kind": "table"}',
        "--content-type",
        "text/csv",
    )
    fid = v1["file_id"]
    assert (
        v1["version"] == 1
        and v1["sha256"] == hashlib.sha256(b"gene,score\nBST2,0.91\n").hexdigest()
    )

    v2 = cli.ok(lyra, "version", fid, write(lyra, "v2.csv", b"gene,score\n"))
    assert v2["version"] == 2 and v2["metadata"] == {"kind": "table"}  # content only
    v3 = cli.ok(lyra, "version", fid, "--metadata", '{"kind": "summary"}')
    assert v3["sha256"] == v2["sha256"]  # metadata only: the content is reused
    code, stale = cli(lyra, "version", fid, "--metadata", "{}", "--if-match", 1)
    assert code == 1 and stale["status"] == 412

    got = cli.ok(lyra, "get", fid, "--out", lyra / "latest.csv", "--version", 2)
    assert (lyra / "latest.csv").read_bytes() == b"gene,score\n" and got[
        "version"
    ] == "2"
    assert cli.ok(lyra, "stat", v1["citation"])["metadata"] == {"kind": "table"}
    assert [v["version"] for v in cli.ok(lyra, "versions", fid)["versions"]] == [
        1,
        2,
        3,
    ]

    deleted = cli.ok(lyra, "delete", fid, "--reason", "superseded")
    assert deleted["deleted"] is True
    assert cli.ok(lyra, "stat", fid, "--version", deleted["version"])["deleted"] is True
    code, bad = cli(lyra, "version", fid)
    assert code == 1 and "a version needs" in bad["error"]
    code, bad = cli(
        lyra,
        "put",
        lyra / "data.csv",
        "--collection",
        "files",
        "--name",
        "x",
        "--metadata",
        "[1]",
    )
    assert code == 1 and "JSON object" in bad["error"]


def test_collections_sharing_and_lookups(root_dir, cli, tmp_path):
    lyra = enroll(cli, root_dir, "lyra")
    vega = enroll(cli, root_dir, "vega", "community-observer:files")
    assert (
        cli.ok(lyra, "collection", "create", "--name", "project")["name"] == "project"
    )
    shared = cli.ok(
        lyra,
        "put",
        write(lyra, "a.txt", b"a"),
        "--collection",
        "project",
        "--name",
        "a.txt",
        "--metadata",
        '{"tag": "x"}',
    )
    code, out = cli(vega, "get", shared["citation"], "--out", tmp_path / "a.txt")
    assert code == 1 and out["status"] == 403  # not shared yet
    # the owner shares it read-only by assigning community-observer with its name
    cli.ok(lyra, "assign", "--handle", "vega", "--access", "community-observer:project")
    assert cli(vega, "get", shared["citation"], "--out", tmp_path / "a.txt")[0] == 0
    code, out = cli(
        vega,
        "put",
        write(vega, "b.txt", b"b"),
        "--collection",
        "project",
        "--name",
        "b.txt",
    )
    assert code == 1 and out["status"] == 403  # read-only
    code, out = cli(
        vega, "assign", "--handle", "lyra", "--access", "community-observer:project"
    )
    assert code == 1 and out["status"] == 403  # only who manages it shares it
    assert (
        cli.ok(lyra, "collection", "set-public", "--collection", "project", "--public")[
            "public"
        ]
        is True
    )
    code, out = cli(
        lyra, "collection", "set-public", "--collection", "inbox", "--public"
    )
    assert code == 1 and out["status"] == 403  # inbox is never public

    found = cli.ok(lyra, "find", "name", "--collection", "project", "--name", "a.txt")
    assert found["file_id"] == shared["file_id"]
    by_hash = cli.ok(lyra, "find", "hash", "--sha256", shared["sha256"])
    assert [i["citation"] for i in by_hash["items"]] == [shared["citation"]]
    meta = cli.ok(
        lyra, "find", "meta", "--collection", "project", "--contains", '{"tag": "x"}'
    )
    assert [i["citation"] for i in meta["items"]] == [shared["citation"]]

    ok = cli.ok(
        lyra, "verify", "--cite", shared["citation"], "--sha256", shared["sha256"]
    )
    assert ok["ok"] is True
    late = cli.ok(
        lyra, "verify", "--cite", shared["citation"], "--before", shared["created"]
    )
    assert late["ok"] is False and "not strictly earlier" in late["reason"]


def test_an_application_key_reads_its_collections_with_no_context(
    root_dir, cli, tmp_path
):
    lyra = enroll(cli, root_dir, "lyra")
    cli.ok(lyra, "collection", "create", "--name", "project")
    put = cli.ok(
        lyra,
        "put",
        write(lyra, "r.txt", b"for a reviewer"),
        "--collection",
        "project",
        "--name",
        "r.txt",
    )
    code, out = cli(lyra, "gen-api-key", "reviewer", "--non-member")
    assert code == 1 and "--access" in out["error"]
    issued = cli.ok(
        lyra,
        "gen-api-key",
        "reviewer",
        "--non-member",
        "--access",
        "community-observer:project",
        "--expires-days",
        1,
    )
    assert "key" not in issued and issued["expires"] is not None  # never printed
    assert issued["member_key"] is False
    assert issued["roles"] == [
        {"role": "community-observer", "collections": ["project"]}
    ]
    key_file = Path(issued["key_file"])
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600
    content = json.loads(key_file.read_text())
    assert content["key"].startswith("sak_") and content["community"] == "demo"
    assert content["api"].endswith("/v1")
    listed = cli.ok(lyra, "list-api-keys")["keys"]
    assert [k["label"] for k in listed] == ["reviewer"] and "key" not in listed[0]

    outsider = tmp_path / "outsider"  # no context at all
    outsider.mkdir()

    def read(name):
        return cli(
            outsider,
            "get",
            put["citation"],
            "--out",
            outsider / name,
            "--api-key-file",
            key_file,
        )

    code, read_out = read("r.txt")
    assert code == 0, read_out
    assert (outsider / "r.txt").read_bytes() == b"for a reviewer"
    assert read_out["sha256"] == put["sha256"]
    cli.ok(
        lyra,
        "unassign",
        "--api-key",
        issued["id"],
        "--access",
        "community-observer:project",
    )
    assert read("withdrawn.txt")[1]["status"] in (401, 403)

    code, out = cli(
        lyra,
        "gen-api-key",
        "everything",
        "--non-member",
        "--access",
        "community-observer:*",
    )
    assert code == 1 and out["status"] == 403  # `*` for an application takes members

    cli.ok(lyra, "revoke-api-key", issued["id"])
    code, out = read("again.txt")
    assert code == 1 and out["status"] == 401  # deleted: refused from the next request
    assert cli.ok(lyra, "list-api-keys")["keys"] == []


def test_a_public_collection_is_read_by_a_key_it_names_nowhere(root_dir, cli, tmp_path):
    lyra = enroll(cli, root_dir, "lyra")
    cli.ok(lyra, "collection", "create", "--name", "open")
    put = cli.ok(
        lyra,
        "put",
        write(lyra, "o.txt", b"for anyone"),
        "--collection",
        "open",
        "--name",
        "o.txt",
    )
    cli.ok(lyra, "collection", "create", "--name", "other")
    issued = cli.ok(
        lyra,
        "gen-api-key",
        "anyone",
        "--non-member",
        "--access",
        "community-observer:other",
    )
    outsider = tmp_path / "outsider"
    outsider.mkdir()

    def read(name):
        return cli(
            outsider,
            "get",
            put["citation"],
            "--out",
            outsider / name,
            "--api-key-file",
            issued["key_file"],
        )

    assert read("private.txt")[1]["status"] == 403
    cli.ok(lyra, "collection", "set-public", "--collection", "open", "--public")
    listed = cli.ok(lyra, "collection", "list")["collections"]
    opened = next(c for c in listed if c["name"] == "open")
    assert (opened["owner"], opened["public"]) == ("lyra", True)
    assert opened["access"] == ["read", "write", "manage"]
    code, out = read("public.txt")
    assert code == 0, out
    assert (outsider / "public.txt").read_bytes() == b"for anyone"
    cli.ok(lyra, "collection", "set-public", "--collection", "open", "--private")
    assert read("private-again.txt")[1]["status"] == 403


def test_a_member_submission_is_promoted_by_the_gate(root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    goal = json.dumps({"artifact": {"name": "goal", "created": None}}).encode()
    submitted = cli.ok(
        lyra,
        "put",
        write(lyra, "goal.json", goal),
        "--collection",
        "inbox",
        "--name",
        "goal-1.json",
        "--content-type",
        "application/json",
        "--metadata",
        '{"symposium_submission": true}',
    )
    code, out = cli(lyra, "promote", submitted["citation"], "--collection", "record")
    assert code == 1 and out["status"] == 403  # promoting into record takes gate

    promoted = cli.ok(
        root_dir,
        "promote",
        submitted["citation"],
        "--collection",
        "record",
        "--name",
        "goal.json",
        "--stamp-json-pointer",
        "/artifact/created",
    )
    assert promoted["created_by"] == "lyra"  # credited to the submitter
    record = cli.ok(root_dir, "changes", "--collection", "record")["items"]
    assert [i["name"] for i in record] == ["goal.json"]
    stamped = cli.ok(
        root_dir, "get", promoted["citation"], "--out", root_dir / "goal.json"
    )
    assert (
        json.loads((root_dir / "goal.json").read_text())["artifact"]["created"]
        == promoted["created"]
    )
    assert stamped["citation"] == promoted["citation"]


def test_a_rotated_key_replaces_the_old_one(root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    before = cli.ok(lyra, "owner", "pubkey")["fingerprint"]
    rotated = cli.ok(lyra, "owner", "rotate")
    assert rotated["fingerprint"] != before
    assert cli.ok(lyra, "owner", "whoami")["kid"] == rotated["fingerprint"]


def test_after_rebind_key_the_old_key_is_refused_and_the_fresh_invite_registers(
    root_dir, cli
):
    lyra = enroll(cli, root_dir, "lyra")
    old = cli.ok(lyra, "owner", "pubkey")["fingerprint"]
    fresh = root_dir / "lyra-fresh.invite"
    assert (
        cli.ok(root_dir, "rebind-key", "--handle", "lyra", "--out", fresh)[
            "retired_keys"
        ]
        == 1
    )
    code, out = cli(lyra, "owner", "whoami")
    assert code == 1 and out["status"] == 401  # the old key is retired

    cli.ok(lyra, "context", "set", "--invite-file", fresh)
    registered = cli.ok(lyra, "owner", "register")
    assert (
        registered["registered"] is True and registered["fingerprint"] != old
    )  # a new key
    assert cli.ok(lyra, "owner", "whoami")["kid"] == registered["fingerprint"]


def test_after_suspect_after_a_members_writes_are_flagged(root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    early = cli.ok(
        lyra,
        "put",
        write(lyra, "early.txt", b"before"),
        "--collection",
        "files",
        "--name",
        "early.txt",
    )
    flagged = cli.ok(
        root_dir, "suspect-after", "--handle", "lyra", "--at", early["created"]
    )
    assert flagged["handle"] == "lyra"
    late = cli.ok(
        lyra,
        "put",
        write(lyra, "late.txt", b"after"),
        "--collection",
        "files",
        "--name",
        "late.txt",
    )
    assert late["suspect"] is True
    assert cli.ok(lyra, "stat", early["citation"])["suspect"] is False
    assert cli.ok(lyra, "owner", "whoami")["suspect_after"].startswith(
        early["created"][:19]
    )


def test_changes_all_pages_through_the_whole_feed(root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    for i in range(3):
        cli.ok(
            lyra,
            "put",
            write(lyra, f"f{i}.txt", b"x%d" % i),
            "--collection",
            "files",
            "--name",
            f"f{i}.txt",
        )
    page = cli.ok(lyra, "changes", "--collection", "files", "--limit", 2)
    assert len(page["items"]) == 2 and page["more"] is True
    whole = cli.ok(lyra, "changes", "--collection", "files", "--limit", 2, "--all")
    assert [i["name"] for i in whole["items"]] == ["f0.txt", "f1.txt", "f2.txt"]
    assert whole["more"] is False and whole["next_since"] == whole["items"][-1]["seq"]
    later = cli.ok(
        lyra,
        "changes",
        "--collection",
        "files",
        "--since",
        whole["next_since"],
        "--all",
    )
    assert later["items"] == []


def test_an_owner_shares_read_access_and_withdraws_it(root_dir, cli, tmp_path):
    lyra = enroll(cli, root_dir, "lyra")
    vega = enroll(cli, root_dir, "vega", "community-observer:files")
    cli.ok(lyra, "collection", "create", "--name", "shared")
    put = cli.ok(
        lyra,
        "put",
        write(lyra, "s.txt", b"for vega"),
        "--collection",
        "shared",
        "--name",
        "s.txt",
    )

    def read(name):
        return cli(vega, "get", put["citation"], "--out", tmp_path / name)

    share = ["--handle", "vega", "--access", "community-observer:shared"]
    assert read("before.txt")[1]["status"] == 403
    shared = cli.ok(lyra, "assign", *share)
    assert shared["roles"] == [
        {"role": "community-observer", "collections": ["files", "shared"]}
    ]
    code, out = read("granted.txt")
    assert code == 0, out
    assert (tmp_path / "granted.txt").read_bytes() == b"for vega"
    cli.ok(lyra, "unassign", *share)
    assert read("withdrawn.txt")[1]["status"] == 403  # from the very next request


def test_a_members_holder_revokes_any_key_of_the_community(root_dir, cli, tmp_path):
    lyra = enroll(cli, root_dir, "lyra")
    cli.ok(lyra, "collection", "create", "--name", "dash")
    issued = cli.ok(
        lyra,
        "gen-api-key",
        "dashboard",
        "--non-member",
        "--access",
        "community-observer:dash",
    )
    seen = {k["id"]: k for k in cli.ok(root_dir, "list-api-keys")["keys"]}
    assert seen[issued["id"]]["member_key"] is False
    cli.ok(root_dir, "revoke-api-key", issued["id"])
    assert cli.ok(lyra, "list-api-keys")["keys"] == []
    code, out = cli(
        tmp_path,
        "get",
        "symposium-data:00000000-0000-0000-0000-000000000000@v1",
        "--out",
        tmp_path / "x",
        "--api-key-file",
        issued["key_file"],
    )
    assert code == 1 and out["status"] == 401  # deleted: refused from the next request


def test_a_purged_version_reports_410_with_its_metadata(root_dir, cli, tmp_path):
    lyra = enroll(cli, root_dir, "lyra")
    put = cli.ok(
        lyra,
        "put",
        write(lyra, "p.txt", b"to purge"),
        "--collection",
        "files",
        "--name",
        "p.txt",
    )
    cli.ok(root_dir, "purge", "--cite", put["citation"])
    code, out = cli(lyra, "get", put["citation"], "--out", tmp_path / "gone.txt")
    assert code == 1 and out["status"] == 410
    assert out["error"] == "the version's content was purged"
    assert (out["citation"], out["file_id"], out["purged"]) == (
        put["citation"],
        put["file_id"],
        True,
    )
    assert "code" not in out and "detail" not in out
    assert not (tmp_path / "gone.txt").exists()


def promote_artifact(root_dir, cli, lyra, header: dict):
    """An artifact into the record, as the gate puts one there: submitted by lyra, promoted,
    and marked a record artifact."""
    doc = {
        "artifact": {
            "specification_version": "1.0",
            "published_by": "@lyra",
            "created": None,
            **header,
        },
        "objects": [],
        "relationships": [],
    }
    name = header["name"]
    submitted = cli.ok(
        lyra,
        "put",
        write(lyra, f"{name}.json", json.dumps(doc).encode()),
        "--collection",
        "inbox",
        "--name",
        f"{name}-1.json",
        "--content-type",
        "application/json",
        "--metadata",
        '{"symposium_submission": true}',
    )
    cli.ok(
        root_dir,
        "promote",
        submitted["citation"],
        "--collection",
        "record",
        "--name",
        f"{name}.json",
        "--stamp-json-pointer",
        "/artifact/created",
        "--metadata",
        '{"symposium_record": true}',
    )


def test_artifacts_lists_by_type_and_artifact_returns_the_document(root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    goals = ["lyra_principal_one_goal_v1", "lyra_principal_two_goal_v1"]
    for name, title in zip(goals, ("The first goal", None)):
        header = {"name": name, "type": "ResearchGoal", "groundable": False}
        header.update({"title": title} if title else {})
        promote_artifact(root_dir, cli, lyra, {**header, "skill": "example-skill"})
    promote_artifact(
        root_dir,
        cli,
        lyra,
        {"name": "lyra_note_one_v1", "type": "NonGroundable", "title": "A note"},
    )

    listed = cli.ok(lyra, "artifacts", "--type", "ResearchGoal")
    assert [i["name"] for i in listed["items"]] == goals
    assert listed["items"][0]["title"] == "The first goal"
    every = cli.ok(lyra, "artifacts")
    assert len(every["items"]) == 3

    # --all follows the `next` cursor to the last page
    page = cli.ok(lyra, "artifacts", "--type", "ResearchGoal", "--limit", 1)
    assert len(page["items"]) == 1 and page["next"]
    whole = cli.ok(lyra, "artifacts", "--type", "ResearchGoal", "--limit", 1, "--all")
    assert [i["name"] for i in whole["items"]] == goals and whole["next"] is None

    # one artifact: its document, every property of its header
    doc = cli.ok(lyra, "artifact", goals[0])
    assert doc["artifact"]["name"] == goals[0]
    assert doc["artifact"]["skill"] == "example-skill"
    assert doc["artifact"]["title"] == "The first goal"

    code, out = cli(lyra, "artifact", "lyra_principal_missing_goal_v1")
    assert code == 1 and out["status"] == 404


def test_artifacts_take_read_on_the_record(root_dir, cli):
    """A user whose `read` names another collection, not `record`, is refused both commands."""
    vega = enroll(cli, root_dir, "vega", access="community-observer:files")
    code, out = cli(vega, "artifacts", "--type", "ResearchGoal")
    assert code == 1 and out["status"] == 403
    code, out = cli(vega, "artifact", "lyra_principal_one_goal_v1")
    assert code == 1 and out["status"] == 403


@pytest.fixture
def lyra_alone(root_dir, cli, tmp_path):
    """lyra, joined to demo on a machine of its own, whose key is then encrypted.
    -> (its CLI, its directory, its keychain, its key file, the file's bytes)"""
    chain = Keychain(tmp_path / "keychain")
    home = tmp_path / "home"
    home.mkdir()
    mine = Cli(cli.program, {**cli.env, **chain.env, "HOME": str(home)})
    invite = root_dir / "lyra.invite"
    cli.ok(
        root_dir, "invite", "--handle", "lyra", "--access", "community-member:*",
        "--out", invite,
    )  # fmt: skip
    directory = tmp_path / "lyra"
    directory.mkdir()
    mine.ok(directory, "context", "set", "--invite-file", invite)
    assert mine.ok(directory, "owner", "register")["registered"] is True
    [path] = key_files(home)
    return mine, directory, chain, path, encrypt_key(path)


@pytest.mark.parametrize("reason", Keychain.REFUSALS)
def test_a_rebound_member_joins_again_over_a_key_that_cannot_be_opened(
    root_dir, cli, lyra_alone, reason
):
    mine, lyra, chain, path, before = lyra_alone
    chain.answer(Keychain.REFUSALS[reason])
    code, out = mine(lyra, "owner", "whoami")
    assert code == KEY_UNUSABLE and out["key_error"] == reason
    assert "rebind-key --handle lyra --community demo" in out["error"]
    old = mine.ok(lyra, "owner", "pubkey")["fingerprint"]

    fresh = root_dir / "lyra-fresh.invite"
    cli.ok(root_dir, "rebind-key", "--handle", "lyra", "--out", fresh)
    mine.ok(lyra, "context", "set", "--invite-file", fresh)
    joined = mine.ok(lyra, "owner", "register")
    assert joined["registered"] is True and joined["fingerprint"] != old
    assert path.read_bytes().startswith(b"-----BEGIN PRIVATE KEY-----")
    chain.answer(Keychain.CANCELLED)
    assert mine.ok(lyra, "owner", "whoami")["kid"] == joined["fingerprint"]
    assert chain.log() == []


@pytest.mark.parametrize("reason", Keychain.REFUSALS)
def test_a_used_invite_replaces_no_key_and_both_causes_are_given(lyra_alone, reason):
    mine, lyra, chain, path, before = lyra_alone
    chain.answer(Keychain.REFUSALS[reason])
    code, out = mine(lyra, "owner", "register")
    assert code == KEY_UNUSABLE and out["key_error"] == reason and out["status"] == 403
    assert "The key for lyra in demo" in out["error"]
    assert "a valid, unused invite for this handle is required" in out["error"]
    assert path.read_bytes() == before
    assert sorted(p.name for p in path.parent.iterdir()) == [
        "lyra.ed25519.pem",
        "lyra.pub.jwk",
    ]
    chain.answer(Keychain.OPENS)  # the key still registered opens again
    assert mine.ok(lyra, "owner", "register")["registered"] is False
