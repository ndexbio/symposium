"""A goal's versions on the data server, through the gate (reference/GOAL_GRAPH.md): a goal
revised to `_v2` keeps the work of `_v1` in its graph; work serving `_v1` after `_v2` is accepted
with no `SUPERSEDED` finding; a hand-built `_v2` that drops `skill` is rejected by the `GOAL` rule;
a withdrawn goal leaves `goals` and stays in `goals --versions`."""

import contextlib
import io
import json
import sys
from pathlib import Path

from skills.test_gate_loop import artifact, gate, replies
from skills.test_workflow import TOOLS, tool
from suite import enroll

sys.path.insert(0, str(TOOLS))
import goals  # noqa: E402
from symposium_rules.validate import validate  # noqa: E402

V1 = "lyra_principal_panel_goal_v1"
V2 = "lyra_principal_panel_goal_v2"


def goal(directory: Path, name: str, **header) -> Path:
    return artifact(
        directory,
        {
            "name": name,
            "type": "ResearchGoal",
            "groundable": False,
            "title": "The panel",
            "text": "Does the panel replicate?",
            "skill": "symposium-curate-data",
            "short_name": "panel",
            **header,
        },
    )


def work(directory: Path, name: str, serves: str) -> Path:
    return artifact(
        directory,
        {
            "name": name,
            "type": "NonGroundable",
            "groundable": False,
            "title": name,
            "authors": ["lyra"],
            "text": "Work for the panel.",
            "serves_goals": [f"@{serves}"],
        },
    )


def publish(suite, member: Path, path: Path, role: str | None = None):
    args = [path] + (["--role", role] if role else [])
    code, out = tool(suite, member, "publish.py", *args)
    assert code == 0, out


def ask(record: Path, *argv) -> dict:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        goals.main([*argv, "--record", str(record)])
    return json.loads(out.getvalue())


def synced(suite, member: Path) -> Path:
    assert tool(suite, member, "sync.py")[0] == 0
    return member / "record"


def test_a_goals_versions_through_the_gate(suite, root_dir, cli):
    lyra = enroll(cli, root_dir, "lyra")
    publish(suite, lyra, goal(lyra, V1), "principal")
    gate(suite, root_dir)
    publish(suite, lyra, work(lyra, "lyra_note_first_v1", V1))
    gate(suite, root_dir)
    publish(
        suite,
        lyra,
        goal(
            lyra,
            V2,
            title="The panel, second cohort",
            supersedes=[f"@{V1}"],
            supersedes_rationale="Names the cohort.",
        ),
        "principal",
    )
    gate(suite, root_dir)
    # work naming the first version after the second: accepted, and no SUPERSEDED for it
    later = work(lyra, "lyra_note_later_v1", V1)
    record = synced(suite, lyra)
    held = [
        json.loads(p.read_text())
        for p in record.glob("*.json")
        if p.name != "manifest.json"
    ]
    candidate = json.loads(later.read_text())
    candidate["artifact"]["created"] = "2099-01-01T00:00:00+00:00"
    assert not [
        f for f in validate(candidate, held, {"lyra"}) if f["check"] == "SUPERSEDED"
    ]
    publish(suite, lyra, later)
    gate(suite, root_dir)

    record = synced(suite, lyra)
    listed = ask(record, "goals")
    assert [g["name"] for g in listed["goals"]] == [V2]
    graph = ask(record, "graph", "--goal", V2)
    owned = {e["name"] for e in graph["artifacts"] if e["relation"] == "owned"}
    assert owned == {"lyra_note_first_v1", "lyra_note_later_v1"}
    assert ask(record, "graph", "--goal", V1)["artifacts"] == graph["artifacts"]

    # a hand-built _v3 that drops `skill` is rejected by the GOAL rule
    dropped = goal(
        lyra,
        "lyra_principal_panel_goal_v3",
        supersedes=[f"@{V2}"],
        supersedes_rationale="Drops the skill.",
    )
    doc = json.loads(dropped.read_text())
    del doc["artifact"]["skill"]
    dropped.write_text(json.dumps(doc))
    code, out = tool(suite, lyra, "publish.py", dropped, "--role", "principal")
    if code == 0:  # publish's own check passed it on: the gate decides
        gate(suite, root_dir)
        assert (
            any("GOAL" in json.dumps(r) for r in replies(cli, root_dir))
            or "GOAL" in out
        )
    else:
        assert "GOAL" in out
    assert not (synced(suite, lyra) / "lyra_principal_panel_goal_v3.json").exists()

    # a withdrawal: left out of `goals`, listed with --versions, its work still in the graph
    publish(
        suite,
        lyra,
        goal(
            lyra,
            "lyra_principal_panel_goal_v4",
            title="The panel, second cohort",
            supersedes=[f"@{V2}"],
            supersedes_rationale="Withdrawn by @lyra: answered elsewhere",
        ),
        "principal",
    )
    gate(suite, root_dir)
    record = synced(suite, lyra)
    assert ask(record, "goals")["goals"] == []
    every = ask(record, "goals", "--versions")["goals"]
    assert [g["name"] for g in every] == [V1, V2, "lyra_principal_panel_goal_v4"]
    graph = ask(record, "graph", "--goal", V1)
    assert {e["name"] for e in graph["artifacts"] if e["relation"] == "owned"} == {
        "lyra_note_first_v1",
        "lyra_note_later_v1",
    }
