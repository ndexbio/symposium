"""The goal chooser's commands (`/symposium goal-chooser …`, reference/GOAL_CHOOSER.md): the two
schemas and the worked pairs; `capture` checks the saved request, reads each data server once
and checks what the user's prompt named; `response` validates the saved response. On a temporary
home and `~/.symposium/`, an injected process table, and a stand-in for the one /symposium
command `capture` runs, `data eligible`."""

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))
sys.path.insert(0, str(REPO / "tools"))

import goal_chooser  # noqa: E402
from agent_process import AgentProcess, Process  # noqa: E402
from goal_chooser import (  # noqa: E402
    REFERENCE,
    command,
    faults,
    load_schema,
    page,
)
from runs import RunError, Runs  # noqa: E402
from sessions import Sessions  # noqa: E402
from symposium_rules.goals import current_goals  # noqa: E402

SKILL = "example-skill"
REQUEST = load_schema(REFERENCE, "goal_chooser_request_schema.json")
RESPONSE = load_schema(REFERENCE, "goal_chooser_response_schema.json")
DOC = (REFERENCE / "GOAL_CHOOSER.md").read_text()
EXAMPLES = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", DOC, re.S)]
URL_A, URL_B = "http://hosta:8790", "http://hostb:8790"
HOST_A, HOST_B = "hosta:8790", "hostb:8790"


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


def held(home, community, handle, home_community=None, url=URL_A, kind="member"):
    """A session this machine holds, on the data server at `url`."""
    directory = home / ".symposium" / kind / community / handle / ".symposium"
    directory.mkdir(parents=True)
    (directory / "context.json").write_text(
        json.dumps(
            {
                "community": community,
                "handle": handle,
                "home": community if home_community is None else home_community,
                "data-server-url": url,
                "server_id": f"srv-{url}",
                "access": {"roles": [], "context": {"grants": {"read": ["*"]}}},
            }
        )
    )


@pytest.fixture
def sessions(home, table):
    held(home, "field_lab", "qa_member")
    held(home, "other_lab", "reader")
    return Sessions(
        home / ".symposium", home, AgentProcess(table, windows=False, start=300)
    )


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


class Symposium:
    """Stands in for `/symposium data eligible`, recording each call and the sessions it was
    given: each data server answers as `POST /v1/memberships` does. A community is answered once,
    as its own member's session before a server-level one, then the first given; at goal depth
    with the current goals matching `where`, by the shared goal rules, from the goals `served`
    to the session chosen (`DOCS` for every one by default). A session in `dead` is not on its
    server; one in `read_only` holds no publish. A server in `failing` answers its report and
    exit code instead; every server answers after `delay` seconds."""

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

    def __init__(
        self,
        served=None,
        dead=(),
        read_only=("other_lab/reader",),
        failing=None,
        delay=0.0,
    ):
        self.calls = []
        self.sent = {}
        self.served = served
        self.dead = set(dead)
        self.read_only = set(read_only)
        self.failing = failing or {}
        self.delay = delay

    def docs(self, context):
        return self.DOCS if self.served is None else self.served.get(context, [])

    def __call__(self, argv):
        self.calls.append(argv)
        if argv[:2] != ["data", "eligible"]:
            return 0, {}

        def opt(flag):
            return argv[argv.index(flag) + 1]

        url, access, depth = (
            opt("--data-server-url"),
            opt("--access"),
            opt("--depth"),
        )
        where = [
            tuple(argv[i + 1].split("=", 1))
            for i, a in enumerate(argv)
            if a == "--where"
        ]
        given = json.loads(Path(opt("--sessions")).read_text())
        self.sent[url] = given
        time.sleep(self.delay)
        if url in self.failing:
            return self.failing[url]
        chosen = {}
        for order, s in enumerate(given):
            context = f"{s['community']}/{s['handle']}"
            if context in self.dead or (
                access == "publish" and context in self.read_only
            ):
                continue
            rank = (s["home"] is None, order)
            key = s["community"].lower()
            if key not in chosen or rank < chosen[key][0]:
                chosen[key] = (rank, s["community"], context)
        communities = []
        for _, name, context in sorted(chosen.values(), key=lambda c: c[1].lower()):
            item = {"community": name, "user_context": context}
            if depth == "goal":
                item["goals"] = [
                    {
                        "name": g["name"],
                        "title": g["properties"].get("title") or "",
                        "created": g["created"],
                    }
                    for g in current_goals(self.docs(context), where)
                ]
            communities.append(item)
        return 0, {"server_id": opt("--server-id"), "communities": communities}

    def eligible(self):
        return [c for c in self.calls if c[:2] == ["data", "eligible"]]


def option(call, flag):
    return call[call.index(flag) + 1]


def wheres(call):
    return [call[i + 1] for i, a in enumerate(call) if a == "--where"]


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
                        "goals": [{"name": "g", "title": "", "created": ""}],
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


