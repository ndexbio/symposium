"""The member's side of the workflow on the data server: `publish.py` submits into the
community's `inbox`, and `sync.py` keeps the session's copy of the record (`./record`)
current from the `record` feed and lists the gate's replies. The gate's part (promote, reply)
is done here through root's community session and the CLI, as the gate does it."""

import json
import subprocess
import sys
from pathlib import Path

from harness import MAX_WAIT
from suite import REPO, enroll

TOOLS = REPO / "tools"


def tool(suite, cwd: Path, script: str, *args) -> tuple[int, str]:
    """Run a toolchain script the way the skill will: in the session's directory."""
    result = subprocess.run(
        [sys.executable, str(TOOLS / script), *map(str, args)],
        cwd=cwd,
        env=suite.env,
        capture_output=True,
        text=True,
        timeout=MAX_WAIT,
    )
    return result.returncode, result.stdout + result.stderr


def note(directory: Path, handle: str, topic: str) -> Path:
    """A small, valid artifact for `handle` to publish."""
    name = f"{handle}_note_{topic}_v1"
    path = directory / f"{name}.json"
    path.write_text(
        json.dumps(
            {
                "artifact": {
                    "name": name,
                    "type": "NonGroundable",
                    "specification_version": "1.0",
                    "published_by": f"@{handle}",
                    "created": None,
                    "title": f"A note on {topic}",
                    "authors": [handle],
                    "text": f"A short note on {topic}, for the workflow tests.",
                },
                "objects": [],
                "relationships": [],
            }
        )
    )
    return path


def submissions(cli, directory: Path) -> list:
    return cli.ok(directory, "changes", "--collection", "inbox", "--all")["items"]


def accept(cli, root_dir: Path, submission: dict) -> dict:
    """What the gate does on acceptance: promote into `record`, stamping the server's clock."""
    name = submission["name"].split("@")[0]
    return cli.ok(
        root_dir,
        "promote",
        submission["citation"],
        "--collection",
        "record",
        "--name",
        name,
        "--metadata",
        '{"symposium_record": true}',
        "--stamp-json-pointer",
        "/artifact/created",
    )


def test_publish_check_needs_the_data_server(suite, root_dir, cli):
    # nothing validates offline: `--check` syncs first, and stops when the server is unreachable
    lyra = enroll(cli, root_dir, "lyra")
    context = lyra / ".symposium" / "context.json"
    unreachable = json.loads(context.read_text())
    unreachable["data-server-url"] = "http://127.0.0.1:9"  # nothing answers there
    context.write_text(json.dumps(unreachable))
    code, out = tool(suite, lyra, "publish.py", "--check", note(lyra, "lyra", "check"))
    assert code == 1 and "could not be reached" in out and "nothing was checked" in out
    assert "spec ok" not in out


def test_publish_validates_against_the_record_as_it_stands_now(suite, root_dir, cli):
    # vega never ran sync after lyra's note was accepted; publish syncs first, so vega's note
    # citing it resolves, and vega's copy of the record now holds it
    lyra = enroll(cli, root_dir, "lyra")
    vega = enroll(cli, root_dir, "vega")
    assert tool(suite, lyra, "publish.py", note(lyra, "lyra", "seed"))[0] == 0
    accept(cli, root_dir, submissions(cli, root_dir)[0])
    citing = note(vega, "vega", "reply")
    artifact = json.loads(citing.read_text())
    artifact["artifact"]["text"] = "Following [lyra's note](@lyra_note_seed_v1)."
    citing.write_text(json.dumps(artifact))
    code, out = tool(suite, vega, "publish.py", "--check", citing)
    assert code == 0, out
    assert (vega / "record" / "lyra_note_seed_v1.json").exists()


