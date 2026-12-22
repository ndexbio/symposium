"""Keys through the whole skill, with the real skill and CLI against the data server's image. A
machine whose key Skill 0.4.3 encrypted, and whose keychain cancels or has lost the passphrase:
every command says which of the two it is and what to do, exits 4, and changes nothing. And a
machine set up by this skill, which never loads `keyring` or asks a keychain anything."""

from __future__ import annotations

import json
import os
import stat

import pytest
from skills.test_clone_goal import G, goal_doc
from skills.test_clone_goal_e2e import artifact_file, chosen_run, clone, names
from skills.test_delegation_e2e import community, gate, member, publish, server_admin
from skills.test_workflow import note
from suite import KEY_UNUSABLE, ROOT, Actor, Keychain, encrypt_key, key_files

REASONS = list(Keychain.REFUSALS)
PLAIN = b"-----BEGIN PRIVATE KEY-----"


@pytest.fixture
def people(suite, server, tmp_path):
    """Actors on demand, each on a machine of its own with a keychain of its own (`chain`);
    root on the suite's, where its key is."""
    made = {}

    def actor(handle: str) -> Actor:
        if handle not in made:
            home = suite.home if handle == ROOT else tmp_path / handle
            person = made[handle] = Actor(suite, home, handle)
            person.chain = Keychain(tmp_path / f"{handle}-keychain")
            person.env.update(person.chain.env)
        return made[handle]

    return actor


@pytest.fixture
def ana(people, server) -> Actor:
    """A server admin, delegated by root."""
    root = people(ROOT)
    root.ok("admin-config", "--handle", ROOT, "--data-server-url", server.url)
    return server_admin(root, people, "ana")


@pytest.fixture
def steward(server, ana, people) -> Actor:
    return community(server, ana, people)


@pytest.fixture
def lyra(steward, people) -> Actor:
    return member(steward, people, "lyra")


def shut(actor: Actor, reason: str, handle: str | None = None) -> dict:
    """Encrypt the actor's key, its keychain refusing by `reason`. -> {file: its bytes}"""
    held = {f: encrypt_key(f) for f in key_files(actor.home, handle or actor.handle)}
    assert held
    actor.chain.answer(Keychain.REFUSALS[reason])
    return held


def unchanged(held: dict) -> bool:
    return {f: f.read_bytes() for f in held} == held


def told(code: int, said: str, reason: str, handle: str, where="demo") -> None:
    """A free-text report names the key, the reason and nothing else as the cause."""
    assert code == KEY_UNUSABLE, said
    assert f"! The key for {handle} in {where} on " in said, said
    assert f"key_error: {reason}" in said
    low = said.lower()
    assert "could not reach the server" not in low and "could not be reached" not in low
    assert "Traceback" not in said


@pytest.mark.parametrize("reason", REASONS)
def test_a_command_says_why_and_works_once_the_key_opens(lyra, reason):
    held = shut(lyra, reason)
    code, out = lyra.run("access")
    assert code == KEY_UNUSABLE and out["key_error"] == reason
    assert out["session"] == "demo/lyra" and "The key for lyra in demo" in out["error"]
    assert unchanged(held)
    lyra.chain.answer(Keychain.OPENS)
    assert lyra.ok("access")["roles"]
    assert all(f.read_bytes().startswith(PLAIN) for f in held)
    lyra.ok("access")
    assert len(lyra.chain.lookups()) == 1


@pytest.mark.parametrize("reason", REASONS)
def test_the_members_commands_stop_on_the_key(lyra, steward, reason):
    publish(lyra, "kept")
    gate(steward)
    assert lyra.report("sync")[0] == 0
    record = lyra.home / ".symposium" / "member" / "demo" / "lyra" / "record"
    copy = {f.name: f.read_bytes() for f in record.iterdir() if f.is_file()}
    assert "lyra_note_kept_v1.json" in copy
    inbox = names(steward, "inbox")
    held = shut(lyra, reason)
    waiting = note(lyra.work, "lyra", "waiting")
    commands = (
        ["sync"],
        ["sync", "--messages"],
        ["sync", "--replies"],
        ["publish", waiting],
        ["validate", waiting],
    )
    for command in commands:
        told(*lyra.report(*command), reason, "lyra")
    assert len(lyra.chain.lookups()) == len(commands)  # each asked once
    assert {f.name: f.read_bytes() for f in record.iterdir() if f.is_file()} == copy
    assert names(steward, "inbox") == inbox and unchanged(held)


@pytest.mark.parametrize("reason", REASONS)
def test_the_gate_stops_on_the_key_and_keeps_its_state(lyra, steward, reason):
    publish(lyra, "decided")
    assert "ACCEPTED" in gate(steward)
    publish(lyra, "waiting")
    record = steward.home / ".symposium" / "member" / "demo" / "steward" / "record"
    state = {f: f.read_bytes() for f in record.glob(".*_state.json")}
    assert len(state) == 2
    held = shut(steward, reason)
    for flags in ([], ["--verify"], ["--rebuild"]):
        told(*steward.report("gate", *flags), reason, "steward")
    assert {f: f.read_bytes() for f in state} == state and unchanged(held)
    steward.chain.answer(Keychain.OPENS)
    said = gate(steward)
    assert "ACCEPTED" in said and "lyra_note_waiting_v1" in said


