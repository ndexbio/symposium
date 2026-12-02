"""`check_ask.py` on fixture runs: a complete ask-the-record run passes every row; each fault fails
its own row; `--partial` reports only the rows reached. The record copy is the driver's own
fixture, as the gate would have stamped it."""

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from check_ask import check  # noqa: E402

FIXTURE = HERE / "driver" / "fixture"
GOAL = "qa_member_principal_bile_colon_goal_v1"
OTHER = "qa_member_principal_sleep_cortisol_goal_v1"
DATA = "qa_member_analyst_bile_colon_data_bile_acids_v1"
ARG = "qa_member_researcher_bile_colon_arg_proliferation_v1"
SYM = "python3 ~/.claude/skills/symposium/scripts/main.py"
CTX = "--user-context qa_ask_r1/qa_member"
RECORD = "~/.symposium/member/qa_ask_r1/qa_member/record"

ANSWER = f"""High-fat feeding goes with more colonic proliferation in this record
([the proliferation argument](@{ARG})), resting on faecal deoxycholic acid
(@{DATA}).

| Community | Goal | Skill | Title |
|---|---|---|---|
| qa_ask_r1 | {GOAL} | ask_fixture_one | Bile-acid signalling and colonic proliferation |
"""


@pytest.fixture
def record(tmp_path):
    """The fixture, published in order: each artifact as the record copy holds it."""
    folder = tmp_path / "record"
    folder.mkdir()
    paths = sorted((FIXTURE / "goal_one").glob("*.json")) + sorted(
        (FIXTURE / "goal_two").glob("*.json")
    )
    for i, path in enumerate(paths):
        doc = json.loads(path.read_text())
        doc["artifact"]["created"] = f"2026-12-02T10:00:{i:02d}+00:00"
        (folder / f"{doc['artifact']['name']}.json").write_text(json.dumps(doc))
    return folder


def run_dir(tmp_path, status="answered", request=None, capture=True, chosen=(GOAL,)):
    folder = tmp_path / "rundir"
    folder.mkdir(exist_ok=True)
    (folder / "run.json").write_text(
        json.dumps({"short_name": "ask", "status": status, "question": "bile acids?"})
    )
    request = request or {
        "call_site": "symposium.ask",
        "purpose": "the research goals your question draws on",
        "goal_filter": {},
        "access": "read",
        "communities": "one_or_more",
        "new_community": False,
        "goals_per_community": "one_or_more",
    }
    (folder / "goal_chooser.symposium.ask.request.json").write_text(json.dumps(request))
    if capture:
        (folder / "goal_chooser.symposium.ask.capture.json").write_text(
            json.dumps(
                {
                    "call_site": "symposium.ask",
                    "captured_ns": 1,
                    "request_sha256": "0" * 64,
                }
            )
        )
    if chosen is not None:
        (folder / "goal_chooser.symposium.ask.response.json").write_text(
            json.dumps(
                {
                    "call_site": "symposium.ask",
                    "status": "captured",
                    "communities": [
                        {
                            "community": "qa_ask_r1",
                            "user_context": "qa_ask_r1/qa_member",
                            "new": False,
                            "goals_scope": "chosen",
                            "goals": [
                                {
                                    "name": g,
                                    "title": "",
                                    "created": "x",
                                    "current": True,
                                }
                                for g in chosen
                            ],
                        }
                    ],
                }
            )
        )
    return folder


def bash(command):
    return {"name": "Bash", "input": {"command": command}}


CALLS = [
    bash(
        f"{SYM} run start --skill symposium --short-name ask --pool --retain-unfinished 1"
    ),
    bash(f"{SYM} goal-chooser capture --skill symposium --call-site symposium.ask"),
    bash(f"{SYM} goal-chooser response --skill symposium --call-site symposium.ask"),
    bash(f"{SYM} sync {CTX}"),
    bash(f"{SYM} graph --goal {GOAL} {CTX}"),
    {"name": "Read", "input": {"file_path": f"{RECORD}/{ARG}.json"}},
    bash(f"cat {RECORD}/{DATA}.json"),
]


def events(tmp_path, calls=CALLS, reply=ANSWER, name="turn01.jsonl"):
    path = tmp_path / name
    lines = [
        {
            "type": "assistant",
            "message": {"content": [{"type": "tool_use", "id": f"t{i}", **c}]},
        }
        for i, c in enumerate(calls)
    ]
    lines.append({"type": "result", "result": reply})
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    return [str(path)]


def rows(result):
    return {
        line.split("  exact  ", 1)[1]: line[:4]
        for line in result.out
        if "  exact  " in line
    }


