"""The goal chooser's commands (`/symposium goal-chooser …`, reference/GOAL_CHOOSER.md): the two
schemas and the worked pairs; `capture` checks the saved request, lists the eligible sessions
and checks what the user's prompt named; `response` validates the saved response. On a temporary
home and `~/.symposium/`, an injected process table, and a stand-in for the /symposium commands
`capture` runs (access, sync, goals)."""

import contextlib
import io
import json
import os
import re
import shutil
import sys

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))

from agent_process import AgentProcess, Process  # noqa: E402
from goal_chooser import (  # noqa: E402
    REFERENCE,
    GoalChooser,
    command,
    faults,
    load_schema,
    page,
    run_symposium,
)
from runs import Runs  # noqa: E402
from sessions import Sessions  # noqa: E402

SKILL = "example-skill"
REQUEST = load_schema(REFERENCE, "goal_chooser_request_schema.json")
RESPONSE = load_schema(REFERENCE, "goal_chooser_response_schema.json")
DOC = (REFERENCE / "GOAL_CHOOSER.md").read_text()
EXAMPLES = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", DOC, re.S)]


class Table:
    def __init__(self):
        self.rows = {
            1: Process(1, 0, "boot", "init"),
            200: Process(200, 1, "a1", "agent"),
            300: Process(300, 200, "s1", "zsh"),
        }

    def get(self, pid):
        return self.rows.get(pid)


@pytest.fixture
def table():
    return Table()


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


@pytest.fixture
def sessions(home, table):
    root = home / ".symposium"
    for community, handle, grants in (
        ("field_lab", "qa_member", {"publish": None, "read": ["*"]}),
        ("other_lab", "reader", {"read": ["*"]}),
    ):
        directory = root / "member" / community / handle
        (directory / ".symposium").mkdir(parents=True)
        (directory / ".symposium" / "context.json").write_text(
            json.dumps(
                {
                    "community": community,
                    "handle": handle,
                    "home": community,
                    "access": {"roles": [], "context": {"grants": grants}},
                }
            )
        )
    return Sessions(root, home, AgentProcess(table, windows=False, start=300))


def goal_doc(name, created, **header):
    """A `ResearchGoal` as the data server holds it."""
    return {
        "artifact": {
            "name": name,
            "type": "ResearchGoal",
            "created": created,
            "published_by": "@qa_member",
            **header,
        },
        "objects": [],
        "relationships": [],
    }


def run_goals(argv):
    """Symposium's own `goals`, on the arguments `capture` gives it, `--user-context` taken by
    `/symposium` as it routes the command."""
    sys.path.insert(0, str(REPO / "tools"))
    import goals

    if "--user-context" in argv:
        at = argv.index("--user-context")
        argv = argv[:at] + argv[at + 2 :]

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = goals.main(argv)
    return code, json.loads(out.getvalue())


class Symposium:
    """Stands in for the /symposium commands `capture` runs, recording each call: `access`; the
    data server's `data artifacts` and `data artifact`, answered from `served`, the goals each user
    context reads (`DOCS` for every one by default), refused for a context in `unreadable`; and
    `goals --record`, answered by Symposium's own `goals`."""

    DOCS = [
        goal_doc(
            "qa_member_principal_soil_drought_survey_goal_v1",
            "2026-11-21T00:04:10+00:00",
            title="How drought shapes soil microbial communities",
            skill=SKILL,
            mode="survey",
        ),
        goal_doc(
            "qa_member_principal_soil_drought_samples_goal_v1",
            "2026-11-29T19:52:04+00:00",
            title="Soil samples from the drought plots",
            skill="another-skill",
            mode="collect",
        ),
    ]

    def __init__(self, served=None, unreadable=()):
        self.calls = []
        self.served = served
        self.unreadable = set(unreadable)

    def docs(self, context):
        return self.DOCS if self.served is None else self.served.get(context, [])

    def __call__(self, argv):
        self.calls.append(argv)
        at = argv.index("--user-context") + 1 if "--user-context" in argv else None
        context = argv[at] if at else None
        if argv[:2] == ["data", "artifacts"]:
            if context in self.unreadable:
                return 1, {"error": "the data server does not answer"}
            items = [{"name": d["artifact"]["name"]} for d in self.docs(context)]
            return 0, {"items": items, "next": None}
        if argv[:2] == ["data", "artifact"]:
            return 0, next(
                d for d in self.docs(context) if d["artifact"]["name"] == argv[2]
            )
        if argv[0] == "goals":
            return run_goals(argv)
        return 0, {}


NAMES = [d["artifact"]["name"] for d in Symposium.DOCS]


@pytest.fixture
def run_dir(home, table):
    runs = Runs(SKILL, home, AgentProcess(table, windows=False, start=300))
    return (
        home / ".symposium-example-skill" / "runs" / runs.start("soil_drought")["run"]
    )


def chooser(argv, home, table, sessions, symposium=None):
    return command(
        argv,
        home,
        AgentProcess(table, windows=False, start=300),
        sessions,
        symposium or Symposium(),
    )


def save(run_dir, call_site, kind, data):
    (run_dir / f"goal_chooser.{call_site}.{kind}.json").write_text(json.dumps(data))