def test_capture_reads_by_access_and_checks_what_the_prompt_named(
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
    assert set(answer) == {
        "run_dir",
        "request",
        "page",
        "user_provided",
        "problems",
        "response_path",
    }
    # publish access: the server answers the member's community, not the reader's
    assert {i["community"] for i in answer["page"]["items"]} == {"field_lab"}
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
    # one `data eligible` for the one server, carrying the request's access, depth and filter
    assert symposium.calls == symposium.eligible()
    [call] = symposium.calls
    assert option(call, "--data-server-url") == URL_A
    assert option(call, "--server-id") == f"srv-{URL_A}"
    assert option(call, "--access") == "publish"
    assert option(call, "--depth") == "goal"
    assert wheres(call) == [f"skill={SKILL}", "mode=survey"]
    assert symposium.sent[URL_A] == [
        {"community": "field_lab", "handle": "qa_member", "home": "field_lab"},
        {"community": "other_lab", "handle": "reader", "home": "other_lab"},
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
    `data eligible` call made)."""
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
    return listed, symposium.eligible()[0]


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
    assert wheres(call) == [f"skill={SKILL}"]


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
    assert wheres(symposium.eligible()[0]) == []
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
            "key": f"{HOST_A}/field_lab/qa_member_principal_untitled_goal_v1",
            "host": HOST_A,
            "community": "field_lab",
            "user_context": "field_lab/qa_member",
            "goal": "qa_member_principal_untitled_goal_v1",
            "title": "",
            "created": "2026-11-30T10:12:41Z",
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
    assert "`/symposium data eligible` once for each data server" in read
    assert "Only live communities are listed" in read
    assert "older than Data Server 0.2.2, or one that refuses the call" in read
    assert "named in `problems` as `<url>: <reason>`" in read


def test_pages_are_stated_once_for_every_call_site():
    pages = section("Pages")
    assert "the same way for every call site" in pages
    for field in ("`items`", "`display`", "`next`", "`prev`"):
        assert field in pages
    for line in (
        "`` - `<host>/<community>` — `<goal>`: <title> ``",
        "`` - `<host>/<community>` — `<goal>` ``",
        "`` - `<host>/<community>` ``",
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
        "/symposium goal-chooser page --community <host>/<community> [--at <key>]",
        "/symposium goal-chooser response",
        "/symposium goal-chooser graph [--call-site <c> …] [--type <type>]",
    ]
    assert "live communities only" in rows[0] and "the first page of items" in rows[0]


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
    """field_lab holds a goal with a title and one without; other_lab is not on the server."""
    return Symposium(
        served={"field_lab/qa_member": [TITLED, UNTITLED_GOAL]},
        dead={"other_lab/reader"},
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


def test_capture_reads_each_data_server_once_never_a_record_copy(
    home, table, sessions, run_dir
):
    _, symposium = offer(home, table, sessions, run_dir, ANY_SKILL)
    assert symposium.calls == symposium.eligible()
    assert [option(c, "--data-server-url") for c in symposium.calls] == [URL_A]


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
    assert [i["key"] for i in record_items(run_dir)] == [f"{HOST_A}/field_lab"]
    assert answer["page"]["display"] == f"- `{HOST_A}/field_lab`\n"


def test_no_live_community_gives_an_empty_page(home, table, sessions, run_dir):
    dead = Symposium(dead={"field_lab/qa_member", "other_lab/reader"})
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
    held(home, "field_lab", "qa_gate")
    both = [TITLED, UNTITLED_GOAL]
    served = {"field_lab/qa_gate": both, "field_lab/qa_member": both}
    _, symposium = offer(
        home, table, sessions, run_dir, ANY_SKILL, Symposium(served=served)
    )
    assert len(symposium.eligible()) == 1
    assert len(symposium.sent[URL_A]) == 3
    assert len([i for i in record_items(run_dir) if i["community"] == "field_lab"]) == 2


def server_root_session(home):
    """field_lab's server root: a server-level session, listed before every member session."""
    held(home, "field_lab", "root", home_community="", kind="admin")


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


def test_each_servers_community_names_its_own_session(home, table, sessions, run_dir):
    """The same community and handle on two data servers: each server's community carries the
    `user_context` of this machine's session there, and it names that session."""
    folder = home / ".symposium" / "member" / "field_lab"
    held(home, "field_lab", "aside", url=URL_B)
    (folder / "aside").rename(folder / "qa_member@hostb_8790")
    context = folder / "qa_member@hostb_8790" / ".symposium" / "context.json"
    context.write_text(context.read_text().replace('"aside"', '"qa_member"'))
    offer(home, table, sessions, run_dir, NO_GOALS, Symposium())
    contexts = {
        i["host"]: i["user_context"]
        for i in record_items(run_dir)
        if i["community"] == "field_lab"
    }
    assert contexts == {h: f"{h}/field_lab/qa_member" for h in (HOST_A, HOST_B)}
    for host, url in ((HOST_A, URL_A), (HOST_B, URL_B)):
        session, _ = sessions.selected(["--user-context", contexts[host]])
        assert session.data_server_url == url


def test_a_request_asking_no_goals_gives_live_communities_by_name_and_fetches_no_goal(
    home, table, sessions, run_dir
):
    _, symposium = offer(home, table, sessions, run_dir, NO_GOALS, Symposium())
    assert record_items(run_dir) == [
        {
            "key": f"{HOST_A}/field_lab",
            "host": HOST_A,
            "community": "field_lab",
            "user_context": "field_lab/qa_member",
        },
        {
            "key": f"{HOST_A}/other_lab",
            "host": HOST_A,
            "community": "other_lab",
            "user_context": "other_lab/reader",
        },
    ]
    assert [option(c, "--depth") for c in symposium.calls] == ["community"]


def test_a_pair_carries_every_field_the_response_needs(home, table, sessions, run_dir):
    offer(home, table, sessions, run_dir, ANY_SKILL)
    assert record_items(run_dir)[0] == {
        "key": f"{HOST_A}/field_lab/qa_member_principal_soil_drought_survey_goal_v1",
        "host": HOST_A,
        "community": "field_lab",
        "user_context": "field_lab/qa_member",
        "goal": "qa_member_principal_soil_drought_survey_goal_v1",
        "title": "How drought shapes soil microbes",
        "created": "2026-11-21T00:04:10Z",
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
        [i["key"].removeprefix(f"{HOST_A}/") for i in record_items(run_dir)]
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
            "host": "h:1",
            "community": "c",
            "user_context": "c/h",
            "goal": f"g{k:02d}",
            "title": f"Goal {k}",
            "created": "x",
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
        {
            "key": f"c{k:02d}",
            "host": "h:1",
            "community": f"c{k:02d}",
            "user_context": "x/h",
        }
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
        {"key": "d", "host": "h:2", "community": "d", "user_context": "d/h"},
    ]
    assert page(items)["display"] == (
        "- `h:1/c` — `a`: A title\n- `h:1/c` — `b`\n- `h:2/d`\n"
    )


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


# ── several data servers ─────────────────────────────────────────────────────────────────
def two_servers(home):
    """field_lab on a second data server too, with a goal of its own there."""
    held(home, "field_lab", "lab_b", url=URL_B, kind="admin")


B_GOAL = goal_doc("lab_b_principal_soil_goal_v1", "2026-10-01T00:00:00Z", title="B")


def test_one_call_per_data_server_whatever_the_number_of_sessions(
    home, table, sessions, run_dir
):
    two_servers(home)
    held(home, "third_lab", "qa_member", url=URL_B)
    _, symposium = offer(home, table, sessions, run_dir, ANY_SKILL, Symposium())
    urls = sorted(option(c, "--data-server-url") for c in symposium.eligible())
    assert urls == [URL_A, URL_B]
    assert len(symposium.sent[URL_A]) == 2 and len(symposium.sent[URL_B]) == 2
    for call in symposium.eligible():
        url = option(call, "--data-server-url")
        assert option(call, "--server-id") == f"srv-{url}"


def test_data_servers_are_read_at_once(home, table, sessions, run_dir):
    for n in range(3):
        held(home, f"lab_{n}", "h", url=f"http://host{n}:8790")
    started = time.monotonic()
    offer(home, table, sessions, run_dir, ANY_SKILL, Symposium(delay=1.0))
    assert time.monotonic() - started < 2.5  # four servers, a second each


@pytest.mark.parametrize("kind", ["unreachable", "server_id_mismatch"])
def test_a_server_that_does_not_answer_as_itself_is_left_out_silently(
    home, table, sessions, run_dir, kind
):
    two_servers(home)
    failing = {URL_B: (1, {"error": "no", "kind": kind})}
    answer, _ = offer(
        home, table, sessions, run_dir, ANY_SKILL, Symposium(failing=failing)
    )
    assert answer["problems"] == []
    assert {i["host"] for i in record_items(run_dir)} == {HOST_A}


@pytest.mark.parametrize(
    "report",
    [
        {
            "error": f"incompatible data server: {URL_B} must be at least 0.2.2",
            "status": 404,
            "kind": "incompatible",
        },
        {"error": "the server is busy", "status": 503, "kind": "refused"},
    ],
)
def test_a_server_that_refuses_is_a_problem_and_the_others_are_offered(
    home, table, sessions, run_dir, report
):
    two_servers(home)
    symposium = Symposium(failing={URL_B: (1, report)})
    answer, _ = offer(home, table, sessions, run_dir, ANY_SKILL, symposium)
    assert answer["problems"] == [f"{URL_B}: {report['error']}"]
    assert {i["host"] for i in record_items(run_dir)} == {HOST_A}


def test_the_same_community_on_two_servers_is_two_items(home, table, sessions, run_dir):
    two_servers(home)
    _, _ = offer(home, table, sessions, run_dir, NO_GOALS, Symposium())
    items = [i for i in record_items(run_dir) if i["community"] == "field_lab"]
    assert [(i["key"], i["user_context"]) for i in items] == [
        (f"{HOST_A}/field_lab", "field_lab/qa_member"),
        (f"{HOST_B}/field_lab", "field_lab/lab_b"),
    ]
    display = page(record_items(run_dir))["display"]
    assert f"- `{HOST_A}/field_lab`\n" in display
    assert f"- `{HOST_B}/field_lab`\n" in display


def test_pages_cross_servers_by_their_host_qualified_keys(
    home, table, sessions, run_dir
):
    two_servers(home)
    many = [
        goal_doc(f"g{k:02d}_v1", f"2026-11-{k:02d}T00:00:00Z", title=f"G{k}")
        for k in range(1, 11)
    ]
    served = {"field_lab/qa_member": many, "field_lab/lab_b": [B_GOAL]}
    answer, _ = offer(
        home, table, sessions, run_dir, ANY_SKILL, Symposium(served=served)
    )
    first = answer["page"]
    assert first["next"] == f"{HOST_B}/field_lab/lab_b_principal_soil_goal_v1"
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
    assert [i["host"] for i in second["items"]] == [HOST_B]
    assert second["prev"] == f"{HOST_A}/field_lab/g10_v1"
    assert second["display"] == (
        f"- `{HOST_B}/field_lab` — `lab_b_principal_soil_goal_v1`: B\n"
    )


def provided(home, table, sessions, run_dir, user_provided, request=ANY_SKILL):
    two_servers(home)
    served = {
        "field_lab/qa_member": [TITLED, B_GOAL],
        "field_lab/lab_b": [B_GOAL],
        "other_lab/reader": [UNTITLED_GOAL],
    }
    answer, _ = offer(
        home,
        table,
        sessions,
        run_dir,
        {**request, "user_provided": user_provided},
        Symposium(served=served),
    )
    return answer


def test_a_community_named_on_two_servers_asks_the_user_which(
    home, table, sessions, run_dir
):
    answer = provided(home, table, sessions, run_dir, {"communities": ["field_lab"]})
    assert answer["problems"] == [
        f"field_lab is on more than one data server ({HOST_A}, {HOST_B}): "
        "ask the user which"
    ]
    [entry] = answer["user_provided"]["communities"]
    assert "user_context" not in entry
    candidates = entry["candidates"]
    assert [(c["host"], c["user_context"]) for c in candidates] == [
        (HOST_A, "field_lab/qa_member"),
        (HOST_B, "field_lab/lab_b"),
    ]
    assert {i["host"] for i in candidates[0]["goals"]} == {HOST_A}
    assert [i["goal"] for i in candidates[1]["goals"]] == [B_GOAL["artifact"]["name"]]


def test_a_community_named_on_two_servers_lists_no_goals_where_none_are_asked(
    home, table, sessions, run_dir
):
    answer = provided(
        home, table, sessions, run_dir, {"communities": ["field_lab"]}, NO_GOALS
    )
    [entry] = answer["user_provided"]["communities"]
    assert entry["candidates"] == [
        {"host": HOST_A, "user_context": "field_lab/qa_member"},
        {"host": HOST_B, "user_context": "field_lab/lab_b"},
    ]


def test_a_goal_named_on_two_servers_asks_the_user_which(
    home, table, sessions, run_dir
):
    name = B_GOAL["artifact"]["name"]
    answer = provided(
        home,
        table,
        sessions,
        run_dir,
        {"goals": [{"community": "field_lab", "goal": name}]},
    )
    assert answer["problems"] == [
        f"{name} in field_lab is on more than one data server ({HOST_A}, {HOST_B}): "
        "ask the user which"
    ]
    [entry] = answer["user_provided"]["goals"]
    assert entry["found"] is True
    assert entry["candidates"] == [
        {
            "host": HOST_A,
            "user_context": "field_lab/qa_member",
            "key": f"{HOST_A}/field_lab/{name}",
        },
        {
            "host": HOST_B,
            "user_context": "field_lab/lab_b",
            "key": f"{HOST_B}/field_lab/{name}",
        },
    ]


def test_a_goal_on_one_server_only_is_matched(home, table, sessions, run_dir):
    name = TITLED["artifact"]["name"]
    answer = provided(
        home,
        table,
        sessions,
        run_dir,
        {"goals": [{"community": "field_lab", "goal": name}]},
    )
    assert answer["problems"] == []
    assert answer["user_provided"]["goals"] == [
        {"community": "field_lab", "goal": name, "found": True}
    ]


def test_a_community_on_one_server_is_matched_ignoring_case(
    home, table, sessions, run_dir
):
    answer = provided(home, table, sessions, run_dir, {"communities": ["Other_Lab"]})
    assert answer["problems"] == []
    [entry] = answer["user_provided"]["communities"]
    assert entry["eligible"] is True and entry["user_context"] == "other_lab/reader"
    assert [i["goal"] for i in entry["goals"]] == [UNTITLED_GOAL["artifact"]["name"]]


def test_a_community_on_no_server_is_not_live(home, table, sessions, run_dir):
    answer = provided(home, table, sessions, run_dir, {"communities": ["nowhere"]})
    assert answer["problems"] == [
        "nowhere is not a live community where this machine holds a session with read "
        "access"
    ]
    assert answer["user_provided"]["communities"] == [
        {"community": "nowhere", "eligible": False}
    ]


# ── graph: the run's input set from its read call sites ──────────────────────────────────
def record_doc(name, type_, **header):
    return {
        "artifact": {
            "name": name,
            "type": type_,
            "created": "2026-11-01T00:00:00+00:00",
            **header,
        },
        "objects": [],
        "relationships": [],
    }


SURVEY = "qa_member_principal_soil_drought_survey_goal_v1"
SAMPLES = "qa_member_principal_soil_drought_samples_goal_v1"
READER_GOAL = "reader_principal_soil_other_goal_v1"


def field_lab_record():
    """field_lab: a survey goal (this skill's) owning a table that cites a paper; a samples goal
    (another skill's) owning its own table; a note no goal owns."""
    return [
        record_doc(
            SURVEY, "ResearchGoal", skill=SKILL, mode="survey", short_name="survey"
        ),
        record_doc(
            SAMPLES,
            "ResearchGoal",
            skill="another-skill",
            mode="collect",
            short_name="samples",
        ),
        record_doc("qa_member_paper_v1", "ScientificPublication", authors=["x"]),
        record_doc(
            "qa_member_survey_table_v1",
            "Data",
            serves_goals=[f"@{SURVEY}"],
            inputs=["@qa_member_paper_v1"],
        ),
        record_doc("qa_member_samples_table_v1", "Data", serves_goals=[f"@{SAMPLES}"]),
        record_doc("qa_member_loose_note_v1", "Data"),
    ]


def other_lab_record():
    return [
        record_doc(
            READER_GOAL, "ResearchGoal", skill=SKILL, mode="survey", short_name="other"
        ),
        record_doc("reader_other_table_v1", "Data", serves_goals=[f"@{READER_GOAL}"]),
    ]


class Syncing(Symposium):
    """Also stands in for `/symposium sync`: it writes each community's record copy into the
    session's `record/`, and records which sessions it synced."""

    def __init__(self, sessions, records, failing_sync=(), **kw):
        super().__init__(**kw)
        self.sessions_ = sessions
        self.records = records
        self.failing_sync = set(failing_sync)
        self.synced = []

    def __call__(self, argv):
        if argv[:1] != ["sync"]:
            return super().__call__(argv)
        context = argv[argv.index("--user-context") + 1]
        self.synced.append(context)
        if context in self.failing_sync:
            return 1, {"error": "the data server did not answer"}
        session, _ = self.sessions_.selected(["--user-context", context])
        record = session.directory / "record"
        record.mkdir(parents=True, exist_ok=True)
        for d in self.records[context]:
            (record / f"{d['artifact']['name']}.json").write_text(json.dumps(d))
        return 0, {"synced": context}


def graphed(
    home,
    table,
    sessions,
    run_dir,
    saved,
    call_sites=("review.sources",),
    more=(),
    symposium=None,
):
    """Save each (call site, request, response), capture each, then run graph."""
    symposium = symposium or Syncing(
        sessions,
        {
            "field_lab/qa_member": field_lab_record(),
            "other_lab/reader": other_lab_record(),
        },
    )
    for call_site, request, response in saved:
        save(run_dir, call_site, "request", request)
        code, answer = chooser(
            ["capture", "--skill", SKILL, "--call-site", call_site],
            home,
            table,
            sessions,
            symposium,
        )
        assert code == 0, answer
        save(run_dir, call_site, "response", response)
    argv = ["graph", "--skill", SKILL]
    for c in call_sites:
        argv += ["--call-site", c]
    return chooser([*argv, *more], home, table, sessions, symposium), symposium


def answer_for(call_site, *communities):
    return {
        "call_site": call_site,
        "status": "captured",
        "communities": list(communities),
    }


def community(name, context, scope, goals=()):
    return {
        "community": name,
        "new": False,
        "user_context": context,
        "goals_scope": scope,
        "goals": [
            {"name": g, "title": "", "created": "2026-11-01T00:00:00+00:00"}
            for g in goals
        ],
    }


def test_graph_of_chosen_goals_is_their_graphs_and_nothing_else(
    home, table, sessions, run_dir
):
    (code, out), sym = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.sources",
                SOURCES,
                answer_for(
                    "review.sources",
                    community("field_lab", "field_lab/qa_member", "chosen", [SURVEY]),
                ),
            )
        ],
    )
    assert code == 0, out
    names = {a["name"] for a in out["artifacts"]}
    assert names == {SURVEY, "qa_member_survey_table_v1", "qa_member_paper_v1"}
    assert {a["key"] for a in out["artifacts"]} == {f"{HOST_A}/field_lab"}
    assert out["parts"] == [
        {
            "key": f"{HOST_A}/field_lab",
            "community": "field_lab",
            "user_context": "field_lab/qa_member",
            "goals_scope": "chosen",
            "goals": [SURVEY],
        }
    ]
    assert sym.synced == ["field_lab/qa_member"]


