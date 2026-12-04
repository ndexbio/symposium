"""`symposium-data eligible` against a real data server: the sessions a file names, read in one
call, as the goal chooser's `capture` reads each server."""

import json
from pathlib import Path

from suite import ROOT, enroll


def context(directory: Path) -> dict:
    return json.loads((directory / ".symposium" / "context.json").read_text())


def eligible(cli, directory: Path, sessions: list, *extra) -> tuple:
    held = context(directory)
    listed = directory / "sessions.json"
    listed.write_text(json.dumps(sessions))
    return cli(
        directory,
        "eligible",
        "--data-server-url",
        held["data-server-url"],
        "--server-id",
        held["server_id"],
        "--sessions",
        listed,
        "--access",
        "read",
        *extra,
    )


def second_community(cli, root_dir: Path) -> Path:
    """`other`, created by root, with its member vega."""
    cli.ok(
        root_dir,
        "communities",
        "create",
        "--name",
        "other",
        "--admin",
        "keeper",
        "--out",
        root_dir / "keeper.invite",
    )
    invite = root_dir / "vega.invite"
    cli.ok(
        root_dir,
        "invite",
        "--handle",
        "vega",
        "--access",
        "community-member:*",
        "--community",
        "other",
        "--out",
        invite,
    )
    vega = root_dir / "vega"
    vega.mkdir()
    cli.ok(vega, "context", "set", "--invite-file", invite)
    assert cli.ok(vega, "owner", "register")["registered"] is True
    return vega


def accept(cli, root_dir: Path, member: Path, header: dict):
    """A research goal into demo's record as the gate puts it there: the member submits it to
    `inbox`, root promotes it to `record`, marked a record artifact."""
    doc = root_dir / f"{header['name']}.json"
    doc.write_text(json.dumps({"artifact": {"type": "ResearchGoal", **header}}))
    put = cli.ok(
        member,
        "put",
        doc,
        "--collection",
        "inbox",
        "--name",
        doc.name,
        "--metadata",
        '{"symposium_submission": true}',
        "--content-type",
        "application/json",
    )
    cli.ok(
        root_dir,
        "promote",
        f"symposium-data:{put['file_id']}@v{put['version']}",
        "--collection",
        "record",
        "--name",
        f"ResearchGoal_{doc.name}",
        "--metadata",
        '{"symposium_record": true}',
    )


def test_two_communities_and_a_server_level_user_are_read_in_one_call(root_dir, cli):
    enroll(cli, root_dir, "lyra")
    second_community(cli, root_dir)
    sessions = [
        {"community": "demo", "handle": ROOT, "home": None},
        {"community": "demo", "handle": "lyra", "home": "demo"},
        {"community": "other", "handle": "vega", "home": "other"},
    ]
    code, out = eligible(cli, root_dir, sessions, "--depth", "community")
    assert code == 0, out
    assert out == {
        "server_id": context(root_dir)["server_id"],
        "communities": [
            {"community": "demo", "user_context": "demo/lyra"},
            {"community": "other", "user_context": "other/vega"},
        ],
    }


def test_goal_depth_answers_the_current_goals_matching_where(root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    skill = {"skill": "survey-skill"}
    for header in (
        {"name": "g_a_v1", "created": "2026-11-01T00:00:00Z", **skill},
        {
            "name": "g_a_v2",
            "created": "2026-11-02T00:00:00Z",
            "title": "Drought and soil",
            "supersedes": ["@g_a_v1"],
            "supersedes_rationale": "revised",
            **skill,
        },
        {"name": "g_b_v1", "created": "2026-11-03T00:00:00Z", **skill},
        {
            "name": "g_b_v2",
            "created": "2026-11-04T00:00:00Z",
            "supersedes": ["@g_b_v1"],
            "supersedes_rationale": "Withdrawn by @lyra: out of scope",
            **skill,
        },
        {"name": "g_c_v1", "created": "2026-11-05T00:00:00Z", "skill": "another"},
    ):
        accept(cli, root_dir, lyra, {"published_by": "@lyra", **header})
    sessions = [{"community": "demo", "handle": "lyra", "home": "demo"}]
    code, out = eligible(
        cli, root_dir, sessions, "--depth", "goal", "--where", "skill=survey-skill"
    )
    assert code == 0, out
    assert out["communities"] == [
        {
            "community": "demo",
            "user_context": "demo/lyra",
            "goals": [
                {
                    "name": "g_a_v2",
                    "title": "Drought and soil",
                    "created": "2026-11-02T00:00:00Z",
                }
            ],
        }
    ]


def test_a_community_the_server_does_not_hold_is_left_out(root_dir, cli):
    enroll(cli, root_dir, "lyra")
    sessions = [
        {"community": "gone", "handle": "lyra", "home": "demo"},
        {"community": "demo", "handle": "lyra", "home": "demo"},
    ]
    code, out = eligible(cli, root_dir, sessions, "--depth", "community")
    assert code == 0, out
    assert out["communities"] == [{"community": "demo", "user_context": "demo/lyra"}]