SOURCES = {
    "call_site": "review.sources",
    "purpose": "the surveys to review",
    "skill": SKILL,
    "goal_filter": {"mode": "survey"},
    "access": "read",
    "communities": "one_or_more",
    "new_community": False,
    "goals_per_community": "one_or_more",
}


# ── the schemas and the worked pairs ─────────────────────────────────────────────────────
def test_the_worked_pairs_in_goal_chooser_md_satisfy_the_schemas():
    requests = [e for e in EXAMPLES if "purpose" in e]
    responses = [e for e in EXAMPLES if "status" in e]
    assert len(requests) == 3 and len(responses) == 3
    for r in requests:
        assert faults(r, REQUEST) == []
    for r in responses:
        assert faults(r, RESPONSE) == []


@pytest.mark.parametrize(
    "change, fault",
    [
        ({"goal_filter": None}, "missing 'goal_filter'"),
        ({"extra": 1}, "unknown field 'extra'"),
        ({"access": "admin"}, "should be one of"),
        ({"communities": "two"}, "should be one of"),
        ({"new_community": "yes"}, "should be boolean"),
    ],
)
def test_invalid_requests_are_refused(change, fault):
    request = {**SOURCES, **change}
    request = {k: v for k, v in request.items() if v is not None}
    assert any(fault in f for f in faults(request, REQUEST))


def test_a_request_without_skill_is_valid():
    request = {k: v for k, v in SOURCES.items() if k != "skill"}
    assert faults({**request, "goal_filter": {}}, REQUEST) == []


def test_a_community_only_request_needs_no_goal_filter():
    request = {k: v for k, v in SOURCES.items() if k != "goal_filter"}
    assert faults({**request, "goals_per_community": "none"}, REQUEST) == []


@pytest.mark.parametrize(
    "response, fault",
    [
        ({"call_site": "a", "status": "captured"}, "missing 'communities'"),
        (
            {"call_site": "a", "status": "cancelled", "communities": []},
            "is not allowed here",
        ),
        (
            {
                "call_site": "a",
                "status": "captured",
                "communities": [
                    {"community": "c", "new": False, "goals_scope": "none", "goals": []}
                ],
            },
            "missing 'user_context'",
        ),
        (
            {
                "call_site": "a",
                "status": "captured",
                "communities": [
                    {
                        "community": "c",
                        "new": False,
                        "user_context": "c/h",
                        "goals_scope": "every",
                        "goals": [
                            {"name": "g", "title": "", "created": "", "current": True}
                        ],
                    }
                ],
            },
            "at most 0 items",
        ),
        (
            {
                "call_site": "a",
                "status": "captured",
                "communities": [
                    {
                        "community": "c",
                        "new": True,
                        "goals_scope": "chosen",
                        "goals": [],
                    }
                ],
            },
            "should be 'none'",
        ),
    ],
)
def test_invalid_responses_are_refused(response, fault):
    assert any(fault in f for f in faults(response, RESPONSE))


# ── capture ──────────────────────────────────────────────────────────────────────────────
def test_capture_needs_a_current_run(home, table, sessions):
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )
    assert code == 1 and "holds no run" in answer["error"]


def test_capture_needs_a_saved_request(home, table, sessions, run_dir):
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )
    assert code == 1 and answer["expected"].endswith(
        "goal_chooser.review.sources.request.json"
    )


def test_capture_refuses_an_invalid_request(home, table, sessions, run_dir):
    save(run_dir, "review.sources", "request", {**SOURCES, "access": "admin"})
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )
    assert code == 1 and answer["faults"]


def test_capture_lists_sessions_by_access_and_checks_what_the_prompt_named(
    home, table, sessions, run_dir
):
    request = {
        **SOURCES,
        "access": "publish",
        "user_provided": {
            "communities": ["field_lab", "nowhere"],
            "goals": [
                {
                    "community": "field_lab",
                    "goal": "qa_member_principal_soil_drought_survey_goal_v1",
                },
                {"community": "field_lab", "goal": "missing_goal_v1"},
            ],
        },
    }
    save(run_dir, "review.sources", "request", request)
    symposium = Symposium()
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
        symposium,
    )
    assert code == 0
    assert answer["run_dir"] == str(run_dir)
    # publish access: only the member session, not the reader
    assert [s["user_context"] for s in answer["eligible_sessions"]] == [
        "field_lab/qa_member"
    ]
    named = {c["community"]: c for c in answer["user_provided"]["communities"]}
    assert named["field_lab"]["eligible"] and named["field_lab"]["goals"]
    assert named["nowhere"]["eligible"] is False
    found = {g["goal"]: g["found"] for g in answer["user_provided"]["goals"]}
    assert found == {
        "qa_member_principal_soil_drought_survey_goal_v1": True,
        "missing_goal_v1": False,
    }
    assert any("nowhere" in p for p in answer["problems"])
    assert answer["response_path"].endswith("goal_chooser.review.sources.response.json")
    # roles refreshed per session; goals from the data server, then Symposium's own `goals`
    assert ["access", "--user-context", "field_lab/qa_member"] in symposium.calls
    listing = ["data", "artifacts", "--type", "ResearchGoal", "--all"]
    assert [*listing, "--user-context", "field_lab/qa_member"] in symposium.calls
    goals = next(c for c in symposium.calls if c[0] == "goals")
    assert goals[:6] == [
        "goals",
        "--where",
        f"skill={SKILL}",
        "--where",
        "mode=survey",
        "--record",
    ]
    assert [c for c in symposium.calls if c[0] == "sync"] == []