def test_graph_of_every_goal_uses_the_requests_filter(home, table, sessions, run_dir):
    (code, out), _ = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.sources",
                SOURCES,
                answer_for(
                    "review.sources",
                    community("field_lab", "field_lab/qa_member", "every"),
                ),
            )
        ],
    )
    assert code == 0, out
    # only the survey goal carries skill=example-skill and mode=survey
    assert out["parts"][0]["goals"] == [SURVEY]
    assert "qa_member_samples_table_v1" not in {a["name"] for a in out["artifacts"]}


def test_graph_of_a_community_captured_whole_is_everything_in_it(
    home, table, sessions, run_dir
):
    whole = {**SOURCES, "goals_per_community": "none"}
    whole.pop("goal_filter")
    (code, out), _ = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.sources",
                whole,
                answer_for(
                    "review.sources",
                    community("field_lab", "field_lab/qa_member", "none"),
                ),
            )
        ],
    )
    assert code == 0, out
    assert len(out["artifacts"]) == len(field_lab_record())
    assert out["parts"][0]["goals"] is None and out["parts"][0]["goals_scope"] == "none"


def test_graph_of_several_call_sites_is_one_set(home, table, sessions, run_dir):
    prior = {**SOURCES, "call_site": "review.prior"}
    (code, out), sym = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.sources",
                SOURCES,
                answer_for(
                    "review.sources",
                    community("field_lab", "field_lab/qa_member", "chosen", [SURVEY]),
                ),
            ),
            (
                "review.prior",
                prior,
                answer_for(
                    "review.prior",
                    community("field_lab", "field_lab/qa_member", "chosen", [SURVEY]),
                    community("other_lab", "other_lab/reader", "chosen", [READER_GOAL]),
                ),
            ),
        ],
        call_sites=("review.sources", "review.prior"),
    )
    assert code == 0, out
    pairs = [(a["community"], a["name"]) for a in out["artifacts"]]
    assert len(pairs) == len(set(pairs))
    assert ("other_lab", "reader_other_table_v1") in pairs
    assert [p["community"] for p in out["parts"]] == ["field_lab", "other_lab"]
    assert sorted(sym.synced) == ["field_lab/qa_member", "other_lab/reader"]


