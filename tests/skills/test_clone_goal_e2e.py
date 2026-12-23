"""`/symposium clone` end to end (reference/CLONE.md), with the real skill and CLI against the
data server's image. One operator machine holds the source members' sessions and each
destination session; each community's community admin runs its gate on a machine of its own.

The source, `lab`, holds a goal published by two members, lyra and vega: two Data artifacts
with a file each, consolidated by a third; an Analysis of it and its output, whose prose
holds a URL to another goal's artifact and a broken URL; and mia, a third member, credited in
`authors`, who publishes nothing. Preflight stops on each member a destination lacks before
anything is written. A destination holding every member takes the clone; after a source
supersession and a changed rewrite, a second clone supersedes exactly those copies; a third
publishes nothing. A second data server holds a `lab` of its own: the goal is cloned from one to
the other, by the same publishers, from the one operator machine."""

from __future__ import annotations

import contextlib
import json
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from harness import MAX_WAIT, TEST_ENV, Output, Server
from skills.test_clone_goal import art, data_doc, goal_doc, note_doc
from skills.test_delegation_e2e import community, gate, member, server_admin
from suite import ROOT, SKILL, Actor, place_root_key

G = "lyra_principal_panel_goal_v1"
OTHER_GOAL = "lyra_principal_other_goal_v1"
OTHER = "lyra_note_other_v1"
A = "lyra_importer_panel_data_a_v1"
B = "vega_importer_panel_data_b_v1"
AB = "lyra_importer_panel_data_ab_v1"
ANALYSIS = "lyra_analyst_panel_analysis_v1"
OUTPUT = "lyra_analyst_panel_output_v1"
OUTPUT_V2 = "lyra_analyst_panel_output_v2"


@pytest.fixture
def people(suite, server):
    """Actors on demand, each on a machine of its own in the state's folder; root on the
    suite's, where its key is."""
    return people_in(suite, suite.root / "states" / "lab")


def people_in(suite, folder: Path):
    made = {}

    def actor(handle: str) -> Actor:
        if handle not in made:
            home = suite.home if handle == ROOT else folder / handle
            made[handle] = Actor(suite, home, handle)
        return made[handle]

    return actor


@pytest.fixture
def root(people, server) -> Actor:
    root = people(ROOT)
    root.ok("admin-config", "--handle", ROOT, "--data-server-url", server.url)
    return root


def host(server) -> str:
    return server.url.partition("://")[2]


@pytest.fixture
def second(lab, root):
    """A second data server, brought up by the same root on the same machine, with ana its
    server admin too."""
    server = Server(TEST_ENV)
    try:
        server.start()
        configure = ("admin-config", "--handle", ROOT, "--data-server-url")
        config = root.ok(*configure, server.url)
        place_root_key(server, Path(config["public_key_file"]), config["fingerprint"])
        root.ok(*configure, server.url)  # where it answers since the restart
        root.ok("use", f"{host(server)}/admin/{ROOT}")
        lab[1].join(root.invite("ana", "server-admin"))
        yield server
    finally:
        server.remove()