def test_capture_reports_more_communities_than_allowed(home, table, sessions, run_dir):
    request = {
        **SOURCES,
        "communities": "exactly_one",
        "goals_per_community": "none",
        "user_provided": {"communities": ["field_lab", "other_lab"]},
    }
    del request["goal_filter"]
    save(run_dir, "survey.output", "request", {**request, "call_site": "survey.output"})
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "survey.output"],
        home,
        table,
        sessions,
    )
    assert code == 0 and any("ask the user which" in p for p in answer["problems"])


# ── response ─────────────────────────────────────────────────────────────────────────────
def test_response_is_absent_until_saved(home, table, sessions, run_dir):
    code, answer = chooser(
        ["response", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )
    assert code == 0 and answer == {
        "call_site": "review.sources",
        "status": "absent",
    }


def captured(run_dir, home, table, sessions):
    """The `review.sources` request saved and captured, as the dialog starts."""
    save(run_dir, "review.sources", "request", SOURCES)
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )
    assert code == 0, answer


def respond(home, table, sessions):
    return chooser(
        ["response", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )


SAVED = next(
    e for e in EXAMPLES if e.get("call_site") == "review.sources" and "status" in e
)


def test_response_prints_a_valid_saved_response(home, table, sessions, run_dir):
    saved = SAVED
    captured(run_dir, home, table, sessions)
    save(run_dir, "review.sources", "response", saved)
    code, answer = chooser(
        ["response", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )
    assert code == 0 and answer == saved


def test_response_reports_each_fault_in_an_invalid_one(home, table, sessions, run_dir):
    captured(run_dir, home, table, sessions)
    save(
        run_dir,
        "review.sources",
        "response",
        {"call_site": "other", "status": "done"},
    )
    code, answer = chooser(
        ["response", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )
    assert code == 1
    assert any("status" in f for f in answer["faults"])
    assert any("call_site" in f for f in answer["faults"])


def test_run_dir_names_a_run_folder_for_tools(home, table, sessions, tmp_path):
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    code, answer = chooser(
        ["response", "--skill", SKILL, "--call-site", "x.y", "--run-dir", str(folder)],
        home,
        table,
        sessions,
    )
    assert code == 0 and answer["status"] == "absent"


def capture_goals(request, home, table, sessions, run_dir):
    """Capture with the prompt naming field_lab -> (the names of the goals listed there, the
    `goals` call made)."""
    request = {**request, "user_provided": {"communities": ["field_lab"]}}
    save(run_dir, "review.goals", "request", request)
    symposium = Symposium()
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.goals"],
        home,
        table,
        sessions,
        symposium,
    )
    assert code == 0, answer
    listed = [g["goal"] for g in answer["user_provided"]["communities"][0]["goals"]]
    return listed, next(c for c in symposium.calls if c[0] == "goals")


def test_capture_without_skill_lists_goals_of_every_skill(
    home, table, sessions, run_dir
):
    request = {
        k: v
        for k, v in {
            **SOURCES,
            "call_site": "review.goals",
            "goal_filter": {},
        }.items()
        if k != "skill"
    }
    listed, call = capture_goals(request, home, table, sessions, run_dir)
    assert sorted(listed) == sorted(NAMES)
    assert "--where" not in call


def test_capture_with_skill_lists_only_that_skills_goals(
    home, table, sessions, run_dir
):
    request = {**SOURCES, "call_site": "review.goals", "goal_filter": {}}
    listed, call = capture_goals(request, home, table, sessions, run_dir)
    assert listed == ["qa_member_principal_soil_drought_survey_goal_v1"]
    assert call[1:3] == ["--where", f"skill={SKILL}"]


def test_goals_are_offered_by_latest_version_and_a_withdrawn_goal_is_not(
    home, table, sessions, run_dir
):
    """A revised goal is offered once, by its latest version; a withdrawn goal is not offered."""

    def goal(name, created, **h):
        return goal_doc(name, created, skill=SKILL, mode="survey", title=name, **h)

    served = [
        goal("qa_member_principal_alpha_goal_v1", "2026-01-01T00:00:01+00:00"),
        goal(
            "qa_member_principal_alpha_goal_v2",
            "2026-01-01T00:00:02+00:00",
            supersedes=["@qa_member_principal_alpha_goal_v1"],
            supersedes_rationale="Clearer.",
        ),
        goal("qa_member_principal_beta_goal_v1", "2026-01-01T00:00:03+00:00"),
        goal(
            "qa_member_principal_beta_goal_v2",
            "2026-01-01T00:00:04+00:00",
            supersedes=["@qa_member_principal_beta_goal_v1"],
            supersedes_rationale="Withdrawn by @qa_member: answered elsewhere",
        ),
    ]
    request = {
        **SOURCES,
        "call_site": "review.goals",
        "goal_filter": {},
        "user_provided": {"communities": ["field_lab"]},
    }
    save(run_dir, "review.goals", "request", request)
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.goals"],
        home,
        table,
        sessions,
        Symposium(served={"field_lab/qa_member": served}),
    )
    assert code == 0, answer
    listed = answer["user_provided"]["communities"][0]["goals"]
    assert [g["goal"] for g in listed] == ["qa_member_principal_alpha_goal_v2"]
    assert listed[0]["current"] is True


def test_a_goal_not_found_is_reported_with_what_it_was_checked_for(
    home, table, sessions, run_dir
):
    request = {
        k: v
        for k, v in {
            **SOURCES,
            "call_site": "review.goals",
            "goal_filter": {"mode": "survey"},
            "user_provided": {
                "goals": [{"community": "field_lab", "goal": "missing_goal_v1"}]
            },
        }.items()
        if k != "skill"
    }
    save(run_dir, "review.goals", "request", request)
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.goals"],
        home,
        table,
        sessions,
    )
    assert code == 0
    assert any(
        "missing_goal_v1" in p and "mode=survey" in p and "skill=" not in p
        for p in answer["problems"]
    )


