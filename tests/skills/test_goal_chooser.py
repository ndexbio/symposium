"""The goal chooser's commands (`/symposium goal-chooser …`, reference/GOAL_CHOOSER.md): the two
schemas and the worked pairs; `capture` checks the saved request, lists the eligible sessions
and checks what the user's prompt named; `response` validates the saved response. On a temporary
home and `~/.symposium/`, an injected process table, and a stand-in for the /symposium commands
`capture` runs (access, sync, goals)."""

import json
import os
import re
import sys

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))

from agent_process import AgentProcess, Process  # noqa: E402
from goal_chooser import REFERENCE, command, faults, load_schema  # noqa: E402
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


class Symposium:
    """Stands in for the /symposium commands capture runs; records each call."""

    def __init__(self):
        self.calls = []

    GOALS = [
        {
            "name": "qa_member_principal_soil_drought_survey_goal_v1",
            "created": "2026-11-21T00:04:10Z",
            "current": True,
            "properties": {
                "title": "How drought shapes soil microbial communities",
                "skill": SKILL,
                "mode": "survey",
            },
        },
        {
            "name": "qa_member_principal_soil_drought_samples_goal_v1",
            "created": "2026-11-29T19:52:04Z",
            "current": True,
            "properties": {
                "title": "Soil samples from the drought plots",
                "skill": "another-skill",
                "mode": "collect",
            },
        },
    ]

    def __call__(self, argv):
        self.calls.append(argv)
        if argv[0] == "goals":
            where = [
                argv[i + 1].split("=", 1) for i, a in enumerate(argv) if a == "--where"
            ]
            goals = [
                g
                for g in self.GOALS
                if all(g["properties"].get(k) == v for k, v in where)
            ]
            return 0, {"goals": goals, "count": len(goals)}
        return 0, {}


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
    # roles refreshed per session; the community synced before its goals were listed
    assert ["access", "--user-context", "field_lab/qa_member"] in symposium.calls
    sync = symposium.calls.index(["sync", "--user-context", "field_lab/qa_member"])
    goals = next(i for i, c in enumerate(symposium.calls) if c[0] == "goals")
    assert sync < goals
    assert symposium.calls[goals][:5] == [
        "goals",
        "--where",
        f"skill={SKILL}",
        "--where",
        "mode=survey",
    ]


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
    listed = [g["name"] for g in answer["user_provided"]["communities"][0]["goals"]]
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
    assert listed == [g["name"] for g in Symposium.GOALS]
    assert "--where" not in call


def test_capture_with_skill_lists_only_that_skills_goals(
    home, table, sessions, run_dir
):
    request = {**SOURCES, "call_site": "review.goals", "goal_filter": {}}
    listed, call = capture_goals(request, home, table, sessions, run_dir)
    assert listed == ["qa_member_principal_soil_drought_survey_goal_v1"]
    assert call[1:3] == ["--where", f"skill={SKILL}"]


class RecordSymposium(Symposium):
    """Answers `goals` from a record copy built here, with the goal commands themselves."""

    def __init__(self, record):
        super().__init__()
        self.record = record

    def __call__(self, argv):
        self.calls.append(argv)
        if argv[0] != "goals":
            return 0, {}
        sys.path.insert(0, str(REPO / "tools"))
        import contextlib
        import io

        import goals

        at = argv.index("--user-context") if "--user-context" in argv else len(argv)
        flags = argv[:at] + argv[at + 2 :]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = goals.main([*flags, "--record", str(self.record)])
        return code, json.loads(out.getvalue())


def test_goals_are_offered_by_latest_version_and_a_withdrawn_goal_is_not(
    home, table, sessions, run_dir, tmp_path
):
    """A revised goal is offered once, by its latest version; a withdrawn goal is not offered."""
    record = tmp_path / "record"
    record.mkdir()

    def goal(name, created, **h):
        doc = {
            "artifact": {
                "name": name,
                "type": "ResearchGoal",
                "created": created,
                "published_by": "@qa_member",
                "skill": SKILL,
                "mode": "survey",
                "title": name,
                **h,
            },
            "objects": [],
            "relationships": [],
        }
        (record / f"{name}.json").write_text(json.dumps(doc))

    goal("qa_member_principal_alpha_goal_v1", "2026-01-01T00:00:01+00:00")
    goal(
        "qa_member_principal_alpha_goal_v2",
        "2026-01-01T00:00:02+00:00",
        supersedes=["@qa_member_principal_alpha_goal_v1"],
        supersedes_rationale="Clearer.",
    )
    goal("qa_member_principal_beta_goal_v1", "2026-01-01T00:00:03+00:00")
    goal(
        "qa_member_principal_beta_goal_v2",
        "2026-01-01T00:00:04+00:00",
        supersedes=["@qa_member_principal_beta_goal_v1"],
        supersedes_rationale="Withdrawn by @qa_member: answered elsewhere",
    )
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
        RecordSymposium(record),
    )
    assert code == 0, answer
    listed = answer["user_provided"]["communities"][0]["goals"]
    assert [g["name"] for g in listed] == ["qa_member_principal_alpha_goal_v2"]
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
    listed = [g["name"] for g in answer["user_provided"]["communities"][0]["goals"]]
    assert listed == [g["name"] for g in Symposium.GOALS]
    assert "--where" not in next(c for c in symposium.calls if c[0] == "goals")
    assert (ask_run / "goal_chooser.symposium.ask.capture.json").is_file()


class UntitledSymposium(Symposium):
    """A goal with no `title`, carrying other text properties of its own."""

    GOALS = [
        {
            "name": "qa_member_principal_untitled_goal_v1",
            "created": "2026-11-30T10:12:41Z",
            "current": True,
            "properties": {
                "skill": "another_skill",
                "statement": "a skill's own property",
                "text": "If x, then y.",
            },
        }
    ]


def test_a_goal_with_no_title_is_listed_by_its_name_with_an_empty_title(
    home, table, sessions, ask_run
):
    save(
        ask_run,
        "symposium.ask",
        "request",
        {**ask_request(), "user_provided": {"communities": ["field_lab"]}},
    )
    code, answer = ask(home, table, sessions, UntitledSymposium())
    assert code == 0, answer
    listed = answer["user_provided"]["communities"][0]["goals"]
    assert listed == [
        {
            "name": "qa_member_principal_untitled_goal_v1",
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