def test_publish_submits_into_inbox_for_the_admin_only(suite, root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    vega = enroll(cli, root_dir, "vega")
    code, out = tool(suite, lyra, "publish.py", note(lyra, "lyra", "inbox"))
    assert code == 0, out
    assert "submitted  symposium-data:" in out

    [item] = submissions(cli, root_dir)
    assert item["name"].startswith("lyra_note_inbox_v1@")
    assert item["metadata"] == {"symposium_submission": True}
    assert item["created_by"] == "lyra"
    assert submissions(cli, vega) == []  # another member never sees it

    code, out = tool(suite, lyra, "publish.py", note(lyra, "vega", "not_mine"))
    assert (
        code == 1
        and "name must be prefixed 'lyra_'" in out
        and "nothing uploaded" in out
    )


def test_sync_applies_the_record_in_order_and_is_idempotent(suite, root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    vega = enroll(cli, root_dir, "vega")
    for topic in ("first", "second"):
        assert tool(suite, lyra, "publish.py", note(lyra, "lyra", topic))[0] == 0
    for submission in submissions(cli, root_dir):
        accept(cli, root_dir, submission)

    code, out = tool(suite, vega, "sync.py")
    assert code == 0, out
    assert "+2: lyra_note_first_v1, lyra_note_second_v1" in out
    held = {
        p.stem: json.loads(p.read_text()) for p in (vega / "record").glob("lyra_*.json")
    }
    assert sorted(held) == ["lyra_note_first_v1", "lyra_note_second_v1"]
    first, second = (held[n]["artifact"]["created"] for n in sorted(held))
    assert (
        first and second and first < second
    )  # the server's clock, stamped on acceptance
    manifest = json.loads((vega / "record" / "manifest.json").read_text())
    assert manifest["build"] == 1 and manifest["artifacts"] == 2

    code, out = tool(suite, vega, "sync.py")
    assert code == 0 and "up to date — 2 artifact(s)" in out


def test_sync_lists_a_reply_only_to_its_recipient(suite, root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    vega = enroll(cli, root_dir, "vega")
    reply = root_dir / "reply.json"
    reply.write_text(json.dumps({"reply": "rejected"}))
    cli.ok(
        root_dir,
        "put",
        reply,
        "--collection",
        "inbox",
        "--name",
        "demo-admin_REPLY_lyra_note_x_v1@2026-10-04T00:00:00Z",
        "--metadata",
        json.dumps(
            {
                "symposium_reply": True,
                "symposium_in_reply_to": "lyra_note_x_v1",
                "recipients": ["lyra"],
            }
        ),
    )
    code, out = tool(suite, lyra, "sync.py")
    assert code == 0 and "reply from the gate: demo-admin_REPLY_lyra_note_x_v1" in out
    assert "(re lyra_note_x_v1)" in out
    code, out = tool(suite, lyra, "sync.py")
    assert code == 0 and "reply from the gate" not in out  # listed once
    code, out = tool(suite, vega, "sync.py")
    assert code == 0 and "reply from the gate" not in out


def message(directory: Path, handle: str, topic: str, recipients: list) -> Path:
    """A small, valid Message from `handle` to `recipients` (Member addresses)."""
    name = f"{handle}_msg_{topic}_v1"
    path = directory / f"{name}.json"
    path.write_text(
        json.dumps(
            {
                "artifact": {
                    "name": name,
                    "type": "Message",
                    "specification_version": "1.0",
                    "published_by": f"@{handle}",
                    "created": None,
                    "title": f"About {topic}",
                    "recipients": recipients,
                    "text": f"A short Message about {topic}, for the workflow tests.",
                },
                "objects": [],
                "relationships": [],
            }
        )
    )
    return path


def test_sync_lists_a_message_only_to_its_recipient_and_once(suite, root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    vega = enroll(cli, root_dir, "vega")
    nova = enroll(cli, root_dir, "nova")
    sent = message(lyra, "lyra", "kickoff", ["@vega"])
    assert tool(suite, lyra, "publish.py", sent)[0] == 0
    accept(cli, root_dir, submissions(cli, root_dir)[0])

    code, out = tool(suite, vega, "sync.py")
    assert code == 0, out
    assert "message for you from @lyra: About kickoff (@lyra_msg_kickoff_v1)" in out
    code, out = tool(suite, vega, "sync.py")
    assert code == 0 and "message for you" not in out  # listed once
    for other in (nova, lyra):  # not a recipient; the sender
        code, out = tool(suite, other, "sync.py")
        assert code == 0 and "message for you" not in out, out


def test_sync_reports_an_unreachable_server_and_keeps_the_copy(suite, root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    assert tool(suite, lyra, "sync.py")[0] == 0
    context = lyra / ".symposium" / "context.json"
    unreachable = json.loads(context.read_text())
    unreachable["data-server-url"] = "http://127.0.0.1:9"
    context.write_text(json.dumps(unreachable))
    code, out = tool(suite, lyra, "sync.py")
    assert (
        code == 1 and "COULD NOT REACH THE SERVER" in out and "may now be STALE" in out
    )


def test_setup_syncs_the_record_after_registering(suite, root_dir, cli, skill):
    lyra = enroll(cli, root_dir, "lyra")
    assert tool(suite, lyra, "publish.py", note(lyra, "lyra", "seed"))[0] == 0
    accept(cli, root_dir, submissions(cli, root_dir)[0])

    invite = root_dir / "vega.invite"
    cli.ok(
        root_dir,
        "invite",
        "--handle",
        "vega",
        "--access",
        "community-member:*",
        "--out",
        invite,
    )
    joined = skill.ok(root_dir, "setup", "--invite-file", invite)
    assert joined["registered"] is True and joined["record"]["artifacts"] == 1
    vega = (
        suite.home / ".symposium" / "member" / "demo" / "vega"
    )  # the session setup made
    assert (vega / "record" / "lyra_note_seed_v1.json").exists()


def send(suite, cli, root_dir: Path, member: Path, artifact: Path):
    """Publish `artifact` from `member` and accept it, picking its submission by name: the
    inbox keeps every submission, so the first one is not always this one."""
    assert tool(suite, member, "publish.py", artifact)[0] == 0
    name = json.loads(artifact.read_text())["artifact"]["name"]
    mine = [s for s in submissions(cli, root_dir) if s["name"].split("@")[0] == name]
    accept(cli, root_dir, mine[-1])


def test_setup_and_publish_list_a_message_waiting_for_you(suite, root_dir, cli, skill):
    # A member agent asked only to join and publish runs `setup` and `publish`, never `sync`.
    # Both sync first; a Message to the member that those passes bring in must be listed there,
    # once, or the member is never told it is waiting (the F9 scenario: 2 of 5 fresh agents).
    # A Message addresses a member once it has joined: vega joins, lyra writes to it, and
    # vega's setup is the first pass that brings the Message in.
    lyra = enroll(cli, root_dir, "lyra")
    invite = root_dir / "vega.invite"
    cli.ok(
        root_dir,
        "invite",
        "--handle",
        "vega",
        "--access",
        "community-member:*",
        "--out",
        invite,
    )
    joining = root_dir / "vega-joining"
    joining.mkdir()
    cli.ok(joining, "context", "set", "--invite-file", invite)
    cli.ok(joining, "owner", "register")
    send(suite, cli, root_dir, lyra, message(lyra, "lyra", "welcome", ["@vega"]))

    joined = skill.ok(root_dir, "setup", "--invite-file", invite)
    assert joined["registered"] is False  # joined already, with this machine's key
    assert joined["messages_for_you"] == [
        "message for you from @lyra: About welcome (@lyra_msg_welcome_v1)"
    ]
    vega = suite.home / ".symposium" / "member" / "demo" / "vega"

    send(suite, cli, root_dir, lyra, message(lyra, "lyra", "handoff", ["@vega"]))
    code, out = tool(suite, vega, "publish.py", "--check", note(vega, "vega", "intro"))
    assert code == 0, out
    listed = [line.strip() for line in out.splitlines() if "message for you" in line]
    assert listed == [
        "message for you from @lyra: About handoff (@lyra_msg_handoff_v1)"
    ], out

    code, out = tool(suite, vega, "sync.py")  # each was listed once, where it arrived
    assert code == 0 and "message for you" not in out, out


def test_sync_messages_lists_every_message_to_you_newest_first(suite, root_dir, cli):
    # `sync --messages` lists them all again, the one already listed included, and marks
    # `new` only the one no command had listed yet
    lyra = enroll(cli, root_dir, "lyra")
    vega = enroll(cli, root_dir, "vega")
    send(suite, cli, root_dir, lyra, message(lyra, "lyra", "first", ["@vega"]))
    assert tool(suite, vega, "sync.py")[0] == 0  # lists the first
    send(suite, cli, root_dir, lyra, message(lyra, "lyra", "second", ["@vega"]))

    code, out = tool(suite, vega, "sync.py", "--messages")
    assert code == 0, out
    lines = [line.strip() for line in out.splitlines() if "from @lyra" in line]
    assert len(lines) == 2, out
    assert lines[0].startswith("new") and "(@lyra_msg_second_v1)" in lines[0], out
    assert not lines[1].startswith("new") and "(@lyra_msg_first_v1)" in lines[1], out


def test_an_address_to_a_member_who_has_not_published_resolves(suite, root_dir, cli):
    # vega has joined but never published: `@vega` must still resolve in `publish --check`,
    # through the live roster, as it will at the gate
    lyra = enroll(cli, root_dir, "lyra")
    enroll(cli, root_dir, "vega")
    message = lyra / "lyra_msg_hello_v1.json"
    message.write_text(
        json.dumps(
            {
                "artifact": {
                    "name": "lyra_msg_hello_v1",
                    "type": "Message",
                    "specification_version": "1.0",
                    "published_by": "@lyra",
                    "created": None,
                    "title": "Hello",
                    "recipients": ["@vega"],
                    "text": "A message to a member who has not published yet.",
                },
                "objects": [],
                "relationships": [],
            }
        )
    )
    code, out = tool(suite, lyra, "publish.py", "--check", message)
    assert code == 0, out  # the live roster names vega; nothing is kept for offline use
    assert not (lyra / "record" / ".roster.json").exists()


def test_publishing_takes_publish_and_a_member_has_no_type_limit_by_default(
    suite, root_dir, cli
):
    lyra = enroll(cli, root_dir, "lyra")
    olive = enroll(cli, root_dir, "olive", "community-observer:*")
    root = cli.ok(root_dir, "context", "show")["context"]["handle"]

    def goal(directory: Path, handle: str) -> Path:
        path = directory / f"{handle}_goal_{directory.name}_v1.json"
        path.write_text(
            json.dumps(
                {
                    "artifact": {
                        "name": path.stem,
                        "type": "ResearchGoal",
                        "specification_version": "1.0",
                        "published_by": f"@{handle}",
                        "created": None,
                        "title": "A goal",
                        "text": "Find what the community needs to know.",
                    },
                    "objects": [],
                    "relationships": [],
                }
            )
        )
        return path

    # administrative roles hold no publish, and an observer only reads
    for directory, handle in ((root_dir, root), (olive, "olive")):
        code, out = tool(suite, directory, "publish.py", goal(directory, handle))
        assert code == 1 and "takes the `publish` grant" in out, out
    assert submissions(cli, root_dir) == []
    # a member with no --role publishes with no type limit
    code, out = tool(suite, lyra, "publish.py", goal(lyra, "lyra"))
    assert code == 0 and "submitted  symposium-data:" in out, out


def test_allow_types_widens_a_role_for_that_submission_alone(suite, root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    claims = lyra / "lyra_hypothesize_fxr_claim_set_v1.json"
    claims.write_text(
        json.dumps(
            {
                "artifact": {
                    "name": claims.stem,
                    "type": "ClaimSet",
                    "specification_version": "1.0",
                    "published_by": "@lyra",
                    "created": None,
                    "title": "The claims an evaluation is judged by",
                    "authors": ["lyra"],
                    "groundable": False,
                    "claims_csv": "claim_id,statement\nC1,FXR antagonism raises proliferation",
                },
                "objects": [],
                "relationships": [],
            }
        )
    )
    # the role's charter alone does not allow a type of a skill's own
    code, out = tool(
        suite, lyra, "publish.py", "--role", "hypothesize", "--check", claims
    )
    assert code != 0 and "may not publish a ClaimSet" in out, out
    # --allow-types adds it, for this submission
    code, out = tool(
        suite,
        lyra,
        "publish.py",
        "--role",
        "hypothesize",
        "--allow-types",
        "ClaimSet",
        "--check",
        claims,
    )
    assert code == 0 and "may not publish" not in out, out
    assert "is not defined by the specification or this profile" in out, out
    # the next submission without it is limited by the charter again
    code, out = tool(
        suite, lyra, "publish.py", "--role", "hypothesize", "--check", claims
    )
    assert code != 0 and "may not publish a ClaimSet" in out, out
    # a widening needs a role to widen
    code, out = tool(
        suite, lyra, "publish.py", "--allow-types", "ClaimSet", "--check", claims
    )
    assert code == 2 and "takes --role <role>" in out, out