# ── a response is read only after its capture ───────────────────────────────────────────
def test_capture_records_that_it_ran(home, table, sessions, run_dir):
    captured(run_dir, home, table, sessions)
    record = json.loads(
        (run_dir / "goal_chooser.review.sources.capture.json").read_text()
    )
    assert record["call_site"] == "review.sources"
    assert record["captured_ns"] > 0 and len(record["request_sha256"]) == 64


def test_a_response_written_without_capture_is_refused(home, table, sessions, run_dir):
    save(run_dir, "review.sources", "request", SOURCES)
    save(run_dir, "review.sources", "response", SAVED)
    code, answer = respond(home, table, sessions)
    assert code == 1
    assert any("without `goal-chooser capture`" in f for f in answer["faults"])


def test_a_response_written_before_its_capture_is_refused(
    home, table, sessions, run_dir
):
    save(run_dir, "review.sources", "request", SOURCES)
    save(run_dir, "review.sources", "response", SAVED)
    response = run_dir / "goal_chooser.review.sources.response.json"
    os.utime(response, ns=(1, 1))  # written long before
    captured(run_dir, home, table, sessions)
    code, answer = respond(home, table, sessions)
    assert code == 1
    assert any("before its capture" in f for f in answer["faults"])


def test_a_request_changed_after_capture_is_refused(home, table, sessions, run_dir):
    captured(run_dir, home, table, sessions)
    save(run_dir, "review.sources", "request", {**SOURCES, "purpose": "another"})
    save(run_dir, "review.sources", "response", SAVED)
    code, answer = respond(home, table, sessions)
    assert code == 1
    assert any("changed after it was captured" in f for f in answer["faults"])


def test_capture_again_then_respond_is_read(home, table, sessions, run_dir):
    captured(run_dir, home, table, sessions)
    save(run_dir, "review.sources", "request", {**SOURCES, "purpose": "another"})
    code, _ = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )
    assert code == 0
    save(run_dir, "review.sources", "response", SAVED)
    code, answer = respond(home, table, sessions)
    assert code == 0 and answer == SAVED


# ── asking the record: Symposium's own call site, `symposium.ask` ────────────────────────
ASK_DOC = (REFERENCE / "ASK_THE_RECORD.md").read_text()


def ask_request():
    """The request `ASK_THE_RECORD.md` states, the one place `symposium.ask` is defined."""
    blocks = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", ASK_DOC, re.S)]
    return next(b for b in blocks if b.get("call_site") == "symposium.ask")


def test_the_ask_request_satisfies_the_schema_and_names_no_skill():
    request = ask_request()
    assert faults(request, REQUEST) == []
    assert "skill" not in request
    assert request in EXAMPLES  # GOAL_CHOOSER.md's worked pair is the same request


@pytest.fixture
def ask_run(home, table):
    runs = Runs("symposium", home, AgentProcess(table, windows=False, start=300))
    return (
        home / ".symposium-symposium" / "runs" / runs.start("ask", 1, pool=True)["run"]
    )


def ask(home, table, sessions, symposium=None):
    return chooser(
        ["capture", "--skill", "symposium", "--call-site", "symposium.ask"],
        home,
        table,
        sessions,
        symposium,
    )


def test_capture_for_symposium_lists_goals_of_every_skill(
    home, table, sessions, ask_run
):
    save(
        ask_run,
        "symposium.ask",
        "request",
        {**ask_request(), "user_provided": {"communities": ["field_lab"]}},
    )
    symposium = Symposium()
    code, answer = ask(home, table, sessions, symposium)
    assert code == 0, answer
    listed = [g["goal"] for g in answer["user_provided"]["communities"][0]["goals"]]
    assert sorted(listed) == sorted(NAMES)
    assert "--where" not in next(c for c in symposium.calls if c[0] == "goals")
    assert (ask_run / "goal_chooser.symposium.ask.capture.json").is_file()


# a goal with no `title`, carrying other text properties of its own
UNTITLED = Symposium(
    served={
        "field_lab/qa_member": [
            goal_doc(
                "qa_member_principal_untitled_goal_v1",
                "2026-11-30T10:12:41Z",
                skill="another_skill",
                statement="a skill's own property",
                text="If x, then y.",
            )
        ]
    }
)


def test_a_goal_with_no_title_is_listed_by_its_name_with_an_empty_title(
    home, table, sessions, ask_run
):
    save(
        ask_run,
        "symposium.ask",
        "request",
        {**ask_request(), "user_provided": {"communities": ["field_lab"]}},
    )
    code, answer = ask(home, table, sessions, UNTITLED)
    assert code == 0, answer
    listed = answer["user_provided"]["communities"][0]["goals"]
    assert listed == [
        {
            "key": "field_lab/qa_member_principal_untitled_goal_v1",
            "community": "field_lab",
            "user_context": "field_lab/qa_member",
            "goal": "qa_member_principal_untitled_goal_v1",
            "title": "",
            "created": "2026-11-30T10:12:41Z",
            "current": True,
        }
    ]