@pytest.mark.parametrize("reason", REASONS)
def test_a_missing_grant_is_not_blamed_for_the_key(lyra, reason):
    code, said = lyra.report("gate")
    assert code == 1 and "takes the `gate` grant" in said
    shut(lyra, reason)
    code, out = lyra.run("gate")  # its cached access is read again before a refusal
    assert code == KEY_UNUSABLE and out["key_error"] == reason
    assert "takes the" not in out["error"]


@pytest.fixture
def operator(server, ana, steward, people) -> Actor:
    """A machine holding lyra in demo, whose record holds a goal of lyra's, and lyra in pub."""
    operator = people("operator")
    pub = community(server, ana, people, "pub", "s_pub")
    operator.join(steward.invite("lyra", "community-member:*"))
    operator.join(pub.invite("lyra", "community-member:*"))
    code, out = operator.report(
        "publish", artifact_file(operator, goal_doc()), "--user-context=demo/lyra"
    )
    assert code == 0, out
    assert "ACCEPTED" in gate(steward)
    return operator


def shut_one(operator: Actor, scope: str, reason: str) -> dict:
    [path] = [f for f in key_files(operator.home) if f.parent.name == scope]
    held = {path: encrypt_key(path)}
    operator.chain.answer(Keychain.REFUSALS[reason])
    return held


@pytest.mark.parametrize("reason", REASONS)
def test_the_goal_chooser_stops_on_a_locked_key_and_goes_on_past_a_lost_one(
    operator, reason
):
    held = shut_one(operator, "pub", reason)
    folder = operator.work / "run"
    folder.mkdir()
    site = "symposium.clone.destination"
    request = {
        "call_site": site,
        "purpose": "the community to copy the goal into",
        "access": "read",
        "communities": "exactly_one",
        "new_community": False,
        "goals_per_community": "none",
        "user_provided": {},
    }
    (folder / f"goal_chooser.{site}.request.json").write_text(json.dumps(request))
    code, out = operator.run(
        "goal-chooser", "capture", "--skill", "symposium", "--call-site", site,
        "--run-dir", folder,
    )  # fmt: skip
    assert len(operator.chain.lookups()) == 1 and unchanged(held)
    if reason == "retry_unlock":  # the first refusal ends the capture
        assert code == KEY_UNUSABLE and out["key_error"] == reason
        assert "The key for lyra in pub on " in out["error"]
        return
    assert code == 0, out
    assert [i["community"] for i in out["page"]["items"]] == ["demo"]
    [problem] = out["problems"]
    assert "The key for lyra in pub on " in problem


@pytest.mark.parametrize("reason", REASONS)
def test_clone_names_the_destination_key(operator, server, reason):
    run = chosen_run(operator, "demo", G, "pub")
    held = shut_one(operator, "pub", reason)
    code, _, said = clone(operator, "--plan", "--run", run)
    assert code == 2 and "The key for lyra in pub on " in said, said
    assert len(operator.chain.lookups()) == 1 and unchanged(held)


@pytest.mark.parametrize("reason", REASONS)
def test_publishing_stops_at_the_key_and_submits_nothing(lyra, steward, reason):
    lyra.ok("run", "start", "--skill", "example-skill", "--short-name", "panel")
    lyra.ok(
        "publishing", "start", "--skill", "example-skill", "--community", "demo",
        "--goal-name-property", "short_name", "--goal-short-name", "panel", "--no-gate",
    )  # fmt: skip
    held = shut(lyra, reason)
    code, out = lyra.run(
        "publishing", "publish", "--skill", "example-skill", "--publisher-handle",
        "lyra", artifact_file(lyra, goal_doc()),
    )  # fmt: skip
    assert code == KEY_UNUSABLE and out["key_error"] == reason, out
    assert "The key for lyra in demo" in out["error"]
    assert len(lyra.chain.lookups()) == 1 and unchanged(held)
    assert names(steward, "inbox") == []


def test_a_first_time_user_never_touches_the_keychain(lyra, steward, ana, people):
    lyra.ok("access")
    publish(lyra, "first")
    assert "ACCEPTED" in gate(steward)
    assert lyra.report("sync")[0] == 0
    chosen = lyra.work / "run"
    chosen.mkdir()
    site = "symposium.clone.destination"
    (chosen / f"goal_chooser.{site}.request.json").write_text(
        json.dumps(
            {
                "call_site": site,
                "purpose": "a community",
                "access": "read",
                "communities": "exactly_one",
                "new_community": False,
                "goals_per_community": "none",
                "user_provided": {},
            }
        )
    )
    captured = lyra.ok(
        "goal-chooser", "capture", "--skill", "symposium", "--call-site", site,
        "--run-dir", chosen,
    )  # fmt: skip
    assert captured["problems"] == [] and len(captured["page"]["items"]) == 1
    lyra.ok("data", "owner", "rotate")
    fresh = steward.work / "fresh.invite"
    steward.ok("rebind-key", "--handle", "lyra", "--out", fresh)
    assert lyra.join(fresh)["registered"] is True
    lyra.ok("access")
    for actor in (lyra, steward, ana, people(ROOT)):
        files = key_files(actor.home)
        assert files
        for path in files:
            assert path.read_bytes().startswith(PLAIN), path
            assert os.name == "nt" or stat.S_IMODE(path.stat().st_mode) == 0o600
        assert actor.chain.log() == []  # neither imported nor asked