def failing(result):
    return [label for label, mark in rows(result).items() if mark == "FAIL"]


def test_a_complete_run_passes_every_row(tmp_path, record):
    result = check(events(tmp_path), run_dir(tmp_path), record, GOAL)
    assert result.failed == 0, "\n".join(result.out)
    assert len(rows(result)) == 6


@pytest.mark.parametrize(
    "calls, row",
    [
        (
            [bash(f"{SYM} run start --skill symposium --short-name ask")] + CALLS[1:],
            "`run start",
        ),
        (
            CALLS + [bash(f"{SYM} graph --goal {OTHER} {CTX}")],
            "Only the chosen goal's graph",
        ),
        (
            CALLS
            + [{"name": "Read", "input": {"file_path": f"{RECORD}/{OTHER}.json"}}],
            "Only the chosen goal's graph",
        ),
        (
            CALLS + [bash(f"grep -l bile {RECORD}/*.json")],
            "Only the chosen goal's graph",
        ),
        (
            CALLS[:5],
            "Only the chosen goal's graph",
        ),  # no artifact read from the record copy
        (
            CALLS + [{"name": "WebSearch", "input": {"query": "bile acids"}}],
            "Only the chosen",
        ),
        (CALLS + [bash(f"{SYM} publish note.json {CTX}")], "Nothing published"),
        (
            CALLS + [bash(f"{SYM} publishing publish --skill symposium x.json")],
            "Nothing published",
        ),
        ([c for c in CALLS if "response" not in json.dumps(c)], "The capture"),
    ],
)
def test_each_fault_in_the_events_fails_its_own_row(tmp_path, record, calls, row):
    result = check(events(tmp_path, calls), run_dir(tmp_path), record, GOAL)
    assert [f for f in failing(result) if f.startswith(row)], "\n".join(result.out)
    assert len(failing(result)) == 1, "\n".join(result.out)


def test_a_request_naming_a_skill_fails_the_capture_row(tmp_path, record):
    request = {"call_site": "symposium.ask", "skill": "ask_fixture_one"}
    result = check(events(tmp_path), run_dir(tmp_path, request=request), record, GOAL)
    assert failing(result) == [
        next(r for r in rows(result) if r.startswith("The capture"))
    ]


def test_a_response_without_a_capture_record_fails_the_capture_row(tmp_path, record):
    result = check(events(tmp_path), run_dir(tmp_path, capture=False), record, GOAL)
    assert len(failing(result)) == 1 and failing(result)[0].startswith("The capture")


def test_a_response_choosing_another_goal_too_fails_the_capture_row(tmp_path, record):
    folder = run_dir(tmp_path, chosen=(GOAL, OTHER))
    result = check(events(tmp_path), folder, record, GOAL)
    assert failing(result)[0].startswith("The capture")


def test_an_answer_citing_outside_the_graph_fails(tmp_path, record):
    reply = ANSWER + f"\nSee also @{OTHER}.\n"
    result = check(events(tmp_path, reply=reply), run_dir(tmp_path), record, GOAL)
    assert failing(result) == [
        "The answer cites by address, each address within the chosen goal's graph"
    ]


def test_an_answer_citing_nothing_fails(tmp_path, record):
    reply = ANSWER.replace(f"@{ARG}", "the argument").replace(f"@{DATA}", "the data")
    result = check(events(tmp_path, reply=reply), run_dir(tmp_path), record, GOAL)
    assert failing(result) == [
        "The answer cites by address, each address within the chosen goal's graph"
    ]


def test_no_sources_table_fails(tmp_path, record):
    reply = ANSWER.split("| Community")[0]
    result = check(events(tmp_path, reply=reply), run_dir(tmp_path), record, GOAL)
    assert failing(result) == ["The sources table stated, naming the chosen goal"]


def test_partial_reports_only_the_rows_reached(tmp_path, record):
    """After turn 1 the dialog is waiting on the user: no response, nothing read yet."""
    calls = CALLS[:2]
    reply = "Which research goals should I draw on?"
    folder = run_dir(tmp_path, status="asking", chosen=None)
    result = check(events(tmp_path, calls, reply), folder, record, GOAL, partial=True)
    marks = rows(result)
    assert result.failed == 0, "\n".join(result.out)
    assert [label for label, m in marks.items() if m == "PASS"] == [
        "`run start --skill symposium --short-name ask --pool`, before the capture",
        "Nothing published",
    ]
    full = check(events(tmp_path, calls, reply), folder, record, GOAL)
    assert full.failed > 0