def test_capturing_again_overwrites_the_capture_record(home, table, sessions, ask_run):
    save(ask_run, "symposium.ask", "request", ask_request())
    assert ask(home, table, sessions)[0] == 0
    path = ask_run / "goal_chooser.symposium.ask.capture.json"
    first = json.loads(path.read_text())
    save(
        ask_run, "symposium.ask", "request", {**ask_request(), "purpose": "a new topic"}
    )
    assert ask(home, table, sessions)[0] == 0
    again = json.loads(path.read_text())
    assert again["captured_ns"] > first["captured_ns"]
    assert again["request_sha256"] != first["request_sha256"]


# ── the dialog's step 2, and what `capture` offers it ────────────────────────────────────
def step(n, until):
    return " ".join(DOC.split(f"{n}. **", 1)[1].split(f"{until}. **", 1)[0].split())


def section(title):
    return " ".join(DOC.split(f"### {title}", 1)[1].split("\n#", 1)[0].split())


# ── the prose: what `capture` reads, its pages, the dialog ────────────────────────────────
def test_capture_reads_the_data_server_never_a_record_copy_in_prose():
    read = section("What `capture` reads: the data server, never a record copy")
    assert "reads no session's copy of the record and runs no `sync`" in read
    assert "/symposium data artifacts --type ResearchGoal --all" in read
    assert (
        "does not answer, for any reason" in read
        and "only live communities are listed" in read
    )
    assert "/symposium goals --record <folder>" in read


def test_pages_are_stated_once_for_every_call_site():
    pages = section("Pages")
    assert "the same way for every call site" in pages
    for field in ("`items`", "`display`", "`next`", "`prev`"):
        assert field in pages
    for line in (
        "`` - `<community>` — `<goal>`: <title> ``",
        "`` - `<community>` — `<goal>` ``",
        "`` - `<community>` ``",
    ):
        assert line in pages
    assert "Show a page's `display` word for word" in pages
    assert "run `page --at <next>`, or `--at <prev>` to go back" in pages
    assert "written into the response from its record in that page's `items`" in pages
    assert "total" not in pages


def test_the_dialog_shows_pages_and_writes_from_their_items():
    assert step(2, 3).startswith(
        "The items.** Show the first page's `display` word for word"
    )
    assert "adding nothing that ranks, groups or suggests" in step(2, 3)
    assert "the goals chosen are the pairs chosen" in step(3, 4)
    assert "copied from the chosen items" in step(5, 6) if "6. **" in DOC else True
    assert "sync" not in step(2, 3) + step(3, 4)


def test_the_commands_table_names_capture_page_and_response():
    rows = [
        line
        for line in DOC.splitlines()
        if line.startswith("| `/symposium goal-chooser")
    ]
    names = [r.split("`")[1] for r in rows]
    assert names == [
        "/symposium goal-chooser capture",
        "/symposium goal-chooser page --at <key>",
        "/symposium goal-chooser response",
    ]
    assert "live ones only" in rows[0] and "the first page of items" in rows[0]


# ── the data server: what `capture` reads, and which communities are live ────────────────
TITLED = goal_doc(
    "qa_member_principal_soil_drought_survey_goal_v1",
    "2026-11-21T00:04:10Z",
    title="How drought shapes soil microbes",
    skill=SKILL,
)
UNTITLED_GOAL = goal_doc(
    "qa_member_principal_soil_drought_notes_goal_v1",
    "2026-11-22T00:00:00Z",
    skill="another-skill",
    text="Notes, no title.",
)
ANY_SKILL = {
    "call_site": "review.goals",
    "purpose": "the goals to read",
    "goal_filter": {},
    "access": "read",
    "communities": "one_or_more",
    "new_community": False,
    "goals_per_community": "one_or_more",
}
NO_GOALS = {
    "call_site": "review.goals",
    "purpose": "where to publish",
    "access": "read",
    "communities": "exactly_one",
    "new_community": True,
    "goals_per_community": "none",
}


def offering():
    """field_lab holds a goal with a title and one without; other_lab does not answer."""
    return Symposium(
        served={"field_lab/qa_member": [TITLED, UNTITLED_GOAL]},
        unreadable={"other_lab/reader"},
    )


def offer(home, table, sessions, run_dir, request, symposium=None):
    save(run_dir, "review.goals", "request", request)
    symposium = symposium or offering()
    code, answer = chooser(
        ["capture", "--skill", SKILL, "--call-site", "review.goals"],
        home,
        table,
        sessions,
        symposium,
    )
    assert code == 0, answer
    return answer, symposium


def record_items(run_dir):
    return json.loads((run_dir / "goal_chooser.review.goals.capture.json").read_text())[
        "items"
    ]