def graph_record(run_dir, call_site):
    path = run_dir / f"goal_chooser.{call_site}.graph.json"
    return json.loads(path.read_text()) if path.exists() else None


def test_graph_records_the_set_it_gave_for_its_call_site(
    home, table, sessions, run_dir
):
    (code, out), _ = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.sources",
                SOURCES,
                answer_for(
                    "review.sources",
                    community("field_lab", "field_lab/qa_member", "chosen", [SURVEY]),
                ),
            )
        ],
    )
    assert code == 0, out
    record = graph_record(run_dir, "review.sources")
    assert record["call_site"] == "review.sources"
    assert record["call_sites"] == ["review.sources"]
    assert record["artifacts"] == sorted({a["name"] for a in out["artifacts"]})
    assert record["parts"] == out["parts"] and record["type"] is None
    assert isinstance(record["ran_ns"], int) and record["ran_ns"] > 0


def test_graph_of_several_call_sites_records_each(home, table, sessions, run_dir):
    prior = {**SOURCES, "call_site": "review.prior"}
    (code, out), _ = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.sources",
                SOURCES,
                answer_for(
                    "review.sources",
                    community("field_lab", "field_lab/qa_member", "chosen", [SURVEY]),
                ),
            ),
            (
                "review.prior",
                prior,
                answer_for(
                    "review.prior",
                    community("other_lab", "other_lab/reader", "chosen", [READER_GOAL]),
                ),
            ),
        ],
        call_sites=("review.sources", "review.prior"),
    )
    assert code == 0, out
    for site in ("review.sources", "review.prior"):
        record = graph_record(run_dir, site)
        assert record["call_site"] == site
        assert record["call_sites"] == ["review.sources", "review.prior"]
        assert "reader_other_table_v1" in record["artifacts"]


