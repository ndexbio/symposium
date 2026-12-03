"""Asking the record on the data server (reference/ASK_THE_RECORD.md): two research goals opened by
two skills are published through the gate; with no record copy on the machine, `goal-chooser
capture --skill symposium` at `symposium.ask` puts both on its first page, from the data server,
the titled goal first; a response written from the chosen page item gives `graph` results for
exactly that goal's work."""

import contextlib
import io
import json
import shutil
import sys
from pathlib import Path

from skills.test_gate_loop import artifact, gate
from skills.test_workflow import TOOLS, tool
from suite import REPO, enroll

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))
import goals  # noqa: E402
from goal_chooser import REFERENCE, command, run_symposium  # noqa: E402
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
    suite, root_dir, cli, tmp_path, monkeypatch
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
    # no record copy on this machine: `capture` reads the data server alone
    shutil.rmtree(lyra / "record", ignore_errors=True)

    def symposium(argv):
        """`/symposium data …` as lyra, through the CLI against the data server; `goals --record`
        through the real `/symposium`; every other command succeeds."""
        if argv[0] == "data":
            at = argv.index("--user-context")
            return cli(lyra, *argv[1:at], *argv[at + 2 :])
        if argv[0] == "goals":
            return run_symposium(
                argv
            )  # the real `/symposium`, as the session `lab/lyra`
        return 0, {}

    sessions = sessions_in(tmp_path / "home")
    # `/symposium` finds this machine's sessions, `lab/lyra` among them, under this home
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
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
    first = captured["page"]
    assert [(i["goal"], i["title"]) for i in first["items"]] == [
        (ONE, "Bile acids"),
        (TWO, ""),
    ]
    assert first["display"] == f"- `lab` — `{ONE}`: Bile acids\n- `lab` — `{TWO}`\n"
    assert first["next"] is None and first["prev"] is None
    assert not (lyra / "record").exists()

    item = first["items"][0]  # the response is written from the chosen page item
    chosen = {
        "name": item["goal"],
        "title": item["title"],
        "created": item["created"],
        "current": item["current"],
    }
    response = {
        "call_site": "symposium.ask",
        "status": "captured",
        "communities": [
            {
                "community": "lab",
                "user_context": item["user_context"],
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
    # the skill that asks syncs the chosen community before it reads the graph
    assert tool(suite, lyra, "sync.py")[0] == 0
    record = lyra / "record"
    graph = read(record, "graph", *[a for n in names for a in ("--goal", n)])
    owned = {e["name"] for e in graph["artifacts"] if e["relation"] == "owned"}
    assert owned == {"lyra_note_bile_v1"}