def test_capture_reads_each_community_from_the_data_server_never_a_record_copy(
    home, table, sessions, run_dir
):
    _, symposium = offer(home, table, sessions, run_dir, ANY_SKILL)
    assert [c for c in symposium.calls if c[0] == "sync"] == []
    listing = ["data", "artifacts", "--type", "ResearchGoal", "--all", "--user-context"]
    assert [c[-1] for c in symposium.calls if c[:6] == listing] == [
        "field_lab/qa_member",
        "other_lab/reader",
    ]
    fetched = [c[2] for c in symposium.calls if c[:2] == ["data", "artifact"]]
    assert fetched == [TITLED["artifact"]["name"], UNTITLED_GOAL["artifact"]["name"]]
    goals = [c for c in symposium.calls if c[0] == "goals"]
    assert [c[c.index("--user-context") + 1] for c in goals] == ["field_lab/qa_member"]
    assert all("--record" in c for c in goals)


def test_a_dead_community_is_left_out_where_goals_are_asked(
    home, table, sessions, run_dir
):
    answer, _ = offer(home, table, sessions, run_dir, ANY_SKILL)
    assert {i["community"] for i in record_items(run_dir)} == {"field_lab"}
    assert "other_lab" not in answer["page"]["display"]


def test_a_dead_community_is_left_out_where_no_goals_are_asked(
    home, table, sessions, run_dir
):
    answer, _ = offer(home, table, sessions, run_dir, NO_GOALS)
    assert [i["key"] for i in record_items(run_dir)] == ["field_lab"]
    assert answer["page"]["display"] == "- `field_lab`\n"


def test_no_live_community_gives_an_empty_page(home, table, sessions, run_dir):
    dead = Symposium(unreadable={"field_lab/qa_member", "other_lab/reader"})
    answer, _ = offer(home, table, sessions, run_dir, ANY_SKILL, dead)
    assert answer["page"] == {"items": [], "display": "", "next": None, "prev": None}


def test_a_community_holding_no_matching_goal_gives_no_pair(
    home, table, sessions, run_dir
):
    symposium = Symposium(
        served={"field_lab/qa_member": [], "other_lab/reader": [TITLED]}
    )
    offer(home, table, sessions, run_dir, ANY_SKILL, symposium)
    assert [i["community"] for i in record_items(run_dir)] == ["other_lab"]


def test_a_community_with_two_sessions_is_read_once(home, table, sessions, run_dir):
    second = home / ".symposium" / "member" / "field_lab" / "qa_gate" / ".symposium"
    second.mkdir(parents=True)
    (second / "context.json").write_text(
        json.dumps(
            {
                "community": "field_lab",
                "handle": "qa_gate",
                "home": "field_lab",
                "access": {"roles": [], "context": {"grants": {"read": ["*"]}}},
            }
        )
    )
    both = [TITLED, UNTITLED_GOAL]
    served = {"field_lab/qa_gate": both, "field_lab/qa_member": both}
    _, symposium = offer(
        home, table, sessions, run_dir, ANY_SKILL, Symposium(served=served)
    )
    listing = ["data", "artifacts", "--type", "ResearchGoal", "--all", "--user-context"]
    contexts = [c[-1] for c in symposium.calls if c[:6] == listing]
    assert len([c for c in contexts if c.startswith("field_lab/")]) == 1
    assert len([i for i in record_items(run_dir) if i["community"] == "field_lab"]) == 2


def server_root_session(home):
    """field_lab's server root: a server-level session, listed before every member session."""
    context = home / ".symposium" / "admin" / "field_lab" / "root" / ".symposium"
    context.mkdir(parents=True)
    (context / "context.json").write_text(
        json.dumps(
            {
                "community": "field_lab",
                "handle": "root",
                "home": "",
                "access": {"roles": [], "context": {"grants": {"read": ["*"]}}},
            }
        )
    )


def test_a_community_is_read_as_its_own_session_before_a_server_level_one(
    home, table, sessions, run_dir
):
    server_root_session(home)
    both = [TITLED, UNTITLED_GOAL]
    served = {"field_lab/root": both, "field_lab/qa_member": both}
    offer(home, table, sessions, run_dir, ANY_SKILL, Symposium(served=served))
    contexts = {
        i["user_context"]
        for i in record_items(run_dir)
        if i["community"] == "field_lab"
    }
    assert contexts == {"field_lab/qa_member"}


def test_a_community_held_only_at_server_level_is_read_as_that_session(
    home, table, sessions, run_dir
):
    server_root_session(home)
    shutil.rmtree(home / ".symposium" / "member" / "field_lab")
    served = {"field_lab/root": [TITLED]}
    offer(home, table, sessions, run_dir, ANY_SKILL, Symposium(served=served))
    contexts = {
        i["user_context"]
        for i in record_items(run_dir)
        if i["community"] == "field_lab"
    }
    assert contexts == {"field_lab/root"}


def test_a_request_asking_no_goals_gives_live_communities_by_name_and_fetches_no_goal(
    home, table, sessions, run_dir
):
    _, symposium = offer(home, table, sessions, run_dir, NO_GOALS, Symposium())
    assert record_items(run_dir) == [
        {
            "key": "field_lab",
            "community": "field_lab",
            "user_context": "field_lab/qa_member",
        },
        {
            "key": "other_lab",
            "community": "other_lab",
            "user_context": "other_lab/reader",
        },
    ]
    assert [
        c for c in symposium.calls if c[:2] == ["data", "artifact"] or c[0] == "goals"
    ] == []