def test_a_refused_graph_records_nothing(home, table, sessions, run_dir):
    saved = [
        (
            "review.sources",
            SOURCES,
            answer_for(
                "review.sources",
                community("field_lab", "field_lab/qa_member", "chosen", [SURVEY]),
            ),
        )
    ]
    failing = Syncing(sessions, {}, failing_sync=["field_lab/qa_member"])
    (code, _), _ = graphed(home, table, sessions, run_dir, saved, symposium=failing)
    assert code == 1 and graph_record(run_dir, "review.sources") is None
    output = {
        **SOURCES,
        "call_site": "review.output",
        "access": "publish",
        "communities": "exactly_one",
        "goals_per_community": "none",
    }
    output.pop("goal_filter")
    (code, _), _ = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.output",
                output,
                answer_for(
                    "review.output",
                    community("field_lab", "field_lab/qa_member", "none"),
                ),
            )
        ],
        call_sites=("review.output",),
    )
    assert code == 1 and graph_record(run_dir, "review.output") is None


def test_graph_refuses_a_publish_call_site(home, table, sessions, run_dir):
    output = {
        **SOURCES,
        "call_site": "review.output",
        "access": "publish",
        "communities": "exactly_one",
        "goals_per_community": "none",
    }
    output.pop("goal_filter")
    (code, out), _ = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.output",
                output,
                answer_for(
                    "review.output",
                    community("field_lab", "field_lab/qa_member", "none"),
                ),
            )
        ],
        call_sites=("review.output",),
    )
    assert code == 1 and "publish into" in out["error"]