@contextlib.contextmanager
def gate_watching(steward):
    """The community admin's gate, deciding for as long as the block runs."""
    watching = subprocess.Popen(
        [sys.executable, str(SKILL), "gate", "--watch"],
        cwd=steward.work,
        env={**steward.env, "SYMPOSIUM_POLL": "1"},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    output = Output(watching.stdout)
    try:
        yield
    finally:
        watching.send_signal(signal.SIGINT)
        watching.wait(MAX_WAIT)
        output.end()


def artifact_file(actor, doc: dict) -> Path:
    path = actor.work / f"{doc['artifact']['name']}.json"
    path.write_text(json.dumps(doc))
    return path


def published(operator, steward, doc: dict, ctx: str) -> None:
    """The operator publishes as `ctx`; the community's community admin gates it."""
    code, out = operator.report(
        "publish", artifact_file(operator, doc), f"--user-context={ctx}"
    )
    assert code == 0, out
    assert "ACCEPTED" in gate(steward), doc["artifact"]["name"]


def stored(operator, ctx: str, name: str, text: str) -> dict:
    source = operator.work / name
    source.write_text(text)
    got = operator.ok(
        "data",
        "put",
        source,
        "--collection",
        "files",
        "--name",
        name,
        f"--user-context={ctx}",
    )
    return {"citation": got["citation"], "sha256": got["sha256"]}


def clone(operator, *args) -> tuple[int, str, str]:
    result = subprocess.run(
        [sys.executable, str(SKILL), "clone", *map(str, args)],
        cwd=operator.work,
        env={**operator.env, "SYMPOSIUM_POLL": "1"},
        capture_output=True,
        text=True,
        timeout=MAX_WAIT * 10,
    )
    return result.returncode, result.stdout, result.stderr


def chosen_run(
    operator, source: str, goal: str, destination: str, hosts=(None, None)
) -> Path:
    """A run folder holding both clone call sites, captured against the server and answered
    as the dialog answers them: each response written from the item the user picks, on the
    data server `hosts` names for that side where the machine reaches two."""
    folder = operator.work / "run"
    folder.mkdir(exist_ok=True)
    picks = {
        "symposium.clone.source": (
            {
                "call_site": "symposium.clone.source",
                "purpose": "the research goal to copy",
                "goal_filter": {},
                "access": "read",
                "communities": "exactly_one",
                "new_community": False,
                "goals_per_community": "exactly_one",
                "user_provided": {},
            },
            lambda i: (
                i["community"] == source
                and i.get("goal") == goal
                and hosts[0] in (None, i["host"])
            ),
        ),
        "symposium.clone.destination": (
            {
                "call_site": "symposium.clone.destination",
                "purpose": "the community to copy the goal into",
                "access": "read",
                "communities": "exactly_one",
                "new_community": False,
                "goals_per_community": "none",
                "user_provided": {},
            },
            lambda i: i["community"] == destination and hosts[1] in (None, i["host"]),
        ),
    }
    for site, (request, wanted) in picks.items():
        (folder / f"goal_chooser.{site}.request.json").write_text(json.dumps(request))
        operator.ok(
            "goal-chooser", "capture", "--skill", "symposium", "--call-site", site,
            "--run-dir", folder,
        )  # fmt: skip
        items = json.loads((folder / f"goal_chooser.{site}.capture.json").read_text())[
            "items"
        ]
        item = next(i for i in items if wanted(i))
        community = {
            "community": item["community"],
            "new": False,
            "user_context": item["user_context"],
            "goals_scope": "chosen" if "goal" in item else "none",
            "goals": [
                {
                    "name": item["goal"],
                    "title": item["title"],
                    "created": item["created"],
                }
            ]
            if "goal" in item
            else [],
        }
        (folder / f"goal_chooser.{site}.response.json").write_text(
            json.dumps(
                {"call_site": site, "status": "captured", "communities": [community]}
            )
        )
    return folder


def names(steward, collection: str) -> list:
    items = steward.ok("data", "changes", "--collection", collection, "--all")["items"]
    return [i["name"] for i in items]


def untouched(steward) -> None:
    """Nothing submitted, accepted or stored in the destination."""
    for collection in ("inbox", "record", "files"):
        assert names(steward, collection) == [], collection


def output_doc(server, text: str, name=OUTPUT, **header) -> dict:
    return art(
        name,
        "Data",
        "lyra",
        title="The panel's scores",
        authors=["lyra", "mia", "ana"],  # ana is a server admin
        description=f"The scores the analysis produced. {text}",
        produced_by=f"@{ANALYSIS}",
        serves_goals=[f"@{G}"],
        **header,
    )


def build_lab(server, people):
    """The source, as this file's head describes it."""
    root = people(ROOT)
    root.ok("admin-config", "--handle", ROOT, "--data-server-url", server.url)
    ana = server_admin(root, people, "ana")
    steward = community(server, ana, people, "lab", "s_lab")
    operator = people("operator")
    operator.join(steward.invite("lyra", "community-member:*"))
    operator.join(steward.invite("vega", "community-member:*"))
    member(steward, people, "mia")  # credited, publishes nothing
    lyra, vega = "lab/lyra", "lab/vega"
    published(operator, steward, goal_doc(), lyra)
    published(operator, steward, goal_doc(OTHER_GOAL, short_name="other"), lyra)
    published(operator, steward, note_doc(OTHER, "lyra", serves=OTHER_GOAL), lyra)
    file_a = stored(operator, lyra, f"{A}.download.csv", "gene,score\nBST2,0.91\n")
    published(operator, steward, data_doc(A, file_a), lyra)
    file_b = stored(operator, vega, f"{B}.download.csv", "gene,score\nTRIM5,0.40\n")
    published(operator, steward, data_doc(B, file_b, publisher="vega"), vega)
    merged = data_doc(
        AB,
        None,
        description="Panels A and B, together.",
        supersedes=[f"@{A}", f"@{B}"],
        supersedes_rationale="Consolidates the two panels.",
    )
    published(operator, steward, merged, lyra)
    analysis = art(
        ANALYSIS,
        "Analysis",
        "lyra",
        title="Scoring the panel",
        authors=["lyra", "mia"],
        description="Scores the merged panel, processed in the lab.",
        procedure=f"Rank the rows of [the merged panel](@{AB}) by score.",
        inputs=[f"@{AB}"],
        serves_goals=[f"@{G}"],
    )
    published(operator, steward, analysis, lyra)
    other_url, broken = source_urls(server)
    published(
        operator,
        steward,
        output_doc(server, f"Compare {other_url}; see {broken}."),
        lyra,
    )


def source_urls(server) -> tuple[str, str]:
    """The two URLs the output's prose holds: another goal's artifact, and a broken one."""
    artifacts = f"{server.url}/v1/communities/lab/artifacts"
    return f"{artifacts}/{OTHER}", f"{artifacts}/lyra_critic_panel_output_v1"


@pytest.fixture
def lab(suite, server, people):
    """The source, a saved state (`Suite.state`), and the actors on its machines."""
    suite.state("lab", lambda at: build_lab(server, people_in(suite, at)))
    ana, operator, steward = (people(h) for h in ("ana", "operator", "s_lab"))
    return server, ana, operator, steward, *source_urls(server)


def destination(lab, people, name: str):
    """A destination community; the operator reads its roster as otto, a member there."""
    server, ana, operator = lab[:3]
    steward = community(server, ana, people, name, f"s_{name}")
    operator.join(steward.invite("otto", "community-member:*"))
    return steward


def publishers_join(steward, operator) -> None:
    operator.join(steward.invite("lyra", "community-member:*"))
    operator.join(steward.invite("vega", "community-member:*"))


CASES = {
    "no_account": (lambda s, op, people: None, "| vega |", "no account"),
    "observer": (
        lambda s, op, people: (
            op.join(s.invite("lyra", "community-member:*")),
            op.join(s.invite("vega", "community-observer:*")),
        ),
        "| vega |",
        "without publish",
    ),
    "pending": (
        lambda s, op, people: (
            op.join(s.invite("lyra", "community-member:*")),
            s.invite("vega", "community-member:*"),
        ),
        "| vega |",
        "an invite not yet set up counts as none",
    ),
    "retired": (
        lambda s, op, people: (
            publishers_join(s, op),
            s.ok("users", "remove", "--handle", "vega"),
        ),
        "| vega |",
        "retired",
    ),
    "author": (
        lambda s, op, people: publishers_join(s, op),
        "| mia | community user |",
        "an invite from the destination's community admin (`community-observer:`)",
    ),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_preflight_stops_on_a_member_the_destination_lacks(lab, people, case):
    server, operator = lab[0], lab[2]
    prepare, row, need = CASES[case]
    steward = destination(lab, people, f"d_{case}")
    prepare(steward, operator, people)
    args = [
        "--from",
        f"{server.url}:lab:{G}",
        "--destination",
        f"{server.url}:d_{case}",
    ]
    for mode in (["--check-links"], ["--plan"], []):
        code, out, err = clone(operator, *mode, *args)
        assert code == 1, out + err
        assert row in err and need in err and "nothing was written" in err, err
        assert out == "", out
    untouched(steward)


def test_an_author_removed_from_the_destination_still_resolves(lab, people):
    server, operator = lab[0], lab[2]
    steward = destination(lab, people, "d_removed")
    publishers_join(steward, operator)
    member(steward, people, "mia")
    steward.ok("users", "remove", "--handle", "mia")
    code, out, err = clone(
        operator,
        "--check-links",
        "--from",
        f"{server.url}:lab:{G}",
        "--destination",
        f"{server.url}:d_removed",
    )
    assert code == 0, err


def test_a_destination_holding_every_member_takes_the_clone_and_its_updates(
    lab, people
):
    server, ana, operator, source_steward, other_url, broken = lab
    steward = destination(lab, people, "d_match")
    publishers_join(steward, operator)
    member(steward, people, "mia")
    args = ["--from", f"{server.url}:lab:{G}", "--destination", f"{server.url}:d_match"]
    fixed = f"{server.url}/v1/communities/d_match/artifacts/{OUTPUT}"

    # 1. the members are in place; the two URLs are listed, the broken one with its correction
    code, out, err = clone(operator, "--check-links", *args)
    assert code == 0, err
    rows = dict(line.split(",", 1) for line in out.splitlines()[1:])
    assert rows == {
        other_url: f"{server.url}/v1/communities/d_match/artifacts/{OTHER}",
        broken: fixed,
    }, out
    confirmed = operator.work / "clone-links.csv"
    confirmed.write_text(
        f"original_url,proposed_url\n{other_url},{other_url}\n{broken},{fixed}\n"
    )
    code, out, err = clone(operator, "--plan", "--rewrite-url", confirmed, *args)
    assert code == 0 and "plan: 6 create, 0 supersede, 0 skip, 0 conflict" in out, (
        out + err
    )
    untouched(steward)

    with gate_watching(steward):
        # 2. the clone, from the goal chooser's choices: every copy under its source name,
        # by its source publisher
        run = chosen_run(operator, "lab", G, "d_match")
        code, out, err = clone(operator, "--rewrite-url", confirmed, "--run", run)
        assert code == 0, out + err
        assert "second plan:    all skips" in out and "files verified: 2/2" in out, out
        graph = {A, B, AB, ANALYSIS, OUTPUT, G}
        assert set(names(steward, "record")) == graph
        assert sorted(names(steward, "files")) == sorted(
            [f"{A}.download.csv", f"{B}.download.csv"]
        )
        copies = record_copy(operator, "d_match/lyra")
        for name in graph:
            source = "@vega" if name == B else "@lyra"
            assert copies[name]["artifact"]["published_by"] == source, name
        assert copies[AB]["artifact"]["supersedes"] == [f"@{A}", f"@{B}"]
        assert other_url in copies[OUTPUT]["artifact"]["description"]
        assert fixed in copies[OUTPUT]["artifact"]["description"]
        # members of both kinds went through the gate, and text naming `lab` is kept
        assert copies[OUTPUT]["artifact"]["authors"] == ["lyra", "mia", "ana"]
        assert "processed in the lab" in copies[ANALYSIS]["artifact"]["description"]

        # 3. the source supersedes its output, and the user points the other goal's URL
        # somewhere new: exactly the output's copy is superseded, once
        v2 = output_doc(
            server,
            f"Compare {other_url}; see {broken}. Revised.",
            name=OUTPUT_V2,
            supersedes=[f"@{OUTPUT}"],
            supersedes_rationale="Revises the description.",
        )
        published(operator, source_steward, v2, "lab/lyra")
        moved = "https://archive.example.org/other"
        confirmed.write_text(
            f"original_url,proposed_url\n{other_url},{moved}\n{broken},{fixed}\n"
        )
        code, out, err = clone(operator, "--rewrite-url", confirmed, *args)
        assert code == 0, out + err
        assert "published:      1 of 1" in out and "second plan:    all skips" in out, (
            out
        )
        assert set(names(steward, "record")) == graph | {OUTPUT_V2}
        head = record_copy(operator, "d_match/lyra")[OUTPUT_V2]["artifact"]
        assert head["supersedes"] == [f"@{OUTPUT}"] and moved in head["description"]

        # 4. again: nothing to publish
        code, out, err = clone(operator, "--rewrite-url", confirmed, *args)
        assert code == 0 and "published:      0 of 0" in out, out + err
        assert len(names(steward, "record")) == 7


def test_the_advice_for_an_author_is_enough(lab, people):
    """The access the stop table names for an absent author, once set up, passes preflight."""
    server, operator = lab[0], lab[2]
    steward = destination(lab, people, "d_advice")
    publishers_join(steward, operator)
    args = ["--check-links", "--from", f"{server.url}:lab:{G}"]
    args += ["--destination", f"{server.url}:d_advice"]
    code, _, err = clone(operator, *args)
    assert code == 1 and "| mia |" in err and "(`community-observer:`)" in err, err
    member(steward, people, "mia", "community-observer:")
    code, _, err = clone(operator, *args)
    assert code == 0 and "members:" not in err, err


def test_a_goal_is_cloned_to_the_same_name_on_another_server(lab, second, people):
    server, ana, operator, _, other_url, broken = lab
    steward = community(second, ana, people, "lab", "s_two")
    publishers_join(steward, operator)
    member(steward, people, "mia")
    here, there = f"{host(server)}/lab/lyra", f"{host(second)}/lab/lyra"
    held = {s["user_context"]: s for s in operator.ok("use")["sessions"]}
    assert {here, there} <= set(held) and "lab/lyra" not in held
    code, refused = operator.run("access", "--user-context", "lab/lyra")
    assert code == 1 and "holds 2 sessions for lyra in lab" in refused["error"]

    fixed = f"{second.url}/v1/communities/lab/artifacts/{OUTPUT}"
    confirmed = operator.work / "clone-links.csv"
    confirmed.write_text(
        f"original_url,proposed_url\n{other_url},{other_url}\n{broken},{fixed}\n"
    )
    run = chosen_run(operator, "lab", G, "lab", (host(server), host(second)))
    with gate_watching(steward):
        code, out, err = clone(operator, "--rewrite-url", confirmed, "--run", run)
    assert code == 0, out + err
    assert "published:      6 of 6" in out and "second plan:    all skips" in out, out
    assert "files verified: 2/2" in out, out

    # the source session is as it was: its own folder, synced from the first server
    source, copies = record_copy(operator, here), record_copy(operator, there)
    assert OTHER in source and OTHER not in copies
    assert {n for n in copies if not n.startswith(".")} == {
        A,
        B,
        AB,
        ANALYSIS,
        OUTPUT,
        G,
    }
    for name in (A, B, AB, ANALYSIS, OUTPUT, G):
        copy = copies[name]
        for key in ("type", "published_by", "authors", "title"):
            assert copy["artifact"].get(key) == source[name]["artifact"].get(key), name
    assert (
        copies[ANALYSIS]["artifact"]["description"]
        == (source[ANALYSIS]["artifact"]["description"])
    )


def test_a_publisher_who_administers_the_other_server_is_blocked(
    lab, second, root, people
):
    server, ana, operator = lab[:3]
    server_admin(root, people, "vega")
    steward = community(second, ana, people, "pub", "s_two")
    operator.join(steward.invite("lyra", "community-member:*"))
    member(steward, people, "mia")
    args = ["--from", f"{server.url}:lab:{G}", "--destination", f"{second.url}:pub"]
    for mode in (["--check-links"], ["--plan"], []):
        code, out, err = clone(operator, *mode, *args)
        assert code == 1 and out == "", out + err
        [row] = [line for line in err.splitlines() if line.startswith("| vega |")]
        assert "a server-level user there" in row and "invite" not in row, row
    untouched(steward)
    # what the row says: the server gives this handle no community account
    code, refused = steward.run(
        "invite", "--handle", "vega", "--access", "community-member:*",
        "--out", steward.work / "vega.invite",
    )  # fmt: skip
    assert code != 0 and "vega" in refused["error"], refused


def record_copy(operator, ctx: str) -> dict:
    code, out = operator.report("sync", f"--user-context={ctx}")
    assert code == 0, out
    [held] = [s for s in operator.ok("use")["sessions"] if s["user_context"] == ctx]
    return {
        p.stem: json.loads(p.read_text())
        for p in (Path(held["directory"]) / "record").glob("*.json")
        if p.stem != "manifest"
    }