def test_a_pair_carries_every_field_the_response_needs(home, table, sessions, run_dir):
    offer(home, table, sessions, run_dir, ANY_SKILL)
    assert record_items(run_dir)[0] == {
        "key": "field_lab/qa_member_principal_soil_drought_survey_goal_v1",
        "community": "field_lab",
        "user_context": "field_lab/qa_member",
        "goal": "qa_member_principal_soil_drought_survey_goal_v1",
        "title": "How drought shapes soil microbes",
        "created": "2026-11-21T00:04:10Z",
        "current": True,
    }


def test_titled_pairs_come_first_each_group_newest_first_then_by_names(
    home, table, sessions, run_dir
):
    def g(name, created, title=None):
        return goal_doc(name, created, **({"title": title} if title else {}))

    symposium = Symposium(
        served={
            "field_lab/qa_member": [
                g(
                    "qa_member_principal_a_goal_v1",
                    "2026-01-01T00:00:00Z",
                    "Old titled",
                ),
                g("qa_member_principal_b_goal_v1", "2026-03-01T00:00:00Z"),
                g(
                    "qa_member_principal_c_goal_v1",
                    "2026-02-01T00:00:00Z",
                    "New titled",
                ),
            ],
            "other_lab/reader": [
                g(
                    "qa_member_principal_a_goal_v1",
                    "2026-02-01T00:00:00Z",
                    "Tied titled",
                ),
                g("qa_member_principal_d_goal_v1", "2026-04-01T00:00:00Z"),
            ],
        }
    )
    offer(home, table, sessions, run_dir, ANY_SKILL, symposium)
    assert (
        [i["key"] for i in record_items(run_dir)]
        == [
            "field_lab/qa_member_principal_c_goal_v1",  # titled, 2026-02, field_lab before other_lab
            "other_lab/qa_member_principal_a_goal_v1",  # titled, 2026-02
            "field_lab/qa_member_principal_a_goal_v1",  # titled, 2026-01
            "other_lab/qa_member_principal_d_goal_v1",  # untitled, 2026-04
            "field_lab/qa_member_principal_b_goal_v1",  # untitled, 2026-03
        ]
    )


# ── pages ─────────────────────────────────────────────────────────────────────────────────
def pairs(n):
    """n titled pairs, already in order, keyed c/gNN."""
    return [
        {
            "key": f"c/g{k:02d}",
            "community": "c",
            "user_context": "c/h",
            "goal": f"g{k:02d}",
            "title": f"Goal {k}",
            "created": "x",
            "current": True,
        }
        for k in range(1, n + 1)
    ]


def keys(page_):
    return [i["key"] for i in page_["items"]]


def test_ten_items_or_fewer_are_one_page():
    for n in (1, 9, 10):
        first = page(pairs(n))
        assert (
            len(first["items"]) == n and first["next"] is None and first["prev"] is None
        )


def test_eleven_items_make_a_second_page_of_one():
    items = pairs(11)
    first = page(items)
    assert first["next"] == "c/g11"
    second = page(items, first["next"])
    assert (
        keys(second) == ["c/g11"]
        and second["prev"] == "c/g01"
        and second["next"] is None
    )


def test_twenty_five_items_page_forward_and_back():
    items = pairs(25)
    first = page(items)
    assert keys(first) == [f"c/g{k:02d}" for k in range(1, 11)]
    assert first["next"] == "c/g11" and first["prev"] is None
    second = page(items, first["next"])
    assert keys(second) == [f"c/g{k:02d}" for k in range(11, 21)]
    assert second["prev"] == "c/g01" and second["next"] == "c/g21"
    last = page(items, second["next"])
    assert keys(last) == [f"c/g{k:02d}" for k in range(21, 26)]
    assert last["next"] is None and last["prev"] == "c/g11"
    assert page(items, last["prev"]) == second


def test_community_items_page_the_same_way():
    items = [
        {"key": f"c{k:02d}", "community": f"c{k:02d}", "user_context": "x/h"}
        for k in range(1, 13)
    ]
    first = page(items)
    assert first["next"] == "c11" and first["display"].count("\n") == 10
    assert keys(page(items, "c11")) == ["c11", "c12"]


def test_a_pages_items_and_display_list_the_same_items_in_order():
    first = page(pairs(25))
    lines = first["display"].splitlines()
    assert [line.split("`")[3] for line in lines] == [i["goal"] for i in first["items"]]


def test_display_writes_each_kind_of_item_on_its_line():
    items = [
        {**pairs(1)[0], "key": "c/a", "goal": "a", "title": "A title"},
        {**pairs(1)[0], "key": "c/b", "goal": "b", "title": ""},
        {"key": "d", "community": "d", "user_context": "d/h"},
    ]
    assert page(items)["display"] == "- `c` — `a`: A title\n- `c` — `b`\n- `d`\n"


def test_the_page_command_cuts_pages_from_the_capture_record(
    home, table, sessions, run_dir
):
    many = [
        goal_doc(
            f"qa_member_principal_g{k:02d}_goal_v1",
            f"2026-01-{k:02d}T00:00:00Z",
            title=f"G{k}",
        )
        for k in range(1, 13)
    ]
    answer, _ = offer(
        home,
        table,
        sessions,
        run_dir,
        ANY_SKILL,
        Symposium(served={"field_lab/qa_member": many}),
    )
    first = answer["page"]
    assert len(first["items"]) == 10 and first["prev"] is None and first["next"]
    code, second = chooser(
        [
            "page",
            "--skill",
            SKILL,
            "--call-site",
            "review.goals",
            "--at",
            first["next"],
        ],
        home,
        table,
        sessions,
    )
    assert code == 0, second
    assert len(second["items"]) == 2 and second["prev"] == first["items"][0]["key"]
    assert second == page(record_items(run_dir), first["next"])