def test_graph_refuses_an_uncaptured_or_invalid_response(
    home, table, sessions, run_dir
):
    save(run_dir, "review.sources", "request", SOURCES)
    code, out = chooser(
        ["graph", "--skill", SKILL, "--call-site", "review.sources"],
        home,
        table,
        sessions,
    )
    assert code == 1 and "no response" in out["error"]
    (code, out), _ = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.sources",
                SOURCES,
                {"call_site": "review.sources", "status": "done"},
            )
        ],
    )
    assert code == 1 and "invalid" in out["error"]
    code, out = chooser(["graph", "--skill", SKILL], home, table, sessions)
    assert code == 1 and "--call-site" in out["error"]


def test_graph_reports_a_failed_sync_and_a_goal_not_in_the_copy(
    home, table, sessions, run_dir
):
    saved = [
        (
            "review.sources",
            SOURCES,
            answer_for(
                "review.sources",
                community("field_lab", "field_lab/qa_member", "chosen", [SURVEY]),
            ),
        )
    ]
    failing = Syncing(sessions, {}, failing_sync=["field_lab/qa_member"])
    (code, out), _ = graphed(home, table, sessions, run_dir, saved, symposium=failing)
    assert code == 1 and "sync of field_lab/qa_member failed" in out["error"]
    stale = Syncing(sessions, {"field_lab/qa_member": other_lab_record()})
    (code, out), _ = graphed(home, table, sessions, run_dir, saved, symposium=stale)
    assert code == 1 and SURVEY in out["error"]


