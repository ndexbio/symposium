"""`symposium-data eligible` against a real data server: the sessions a file names, read in one
call, as the goal chooser's `capture` reads each server."""

import json
from pathlib import Path

from suite import KEY_UNUSABLE, ROOT, Cli, Keychain, encrypt_key, enroll, key_files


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


def own_home(cli, home: Path, chain: Keychain) -> Cli:
    """The CLI on a machine of its own: the suite's keystore holds no encrypted key."""
    home.mkdir()
    return Cli(cli.program, {**cli.env, **chain.env, "HOME": str(home)})


def join(cli, inviter, root_dir: Path, community: str, handle: str) -> dict:
    """`handle` joins `community` on the machine `cli` runs on. -> its session."""
    invite = root_dir / f"{community}-{handle}.invite"
    inviter.ok(
        root_dir, "invite", "--handle", handle, "--access", "community-member:*",
        "--community", community, "--out", invite,
    )  # fmt: skip
    directory = root_dir / f"{community}-{handle}"
    directory.mkdir()
    cli.ok(directory, "context", "set", "--invite-file", invite)
    assert cli.ok(directory, "owner", "register")["registered"] is True
    return {"community": community, "handle": handle, "home": community}


def test_a_key_with_no_passphrase_is_listed_and_the_others_are_answered(
    root_dir, cli, tmp_path
):
    second_community(cli, root_dir)
    chain = Keychain(tmp_path / "keychain")
    mine = own_home(cli, tmp_path / "home", chain)
    lyra = join(mine, cli, root_dir, "demo", "lyra")
    nova = join(mine, cli, root_dir, "other", "nova")
    [path] = key_files(tmp_path / "home", "lyra")
    before = encrypt_key(path)
    chain.answer(Keychain.MISSING)
    ghost = {"community": "demo", "handle": "ghost", "home": "demo"}
    code, out = eligible(mine, root_dir, [lyra, nova, ghost], "--depth", "community")
    assert code == 0, out
    assert out["communities"] == [{"community": "other", "user_context": "other/nova"}]
    [unusable] = out["unusable_keys"]
    assert (unusable["handle"], unusable["key_error"]) == (
        "lyra",
        "no_valid_passphrase",
    )
    assert path.read_bytes() == before


def test_one_cancel_is_enough_for_hundreds_of_keys(root_dir, cli, tmp_path):
    second_community(cli, root_dir)
    chain = Keychain(tmp_path / "keychain")
    mine = own_home(cli, tmp_path / "home", chain)
    lyra = join(mine, cli, root_dir, "demo", "lyra")
    mia = join(mine, cli, root_dir, "demo", "mia")
    nova = join(mine, cli, root_dir, "other", "nova")
    assert chain.log() == []  # joining made plain keys
    home = tmp_path / "home"
    [lyra_file], [mia_file] = key_files(home, "lyra"), key_files(home, "mia")
    before = {f: encrypt_key(f) for f in (lyra_file, mia_file)}
    others = []
    for n in range(298):
        path = lyra_file.with_name(f"m{n}.ed25519.pem")
        path.write_bytes(before[lyra_file])
        before[path] = before[lyra_file]
        others.append({"community": "demo", "handle": f"m{n}", "home": "demo"})

    chain.answer(Keychain.CANCELLED)
    encrypted = [lyra, mia, *others]
    code, out = eligible(mine, root_dir, [*encrypted, nova], "--depth", "community")
    assert code == KEY_UNUSABLE and len(encrypted) == 300
    assert len(chain.lookups()) == 1 and chain.lookups()[0].endswith("/demo/lyra")
    assert set(out) == {"error", "key_error"} and out["key_error"] == "retry_unlock"
    assert "The key for lyra in demo" in out["error"]
    assert {f: f.read_bytes() for f in before} == before
    # a plain key keeps working
    code, out = eligible(mine, root_dir, [nova], "--depth", "community")
    assert code == 0 and len(chain.lookups()) == 1
    assert out["communities"] == [{"community": "other", "user_context": "other/nova"}]

    chain.answer(Keychain.OPENS)
    code, out = eligible(mine, root_dir, [lyra, mia, nova], "--depth", "community")
    assert code == 0 and "unusable_keys" not in out
    assert [c["community"] for c in out["communities"]] == ["demo", "other"]
    assert len(chain.lookups()) == 2
    for path in (lyra_file, mia_file):
        assert path.read_bytes().startswith(b"-----BEGIN PRIVATE KEY-----")