def test_the_page_command_refuses_an_unknown_key_and_a_call_site_not_captured(
    home, table, sessions, run_dir
):
    offer(home, table, sessions, run_dir, ANY_SKILL)
    code, answer = chooser(
        [
            "page",
            "--skill",
            SKILL,
            "--call-site",
            "review.goals",
            "--at",
            "nowhere/none",
        ],
        home,
        table,
        sessions,
    )
    assert code == 1 and "no item keyed" in answer["error"]
    code, answer = chooser(
        ["page", "--skill", SKILL, "--call-site", "never.captured", "--at", "x"],
        home,
        table,
        sessions,
    )
    assert code == 1 and "was not captured" in answer["error"]


# ── the response, written from page items; what the prompt names ─────────────────────────
def test_a_response_written_from_page_items_is_read_by_response(
    home, table, sessions, run_dir
):
    answer, _ = offer(home, table, sessions, run_dir, ANY_SKILL)
    chosen = answer["page"]["items"][0]
    written = {
        "call_site": "review.goals",
        "status": "captured",
        "communities": [
            {
                "community": chosen["community"],
                "user_context": chosen["user_context"],
                "new": False,
                "goals_scope": "chosen",
                "goals": [
                    {
                        k2: chosen[k1]
                        for k1, k2 in (
                            ("goal", "name"),
                            ("title", "title"),
                            ("created", "created"),
                            ("current", "current"),
                        )
                    }
                ],
            }
        ],
    }
    assert faults(written, RESPONSE) == []
    save(run_dir, "review.goals", "response", written)
    code, read = chooser(
        ["response", "--skill", SKILL, "--call-site", "review.goals"],
        home,
        table,
        sessions,
    )
    assert code == 0 and read == written


def test_a_goal_the_prompt_names_is_found_off_the_first_page(
    home, table, sessions, run_dir
):
    many = [
        goal_doc(
            f"qa_member_principal_g{k:02d}_goal_v1",
            f"2026-01-{k:02d}T00:00:00Z",
            title=f"G{k}",
        )
        for k in range(1, 13)
    ]
    oldest = "qa_member_principal_g01_goal_v1"  # newest first: the last item, page 2
    request = {
        **ANY_SKILL,
        "user_provided": {"goals": [{"community": "field_lab", "goal": oldest}]},
    }
    answer, _ = offer(
        home,
        table,
        sessions,
        run_dir,
        request,
        Symposium(served={"field_lab/qa_member": many}),
    )
    assert oldest not in answer["page"]["display"]
    assert answer["user_provided"]["goals"] == [
        {"community": "field_lab", "goal": oldest, "found": True}
    ]


def test_a_community_the_prompt_names_is_printed_with_its_goals(
    home, table, sessions, run_dir
):
    request = {**ANY_SKILL, "user_provided": {"communities": ["field_lab"]}}
    answer, _ = offer(home, table, sessions, run_dir, request)
    named = answer["user_provided"]["communities"][0]
    assert named["eligible"] is True and named["user_context"] == "field_lab/qa_member"
    assert [i["goal"] for i in named["goals"]] == [
        TITLED["artifact"]["name"],
        UNTITLED_GOAL["artifact"]["name"],
    ]


def test_the_capture_record_holds_the_whole_list(home, table, sessions, run_dir):
    answer, _ = offer(home, table, sessions, run_dir, ANY_SKILL)
    assert (
        record_items(run_dir)[: len(answer["page"]["items"])] == answer["page"]["items"]
    )


def test_goals_over_the_fetched_copy_runs_through_symposium_with_several_sessions(
    sessions, home, tmp_path, monkeypatch
):
    """The `goals` call `capture` makes, through the real `/symposium` entry point, on a machine
    holding several sessions: `/symposium` names the session a command runs as, so the call
    carries the community's `--user-context` beside `--record`, and reads the fetched copy."""
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    folder = tmp_path / "fetched"
    folder.mkdir()
    doc = Symposium.DOCS[0]
    (folder / f"{doc['artifact']['name']}.json").write_text(json.dumps(doc))
    seen = []

    def symposium(argv):
        """The real `/symposium` for `goals`; the data server's two commands from `DOCS`."""
        if argv[0] == "goals":
            seen.append(argv)
            at = argv.index("--record") + 1
            return run_symposium([*argv[:at], str(folder), *argv[at + 1 :]])
        return Symposium()(argv)

    chooser_ = GoalChooser(SKILL, home, sessions=sessions, symposium=symposium)
    goals = chooser_.community_goals(
        {"goal_filter": {}, "goals_per_community": "one_or_more"}, "field_lab/qa_member"
    )
    assert [g["name"] for g in goals] == [doc["artifact"]["name"]], seen
    # without the session named, `/symposium` refuses: the bug this guards
    code, answer = run_symposium(["goals", "--record", str(folder)])
    assert code != 0 and "several Symposium sessions" in json.dumps(answer)