def test_graph_with_type_keeps_one_type(home, table, sessions, run_dir):
    (code, out), _ = graphed(
        home,
        table,
        sessions,
        run_dir,
        [
            (
                "review.sources",
                SOURCES,
                answer_for(
                    "review.sources",
                    community("field_lab", "field_lab/qa_member", "chosen", [SURVEY]),
                ),
            )
        ],
        more=("--type", "Data"),
    )
    assert code == 0, out
    assert {a["type"] for a in out["artifacts"]} == {"Data", "ResearchGoal"}


# ── zero or more goals per community: the communities first, then each one's goals ──────
ZERO_OR_MORE = {**ANY_SKILL, "goals_per_community": "zero_or_more"}
FIELD, OTHER = f"{HOST_A}/field_lab", f"{HOST_A}/other_lab"


def zero_or_more_offer(home, table, sessions, run_dir, request=None):
    """field_lab holds two goals; other_lab is live and holds none."""
    symposium = Symposium(
        served={"field_lab/qa_member": [TITLED, UNTITLED_GOAL], "other_lab/reader": []}
    )
    answer, _ = offer(
        home, table, sessions, run_dir, request or ZERO_OR_MORE, symposium
    )
    return answer


def record(run_dir):
    return json.loads((run_dir / "goal_chooser.review.goals.capture.json").read_text())


def paged(home, table, sessions, *more):
    return chooser(
        ["page", "--skill", SKILL, "--call-site", "review.goals", *more],
        home,
        table,
        sessions,
    )


def test_zero_or_more_offers_every_live_community_first_and_keeps_the_pairs(
    home, table, sessions, run_dir
):
    answer = zero_or_more_offer(home, table, sessions, run_dir)
    assert answer["page"]["display"] == f"- `{FIELD}`\n- `{OTHER}`\n"
    saved = record(run_dir)
    assert [c["key"] for c in saved["communities"]] == [FIELD, OTHER]
    assert [i["goal"] for i in saved["items"]] == [
        TITLED["artifact"]["name"],
        UNTITLED_GOAL["artifact"]["name"],
    ]
    code, again = paged(home, table, sessions, "--at", FIELD)
    assert code == 0 and again == answer["page"]


def test_other_requests_record_no_community_list(home, table, sessions, run_dir):
    zero_or_more_offer(home, table, sessions, run_dir, ANY_SKILL)
    assert "communities" not in record(run_dir)


def test_page_community_lists_one_communitys_goals_or_says_it_holds_none(
    home, table, sessions, run_dir
):
    zero_or_more_offer(home, table, sessions, run_dir)
    code, field = paged(home, table, sessions, "--community", FIELD)
    assert code == 0, field
    assert field == page(record(run_dir)["items"])
    assert {i["community"] for i in field["items"]} == {"field_lab"}
    code, other = paged(home, table, sessions, "--community", OTHER)
    assert code == 0, other
    assert other["items"] == [] and other["next"] is None and other["prev"] is None
    assert other["display"] == (
        f"No goal in `{OTHER}` carries any properties (every research goal).\n"
    )


def test_page_community_refuses_an_unknown_community_and_another_kind_of_request(
    home, table, sessions, run_dir
):
    zero_or_more_offer(home, table, sessions, run_dir)
    code, answer = paged(home, table, sessions, "--community", f"{HOST_A}/nowhere")
    assert code == 1 and "no community keyed" in answer["error"]
    zero_or_more_offer(home, table, sessions, run_dir, ANY_SKILL)
    code, answer = paged(home, table, sessions, "--community", FIELD)
    assert code == 1 and "page --community is for a request" in answer["error"]


