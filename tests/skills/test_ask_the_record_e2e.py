"""Asking the record on the data server (reference/ASK_THE_RECORD.md): two research goals opened by
two skills are published through the gate; `goal-chooser capture --skill symposium` at
`symposium.ask` lists both; a saved response choosing one gives `graph` results for exactly that
goal's work."""

import contextlib
import io
import json
import sys
from pathlib import Path

from skills.test_gate_loop import artifact, gate
from skills.test_workflow import TOOLS, tool
from suite import REPO, enroll

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))
import goals  # noqa: E402
from goal_chooser import REFERENCE, command  # noqa: E402
from sessions import Sessions  # noqa: E402

ONE = "lyra_principal_bile_goal_v1"
TWO = "lyra_principal_panel_goal_v1"


def goal(directory: Path, name: str, skill: str, **header) -> Path:
    return artifact(
        directory,
        {
            "name": name,
            "type": "ResearchGoal",
            "groundable": False,
            "text": f"What does {name} find?",
            "skill": skill,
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
            "text": "Work for the goal.",
            "serves_goals": [f"@{serves}"],
        },
    )


def publish(suite, member: Path, path: Path, role: str | None = None):
    args = [path] + (["--role", role] if role else [])
    code, out = tool(suite, member, "publish.py", *args)
    assert code == 0, out


def read(record: Path, *argv) -> dict:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        goals.main([*argv, "--record", str(record)])
    return json.loads(out.getvalue())


def sessions_in(home: Path):
    """This machine's sessions, as Symposium lists them: one, `lab/lyra`, in the community the
    goals were published to."""
    folder = home / ".symposium" / "member" / "lab" / "lyra" / ".symposium"
    folder.mkdir(parents=True)
    (folder / "context.json").write_text(
        json.dumps(
            {
                "community": "lab",
                "handle": "lyra",
                "home": "lab",
                "access": {"roles": [], "context": {"grants": {"read": ["*"]}}},
            }
        )
    )
    return Sessions(home / ".symposium", home)


def test_asking_the_record_lists_every_skills_goals_and_reads_the_chosen_graph(
    suite, root_dir, cli, tmp_path
):
    lyra = enroll(cli, root_dir, "lyra")
    publish(
        suite, lyra, goal(lyra, ONE, "ask_fixture_one", title="Bile acids"), "principal"
    )
    publish(suite, lyra, goal(lyra, TWO, "ask_fixture_two"), "principal")
    gate(suite, root_dir)
    publish(suite, lyra, work(lyra, "lyra_note_bile_v1", ONE))
    publish(suite, lyra, work(lyra, "lyra_note_panel_v1", TWO))
    gate(suite, root_dir)
    assert tool(suite, lyra, "sync.py")[0] == 0
    record = lyra / "record"

    def symposium(argv):
        if argv[0] != "goals":
            return 0, {}
        at = argv.index("--user-context")
        return 0, read(record, *argv[:at], *argv[at + 2 :])

    sessions = sessions_in(tmp_path / "home")
    run = tmp_path / "ask_run"
    run.mkdir()
    doc = (REFERENCE / "ASK_THE_RECORD.md").read_text()
    request = json.loads(doc.split("```json\n", 1)[1].split("```", 1)[0])
    request["user_provided"] = {"communities": ["lab"]}
    (run / "goal_chooser.symposium.ask.request.json").write_text(json.dumps(request))
    argv = [
        "--skill",
        "symposium",
        "--call-site",
        "symposium.ask",
        "--run-dir",
        str(run),
    ]
    code, captured = command(["capture", *argv], sessions=sessions, symposium=symposium)
    assert code == 0, captured
    listed = captured["user_provided"]["communities"][0]["goals"]
    assert {g["name"]: g["title"] for g in listed} == {ONE: "Bile acids", TWO: ""}

    chosen = next(g for g in listed if g["name"] == ONE)
    response = {
        "call_site": "symposium.ask",
        "status": "captured",
        "communities": [
            {
                "community": "lab",
                "user_context": "lab/lyra",
                "new": False,
                "goals_scope": "chosen",
                "goals": [chosen],
            }
        ],
    }
    (run / "goal_chooser.symposium.ask.response.json").write_text(json.dumps(response))
    code, saved = command(["response", *argv], sessions=sessions, symposium=symposium)
    assert code == 0, saved
    names = [g["name"] for c in saved["communities"] for g in c["goals"]]
    graph = read(record, "graph", *[a for n in names for a in ("--goal", n)])
    owned = {e["name"] for e in graph["artifacts"] if e["relation"] == "owned"}
    assert owned == {"lyra_note_bile_v1"}