def test_a_community_named_with_no_matching_goal_is_found_where_zero_or_more(
    home, table, sessions, run_dir
):
    named = {**ZERO_OR_MORE, "user_provided": {"communities": ["other_lab"]}}
    answer = zero_or_more_offer(home, table, sessions, run_dir, named)
    assert answer["problems"] == []
    [entry] = answer["user_provided"]["communities"]
    assert entry["eligible"] and entry["user_context"] == "other_lab/reader"
    assert entry["goals"] == []


def test_a_zero_or_more_response_takes_goals_chosen_and_a_community_with_none(
    home, table, sessions, run_dir
):
    zero_or_more_offer(home, table, sessions, run_dir)
    _, field = paged(home, table, sessions, "--community", FIELD)
    pair = field["items"][0]
    written = {
        "call_site": "review.goals",
        "status": "captured",
        "communities": [
            {
                "community": "field_lab",
                "user_context": pair["user_context"],
                "new": False,
                "goals_scope": "chosen",
                "goals": [
                    {
                        "name": pair["goal"],
                        "title": pair["title"],
                        "created": pair["created"],
                    }
                ],
            },
            {
                "community": "other_lab",
                "user_context": "other_lab/reader",
                "new": False,
                "goals_scope": "every",
                "goals": [],
            },
        ],
    }
    save(run_dir, "review.goals", "response", written)
    code, read = chooser(
        ["response", "--skill", SKILL, "--call-site", "review.goals"],
        home,
        table,
        sessions,
    )
    assert code == 0 and read == written


# ── keys that cannot be opened ───────────────────────────────────────────────────────────
KEY_REASONS = ["retry_unlock", "no_valid_passphrase"]


def test_capture_names_each_unusable_key_once_and_offers_the_rest(
    home, table, sessions, run_dir
):
    class Locked(Symposium):
        def __call__(self, argv):
            code, answer = super().__call__(argv)
            told = {
                "handle": "h",
                "key_error": "no_valid_passphrase",
                "error": "The key for h is shut.",
            }
            keys = [{"community": c, **told} for c in ("one", "two")]
            return code, {**answer, "unusable_keys": keys}

    save(run_dir, "review.sources", "request", SOURCES)
    argv = ["capture", "--skill", SKILL, "--call-site", "review.sources"]
    _, usual = chooser(argv, home, table, sessions)
    code, answer = chooser(argv, home, table, sessions, Locked())
    assert code == 0 and answer["page"] == usual["page"] and usual["page"]["items"]
    assert answer["problems"] == [*usual["problems"], "The key for h is shut."]


@pytest.mark.parametrize("reason", KEY_REASONS)
@pytest.mark.parametrize("text", [False, True])
def test_run_symposium_stops_the_caller_on_an_unusable_key(
    tmp_path, monkeypatch, reason, text
):
    (tmp_path / "scripts").mkdir()
    said = (
        f"session: lab/h\n! The key is shut.\n  key_error: {reason}\n"
        if text
        else json.dumps(
            {"error": "The key is shut.", "key_error": reason, "session": "s"}
        )
    )
    (tmp_path / "scripts" / "main.py").write_text(
        f"import sys\nprint({said!r})\nsys.exit(int(sys.argv[1]))\n"
    )
    monkeypatch.setattr(goal_chooser, "SKILL", tmp_path)
    assert (
        goal_chooser.run_symposium(["1"])[0] == 1
    )  # any other failure is the caller's
    with pytest.raises(RunError) as raised:
        goal_chooser.run_symposium(["4"])
    assert raised.value.report == {"error": "The key is shut.", "key_error": reason}
    assert raised.value.exit_code == 4


def key_file(home, url, community, handle, first_line):
    server = f"srv-{url}".replace(":", "_").replace("/", "_")
    folder = home / ".symposium" / "keys" / server / community
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{handle}.ed25519.pem").write_text(first_line + "\n")


def test_the_first_locked_key_ends_the_capture_before_another_server_is_read(
    home, table, sessions, run_dir
):
    """Two servers and an encrypted key: one call, one message, and no capture."""
    two_servers(home)
    key_file(
        home, URL_A, "field_lab", "qa_member", "-----BEGIN ENCRYPTED PRIVATE KEY-----"
    )
    calls = []

    def shut(argv):
        calls.append(argv)
        time.sleep(
            0.2
        )  # long enough for a server read at the same time to be called too
        raise RunError({"error": "The key is shut.", "key_error": "retry_unlock"})

    save(run_dir, "review.sources", "request", SOURCES)
    argv = ["capture", "--skill", SKILL, "--call-site", "review.sources"]
    code, answer = chooser(argv, home, table, sessions, shut)
    assert code == 4 and len(calls) == 1
    assert answer == {"error": "The key is shut.", "key_error": "retry_unlock"}
    assert not (run_dir / "goal_chooser.review.sources.capture.json").exists()
