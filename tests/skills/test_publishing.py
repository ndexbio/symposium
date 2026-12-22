"""A run's publishing (`/symposium publishing …`, reference/PUBLISHING_RUNS.md): `start`'s checks
and its state; the steps `open_goal` -> `ready` -> `finished`; the goal accepted, rejected and
waited on; `publish`'s checks on each artifact; `finish`; the state against its schema at every
step; the document's tables against the commands. On a temporary home and `~/.symposium/`, an
injected process table and clock, a record copy built here, and a stand-in for the /symposium
commands `publishing` runs (access, sync, goals, publish, check-goal, data find, stat and get)."""

import contextlib
import io
import json
import re
import sys

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))
sys.path.insert(0, str(REPO / "tools"))

import goals  # noqa: E402
from agent_process import AgentProcess, Process  # noqa: E402
from goal_chooser import faults, load_schema  # noqa: E402
from publishing import FLAGS, REFERENCE, SCHEMA, WAIT_SECONDS, command  # noqa: E402
from runs import RunError, Runs  # noqa: E402
from sessions import Sessions  # noqa: E402

SKILL = "symposium-example"
COMMUNITY = "field_lab"
MEMBER = f"{COMMUNITY}/qa_member"
GOAL = "qa_member_principal_soil_drought_goal_v1"
STATE = load_schema(REFERENCE, SCHEMA)
DOC = (REFERENCE / "PUBLISHING_RUNS.md").read_text()


class Table:
    def __init__(self):
        self.rows = {
            1: Process(1, 0, "boot", "init"),
            200: Process(200, 1, "a1", "agent"),
            300: Process(300, 200, "s1", "zsh"),
        }

    def get(self, pid):
        return self.rows.get(pid)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def art(name, type_, **header):
    return {
        "artifact": {
            "name": name,
            "type": type_,
            "created": "2026-01-01T00:00:00+00:00",
            **header,
        },
        "objects": [],
        "relationships": [],
    }


class Symposium:
    """Stands in for the /symposium commands; the gate decides each goal as `decide` says
    ("accept", "reject" or "wait"), and every other artifact is accepted when submitted."""

    def __init__(self, record):
        self.record = record
        self.calls = []
        self.inbox = []
        self.texts = {}
        self.decide = "accept"
        self.check_ok = True
        self.stats = {}  # `data stat`: citation -> the version's metadata

    def accept(self, doc):
        name = doc["artifact"]["name"]
        (self.record / f"{name}.json").write_text(json.dumps(doc))

    def __call__(self, argv):
        self.calls.append(argv)
        flags = argv[1:]
        if argv[0] == "goals":
            where = [flags[i + 1] for i, f in enumerate(flags) if f == "--where"]
            found = []
            for path in sorted(self.record.glob("*.json")):
                h = json.loads(path.read_text()).get("artifact", {})
                if h.get("type") == "ResearchGoal" and all(
                    str(h.get(k)) == v for k, v in (w.split("=", 1) for w in where)
                ):
                    found.append({"name": h["name"]})
            return 0, {"goals": found, "count": len(found)}
        if argv[0] == "publish":
            doc = json.loads(open(argv[-1]).read())
            name = doc["artifact"]["name"]
            n = len(self.inbox)
            citation = f"cite-{n}"
            self.inbox.append(
                {
                    "name": f"{name}@2026-01-01T00:00:{n:02d}.000000Z",
                    "citation": citation,
                    "metadata": {"symposium_submission": True},
                }
            )
            decision = (
                self.decide if doc["artifact"]["type"] == "ResearchGoal" else "accept"
            )
            if decision == "accept":
                self.accept(doc)
            elif decision == "reject":
                self.inbox.append(
                    {
                        "name": f"qa_gate_REPLY_{name}",
                        "citation": f"{citation}-reply",
                        "metadata": {
                            "symposium_reply": True,
                            "symposium_submission_citation": citation,
                        },
                    }
                )
                self.texts[f"{citation}-reply"] = (
                    f"REJECTED\n\nin_reply_to: {name}\n\n- x: y"
                )
            return 0, f"session: {MEMBER}\n  {name}: submitted\n"
        if argv[0] == "data" and argv[1] == "find":
            contains = json.loads(flags[flags.index("--contains") + 1])
            items = [
                i
                for i in self.inbox
                if all(i["metadata"].get(k) == v for k, v in contains.items())
            ]
            return 0, {"items": items, "more": False}
        if argv[0] == "data" and argv[1] == "stat":
            found = self.stats.get(argv[2])
            return (0, found) if found else (1, {"error": f"no version {argv[2]}"})
        if argv[0] == "data" and argv[1] == "get":
            out = flags[flags.index("--out") + 1]
            text = self.texts[argv[2]]
            open(out, "w").write(json.dumps({"artifact": {"text": text}}))
            return 0, {}
        if argv[0] == "check-goal":
            goal = flags[flags.index("--goal") + 1]
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = goals.main(
                    ["check-goal", "--goal", goal, "--record", str(self.record)]
                )
            report = json.loads(out.getvalue())
            if not self.check_ok:
                report["ok"] = False
            return code, report
        return 0, {}


@pytest.fixture
def table():
    return Table()


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


@pytest.fixture
def sessions(home, table):
    root = home / ".symposium"
    for kind, community, handle, grants in (
        ("member", COMMUNITY, "qa_member", {"publish": None, "read": ["*"]}),
        ("member", COMMUNITY, "qa_reader", {"read": ["*"]}),
        ("admin", COMMUNITY, "qa_gate", {"gate": None, "read": ["*"]}),
        ("member", "other_library", "reader", {"read": ["*"]}),
    ):
        directory = root / kind / community / handle
        (directory / ".symposium").mkdir(parents=True)
        (directory / "record").mkdir()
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


@pytest.fixture
def run_dir(home, table):
    runs = Runs(SKILL, home, AgentProcess(table, windows=False, start=300))
    return home / ".symposium-example" / "runs" / runs.start("soil_drought")["run"]


@pytest.fixture
def symposium(home):
    return Symposium(
        home / ".symposium" / "member" / COMMUNITY / "qa_member" / "record"
    )


@pytest.fixture
def publishing(home, table, sessions, symposium, run_dir):
    clock = Clock()

    def call(*argv):
        code, answer = command(
            [argv[0], "--skill", SKILL, *argv[1:]],
            home,
            AgentProcess(table, windows=False, start=300),
            sessions,
            symposium,
            clock,
            clock.sleep,
        )
        state = run_dir / "publishing.json"
        if state.is_file():
            assert faults(json.loads(state.read_text()), STATE) == []
        return code, answer

    call.clock = clock
    return call


START = ("start", "--community", COMMUNITY, "--goal-name-property", "short_name")


def goal_file(tmp_path, name=GOAL, **header):
    header = {"skill": SKILL, "short_name": "soil_drought", **header}
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(art(name, "ResearchGoal", **header)))
    return str(path)


def artifact_file(tmp_path, name, **header):
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(art(name, "Data", **header)))
    return str(path)


def opened(publishing, tmp_path):
    """A run at `ready`, its goal accepted."""
    assert publishing(*START, "--gate-handle", "qa_gate")[0] == 0
    code, answer = publishing(
        "publish", "--publisher-handle", "qa_member", goal_file(tmp_path)
    )
    assert code == 0 and answer["decision"] == "accepted"
    return answer


# ── start ────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "flags, error",
    [
        ((), "exactly one of --gate-handle"),
        (("--gate-handle", "qa_gate", "--no-gate"), "exactly one of --gate-handle"),
        (("--gate-handle", "nobody"), "holds no session of nobody"),
        (("--gate-handle", "qa_member"), "does not hold the `gate` grant"),
    ],
)
def test_start_refuses_a_bad_gate_setting_and_writes_nothing(
    publishing, run_dir, flags, error
):
    code, answer = publishing(*START, *flags)
    assert code == 1 and error in answer["error"]
    assert not (run_dir / "publishing.json").exists()


def test_start_refuses_a_community_with_no_session_here(publishing, run_dir):
    code, answer = publishing(
        "start",
        "--community",
        "nowhere",
        "--goal-name-property",
        "short_name",
        "--no-gate",
    )
    assert code == 1
    assert answer["error"] == "no session is established for nowhere on this machine"
    assert not (run_dir / "publishing.json").exists()


def test_a_community_on_two_servers_is_named_with_its_host(
    home, publishing, sessions, symposium, run_dir, tmp_path
):
    """One community name on two data servers: `start` asks for the host, and every later
    command works in that server's sessions."""
    member = home / ".symposium" / "member" / COMMUNITY
    server_level = home / ".symposium" / "admin" / COMMUNITY
    urls = {"": "http://hosta:8790", "@hostb_8790": "http://hostb:8790"}
    for folder in (
        member / "qa_member",
        member / "qa_reader",
        server_level / "qa_gate",
    ):
        context = json.loads((folder / ".symposium" / "context.json").read_text())
        for suffix, url in urls.items():
            on = folder.with_name(folder.name + suffix) / ".symposium"
            on.mkdir(parents=True, exist_ok=True)
            (on / "context.json").write_text(
                json.dumps({**context, "data-server-url": url, "server_id": url})
            )
    code, answer = publishing(*START, "--gate-handle", "qa_gate")
    assert code == 1 and "pass it as --community <host>/<community>" in answer["error"]
    assert answer["communities"] == [
        f"hosta:8790/{COMMUNITY}",
        f"hostb:8790/{COMMUNITY}",
    ]
    assert not (run_dir / "publishing.json").exists()
    start = ("start", "--community", f"hostb:8790/{COMMUNITY}")
    start = (*start, "--goal-name-property", "short_name", "--gate-handle", "qa_gate")
    code, answer = publishing(*start)
    assert code == 0, answer
    assert answer["publishing"]["community"] == COMMUNITY
    assert answer["publishing"]["host"] == "hostb:8790"
    assert publishing(*start)[0] == 0  # again: the same run
    other = [a.replace("hostb", "hosta") for a in start]
    assert "a new run" in publishing(*other)[1]["error"].replace("\n", " ")
    symposium.decide = "wait"
    code, answer = publishing(
        "publish", "--publisher-handle", "qa_member", goal_file(tmp_path)
    )
    assert f"--user-context hostb:8790/{COMMUNITY}/qa_gate`" in answer["error"]
    used = {c[c.index("--user-context") + 1] for c in symposium.calls}
    assert used and all(u.startswith(f"hostb:8790/{COMMUNITY}/") for u in used), used


def test_start_refuses_a_taken_short_name(publishing, symposium, run_dir):
    symposium.accept(
        art(
            "other_principal_soil_drought_goal_v1",
            "ResearchGoal",
            short_name="soil_drought",
        )
    )
    code, answer = publishing(*START, "--no-gate")
    assert code == 1 and "is taken" in answer["error"]
    assert answer["goals"] == ["other_principal_soil_drought_goal_v1"]
    assert not (run_dir / "publishing.json").exists()
    code, answer = publishing(
        *START, "--no-gate", "--goal-short-name", "soil_drought_two"
    )
    assert code == 0
    assert answer["publishing"]["goal_short_name_default"] == "soil_drought_two"


def test_start_records_the_state_and_prints_it_again_unchanged(publishing, run_dir):
    code, answer = publishing(*START, "--gate-handle", "qa_gate")
    assert code == 0
    assert answer["publishing"] == {
        "skill": SKILL,
        "community": COMMUNITY,
        "goal_name_property": "short_name",
        "goal_short_name_default": "soil_drought",
        "gate_handle": "qa_gate",
        "gate_elsewhere": False,
        "finished": False,
        "active_step": "open_goal",
    }
    assert answer["active_step_description"].startswith(
        "Where `gate_elsewhere` is false"
    )
    assert json.loads((run_dir / "publishing.json").read_text()) == answer["publishing"]
    assert publishing(*START, "--gate-handle", "qa_gate") == (0, answer)
    code, refused = publishing(*START, "--no-gate")
    assert code == 1 and "a new run" in refused["error"]
    assert refused["active_step"] == "open_goal"


def test_without_a_state_publish_status_and_finish_say_to_start(publishing, tmp_path):
    for argv in (
        ("publish", "--publisher-handle", "qa_member", goal_file(tmp_path)),
        ("status",),
        ("finish", "--publisher-handle", "qa_member"),
    ):
        code, answer = publishing(*argv)
        assert code == 1 and "publishing start" in answer["error"]


# ── the steps ────────────────────────────────────────────────────────────────────────────
def test_open_goal_then_ready_then_finished(publishing, symposium, tmp_path):
    answer = opened(publishing, tmp_path)
    assert answer["publishing"]["published_goal_name"] == GOAL
    assert answer["publishing"]["active_step"] == "ready"
    assert ["publish", "--user-context", MEMBER] == symposium.calls[
        next(i for i, c in enumerate(symposium.calls) if c[0] == "publish")
    ][:3]
    code, answer = publishing(
        "publish",
        "--publisher-handle",
        "qa_member",
        "--role",
        "analyst",
        artifact_file(
            tmp_path,
            "qa_member_analyst_soil_drought_table_v1",
            serves_goals=[f"@{GOAL}"],
        ),
    )
    assert code == 0 and answer["decision"] == "submitted"
    assert "submitted" in answer["publish_output"]
    assert symposium.calls[-1][:5] == [
        "publish",
        "--user-context",
        MEMBER,
        "--role",
        "analyst",
    ]
    assert publishing("status")[1]["publishing"]["active_step"] == "ready"
    code, answer = publishing("finish", "--publisher-handle", "qa_member")
    assert code == 0
    assert answer["publishing"]["finished"] is True
    assert answer["publishing"]["active_step"] == "finished"
    assert "Stop the gate" in answer["active_step_description"]


def test_an_artifact_published_after_finish_reopens_the_run(publishing, tmp_path):
    opened(publishing, tmp_path)
    assert publishing("finish", "--publisher-handle", "qa_member")[0] == 0
    code, answer = publishing(
        "publish",
        "--publisher-handle",
        "qa_member",
        artifact_file(
            tmp_path,
            "qa_member_analyst_soil_drought_table_v1",
            serves_goals=[f"@{GOAL}"],
        ),
    )
    assert code == 0
    state = publishing("status")[1]["publishing"]
    assert state["active_step"] == "ready" and state["finished"] is False


# ── the files an artifact cites (SIZING.md, "Files") ─────────────────────────────────────
TABLE = "qa_member_analyst_soil_drought_data_table_v1"
OTHER = "qa_member_analyst_soil_drought_data_other_v1"


def citing(tmp_path, *contents, name=TABLE):
    """An artifact file whose Contents cite `contents`: (content name, location) pairs."""
    doc = art(name, "Data", serves_goals=[f"@{GOAL}"])
    doc["objects"] = [
        {
            "name": content,
            "type": "Content",
            "groundable": False,
            "description": "a file",
            "addressing_method": "The whole file.",
            "location": location,
            "access_method": f"/symposium data get {location}",
        }
        for content, location in contents
    ]
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(doc))
    return str(path)


def stored(symposium, n, name, community=COMMUNITY, collection="files"):
    """A file version the stand-in's `data stat` gives -> its citation."""
    citation = f"symposium-data:{n:08d}-0000-0000-0000-000000000000@v1"
    symposium.stats[citation] = {
        "citation": citation,
        "name": name,
        "community": community,
        "collection": collection,
    }
    return citation


def published(publishing, path):
    return publishing("publish", "--publisher-handle", "qa_member", path)


def test_a_file_stored_under_its_own_name_is_cited_with_or_without_an_extension(
    publishing, symposium, tmp_path
):
    opened(publishing, tmp_path)
    path = citing(
        tmp_path,
        ("results_download", stored(symposium, 1, f"{TABLE}.results_download.csv")),
        ("code_download", stored(symposium, 2, f"{TABLE}.code_download")),
    )
    code, answer = published(publishing, path)
    assert code == 0 and answer["decision"] == "submitted", answer
    assert sum(c[:2] == ["data", "stat"] for c in symposium.calls) == 2


@pytest.mark.parametrize(
    "stored_as",
    [f"{OTHER}.results_download.csv", f"{TABLE}.counts_download.csv", "results.csv"],
)
def test_a_file_stored_for_another_artifact_or_content_is_refused(
    publishing, symposium, tmp_path, stored_as
):
    opened(publishing, tmp_path)
    citation = stored(symposium, 1, stored_as)
    path = citing(tmp_path, ("results_download", citation))
    code, answer = published(publishing, path)
    assert (
        code == 1 and "a file stored for another artifact or Content" in answer["error"]
    )
    assert answer["content"] == "results_download"
    assert answer["stored_name"] == stored_as
    assert answer["required_name"] == f"{TABLE}.results_download"
    assert not any(c[0] == "publish" and path in c for c in symposium.calls)


def test_a_file_elsewhere_or_a_web_location_is_not_judged_here(
    publishing, symposium, tmp_path
):
    opened(publishing, tmp_path)
    path = citing(
        tmp_path,
        ("download", "https://example.org/paper.pdf"),
        ("a_download", stored(symposium, 1, "x.csv", collection="shared")),
        ("b_download", stored(symposium, 2, "y.csv", community="other_library")),
        ("c_download", "symposium-data:99999999-0000-0000-0000-000000000000@v1"),
    )
    code, answer = published(publishing, path)
    assert code == 0 and answer["decision"] == "submitted", answer
    stats = [c[2] for c in symposium.calls if c[:2] == ["data", "stat"]]
    assert "https://example.org/paper.pdf" not in stats and len(stats) == 3


def test_a_goal_with_no_decision_is_refused_then_waited_on_again(
    publishing, symposium, run_dir, tmp_path
):
    assert publishing(*START, "--gate-handle", "qa_gate")[0] == 0
    symposium.decide = "wait"
    before = json.loads((run_dir / "publishing.json").read_text())
    code, answer = publishing(
        "publish", "--publisher-handle", "qa_member", goal_file(tmp_path)
    )
    assert code == 1 and f"within {WAIT_SECONDS} seconds" in answer["error"]
    assert f"--user-context {COMMUNITY}/qa_gate" in answer["error"]
    assert json.loads((run_dir / "publishing.json").read_text()) == before
    submitted = [c for c in symposium.calls if c[0] == "publish"]
    # run again: nothing is resubmitted; the gate decides while it waits
    symposium.accept(json.loads(open(goal_file(tmp_path)).read()))
    code, answer = publishing(
        "publish", "--publisher-handle", "qa_member", goal_file(tmp_path)
    )
    assert code == 0 and answer["decision"] == "accepted"
    assert [c for c in symposium.calls if c[0] == "publish"] == submitted


def test_a_rejected_goal_prints_the_reply_and_stays_at_open_goal(
    publishing, symposium, tmp_path
):
    assert publishing(*START, "--gate-handle", "qa_gate")[0] == 0
    symposium.decide = "reject"
    code, answer = publishing(
        "publish", "--publisher-handle", "qa_member", goal_file(tmp_path)
    )
    assert code == 0 and answer["decision"] == "rejected"
    assert answer["reply"].startswith("REJECTED")
    assert answer["publishing"]["active_step"] == "open_goal"
    # the earlier reply is not taken for the next submission's
    symposium.decide = "accept"
    code, answer = publishing(
        "publish", "--publisher-handle", "qa_member", goal_file(tmp_path)
    )
    assert code == 0 and answer["decision"] == "accepted"
    assert len([c for c in symposium.calls if c[0] == "publish"]) == 2


# ── publish's checks ─────────────────────────────────────────────────────────────────────
def test_publish_refuses_out_of_step_and_a_second_goal(publishing, tmp_path):
    assert publishing(*START, "--no-gate")[0] == 0
    table = artifact_file(
        tmp_path, "qa_member_analyst_soil_drought_table_v1", serves_goals=[f"@{GOAL}"]
    )
    code, answer = publishing("publish", "--publisher-handle", "qa_member", table)
    assert code == 1 and "out of step" in answer["error"]
    assert (
        publishing("publish", "--publisher-handle", "qa_member", goal_file(tmp_path))[0]
        == 0
    )
    second = goal_file(tmp_path, "qa_member_principal_soil_drought_goal_v2")
    code, answer = publishing("publish", "--publisher-handle", "qa_member", second)
    assert code == 1 and "second ResearchGoal" in answer["error"]
    assert answer["active_step"] == "ready"


@pytest.mark.parametrize(
    "handle, name, header, error",
    [
        ("qa_reader", GOAL, {}, "does not hold the `publish` grant"),
        ("qa_member", "qa_member_principal_soil_drought_two_goal_v1", {}, None),
        (
            "qa_member",
            "qa_member_principal_xsoil_drought_goal_v1",
            {},
            "does not carry",
        ),
        ("qa_member", GOAL, {"skill": "other"}, "carries `skill`"),
        ("qa_member", GOAL, {"short_name": "other"}, "carries `skill`"),
    ],
)
def test_publish_checks_the_publisher_the_name_and_the_goal(
    publishing, tmp_path, handle, name, header, error
):
    assert publishing(*START, "--no-gate")[0] == 0
    code, answer = publishing(
        "publish", "--publisher-handle", handle, goal_file(tmp_path, name, **header)
    )
    if error is None:  # more words beside the short name keep it a whole token
        assert code == 0
    else:
        assert code == 1 and error in answer["error"]


def test_a_name_with_the_short_name_only_inside_another_token_is_refused(
    publishing, tmp_path
):
    assert publishing(*START, "--no-gate")[0] == 0
    code, answer = publishing(
        "publish",
        "--publisher-handle",
        "qa_member",
        goal_file(tmp_path, "qa_member_principal_soil_droughtx_goal_v1"),
    )
    assert code == 1 and "does not carry the short name soil_drought" in answer["error"]


def test_publish_refuses_an_artifact_breaking_the_one_goal_rule(
    publishing, symposium, tmp_path
):
    symposium.accept(
        art("other_principal_beta_goal_v1", "ResearchGoal", short_name="beta")
    )
    symposium.accept(
        art(
            "other_analyst_beta_table_v1",
            "Data",
            serves_goals=["@other_principal_beta_goal_v1"],
        )
    )
    opened(publishing, tmp_path)
    for header, key in (
        ({"serves_goals": ["@other_principal_beta_goal_v1"]}, "serves_other_goals_too"),
        (
            {"serves_goals": [f"@{GOAL}", "@other_principal_beta_goal_v1"]},
            "serves_other_goals_too",
        ),
        (
            {
                "serves_goals": [f"@{GOAL}"],
                "supersedes": ["@other_analyst_beta_table_v1"],
                "supersedes_rationale": "r",
            },
            "supersedes_another_goals_artifact",
        ),
    ):
        code, answer = publishing(
            "publish",
            "--publisher-handle",
            "qa_member",
            artifact_file(
                tmp_path, "qa_member_analyst_soil_drought_table_v2", **header
            ),
        )
        assert code == 1 and "one-goal rule" in answer["error"] and answer[key]


# ── finish ───────────────────────────────────────────────────────────────────────────────
def test_finish_refuses_before_ready_and_on_a_failing_check_goal(
    publishing, symposium, tmp_path
):
    assert publishing(*START, "--no-gate")[0] == 0
    code, answer = publishing("finish", "--publisher-handle", "qa_member")
    assert code == 1 and "finish follows ready" in answer["error"]
    assert (
        publishing("publish", "--publisher-handle", "qa_member", goal_file(tmp_path))[0]
        == 0
    )
    symposium.check_ok = False
    code, answer = publishing("finish", "--publisher-handle", "qa_member")
    assert code == 1 and answer["check_goal"]["ok"] is False
    assert publishing("status")[1]["publishing"]["active_step"] == "ready"


def test_start_refuses_a_short_name_a_revised_or_withdrawn_goal_carries(
    publishing, symposium, run_dir
):
    """The short-name check reads every version of every goal, so a short name stays taken
    by a goal revised or withdrawn."""
    symposium.accept(
        art(
            "other_principal_soil_drought_goal_v1",
            "ResearchGoal",
            short_name="soil_drought",
        )
    )
    symposium.accept(
        art(
            "other_principal_soil_drought_goal_v2",
            "ResearchGoal",
            short_name="soil_drought",
            supersedes=["@other_principal_soil_drought_goal_v1"],
            supersedes_rationale="Withdrawn by @other: answered elsewhere",
        )
    )
    code, answer = publishing(*START, "--no-gate")
    asked = [c for c in symposium.calls if c[0] == "goals"]
    assert code == 1 and "is taken" in answer["error"]
    assert asked and all("--versions" in c for c in asked)
    assert not (run_dir / "publishing.json").exists()


def test_the_one_goal_check_accepts_work_on_any_version_of_the_goal(
    publishing, symposium, tmp_path
):
    """After the run's goal is superseded by a _v2, work naming _v1 or _v2 serves the goal."""
    opened(publishing, tmp_path)
    symposium.accept(
        art(
            "qa_member_principal_soil_drought_goal_v2",
            "ResearchGoal",
            skill=SKILL,
            short_name="soil_drought",
            supersedes=[f"@{GOAL}"],
            supersedes_rationale="Clearer wording.",
        )
    )
    for n, served in ((3, GOAL), (4, "qa_member_principal_soil_drought_goal_v2")):
        code, answer = publishing(
            "publish",
            "--publisher-handle",
            "qa_member",
            artifact_file(
                tmp_path,
                f"qa_member_analyst_soil_drought_table_v{n}",
                serves_goals=[f"@{served}"],
            ),
        )
        assert code == 0 and answer["decision"] == "submitted", answer


def test_finish_names_a_withdrawal_of_the_runs_goal(publishing, symposium, tmp_path):
    """A run whose goal was withdrawn while it published carries on; `finish` names it."""
    opened(publishing, tmp_path)
    symposium.accept(
        art(
            "qa_member_principal_soil_drought_goal_v2",
            "ResearchGoal",
            skill=SKILL,
            short_name="soil_drought",
            published_by="@qa_member",
            supersedes=[f"@{GOAL}"],
            supersedes_rationale="Withdrawn by @qa_member: the question was answered elsewhere",
        )
    )
    code, answer = publishing("finish", "--publisher-handle", "qa_member")
    assert code == 0 and answer["publishing"]["finished"] is True
    assert answer["withdrawn"] == {
        "version": "qa_member_principal_soil_drought_goal_v2",
        "by": "qa_member",
        "reason": "the question was answered elsewhere",
    }


def test_finish_names_no_withdrawal_for_a_goal_still_open(publishing, tmp_path):
    opened(publishing, tmp_path)
    code, answer = publishing("finish", "--publisher-handle", "qa_member")
    assert code == 0 and "withdrawn" not in answer


# ── the document ─────────────────────────────────────────────────────────────────────────
def test_the_documents_tables_name_every_command_and_flag():
    commands = set(re.findall(r"^\| `publishing (\w+)", DOC, re.M))
    assert commands == set(FLAGS)
    documented = {
        (row[0], row[1]) for row in re.findall(r"^\| `(\w+)` \| `(--[\w-]+)", DOC, re.M)
    }
    accepted = {(c, f) for c, flags in FLAGS.items() for f in flags}
    assert documented == accepted
    assert "| every command | `--skill <skill>` |" in DOC


def test_an_unknown_flag_or_command_is_refused(publishing):
    code, answer = publishing("status", "--community", COMMUNITY)
    assert code == 1 and "takes no --community" in answer["error"]
    code, answer = command(["frobnicate"])
    assert code == 1 and "unknown publishing command" in answer["error"]


# ── a skill's own types, registered per run ──────────────────────────────────────────────
def role_types_file(tmp_path, mapping, name="role_types.json"):
    path = tmp_path / name
    path.write_text(json.dumps(mapping))
    return str(path)


def test_start_records_role_types_where_given_and_none_without(publishing, tmp_path):
    code, answer = publishing(
        *START,
        "--no-gate",
        "--role-types",
        role_types_file(tmp_path, {"hypothesize": ["SurveyPlan"]}),
    )
    assert code == 0
    assert answer["publishing"]["role_types"] == {"hypothesize": ["SurveyPlan"]}


def test_a_state_without_role_types_is_valid(publishing):
    code, answer = publishing(*START, "--no-gate")
    assert code == 0 and "role_types" not in answer["publishing"]
    assert faults(answer["publishing"], STATE) == []


@pytest.mark.parametrize(
    "mapping, error",
    [
        ({"hypothesize": ["Argument"]}, "the specification or this profile defines"),
        ({"principal": ["ResearchGoal"]}, "the specification or this profile defines"),
        ({"astrologer": ["SurveyPlan"]}, "no charter in tools/roles/"),
        ({"hypothesize": []}, "mapping a publishing role to the types"),
        ([], "mapping a publishing role to the types"),
    ],
)
def test_start_refuses_bad_role_types_and_writes_nothing(
    publishing, run_dir, tmp_path, mapping, error
):
    code, answer = publishing(
        *START, "--no-gate", "--role-types", role_types_file(tmp_path, mapping)
    )
    assert code == 1 and error in answer["error"]
    assert not (run_dir / "publishing.json").exists()


def test_start_again_refuses_a_changed_role_types_map(publishing, tmp_path):
    first = role_types_file(tmp_path, {"hypothesize": ["SurveyPlan"]})
    assert publishing(*START, "--no-gate", "--role-types", first)[0] == 0
    assert publishing(*START, "--no-gate", "--role-types", first)[0] == 0
    changed = role_types_file(tmp_path, {"hypothesize": ["Protocol"]}, "changed.json")
    for flags in (("--role-types", changed), ()):
        code, answer = publishing(*START, "--no-gate", *flags)
        assert code == 1 and "role types is a new run" in answer["error"]


def test_publish_passes_allow_types_for_that_role_alone(
    publishing, symposium, tmp_path
):
    mapping = role_types_file(tmp_path, {"hypothesize": ["SurveyPlan"]})
    assert (
        publishing(*START, "--gate-handle", "qa_gate", "--role-types", mapping)[0] == 0
    )
    goal = goal_file(tmp_path)
    code, answer = publishing(
        "publish", "--publisher-handle", "qa_member", "--role", "principal", goal
    )
    assert code == 0 and answer["decision"] == "accepted"
    for role, expected in (
        ("hypothesize", ["--allow-types", "SurveyPlan"]),
        ("analyst", []),
    ):
        path = artifact_file(
            tmp_path,
            f"qa_member_{role}_soil_drought_survey_plan_v1",
            serves_goals=[f"@{GOAL}"],
        )
        code, answer = publishing(
            "publish", "--publisher-handle", "qa_member", "--role", role, path
        )
        assert code == 0, answer
        sent = symposium.calls[-1]
        assert sent[:5] == ["publish", "--user-context", MEMBER, "--role", role]
        assert sent[5:-1] == expected
    goal_publish = next(c for c in symposium.calls if c[0] == "publish")
    assert "--allow-types" not in goal_publish


def test_the_state_schema_refuses_an_empty_role_types_map_or_list():
    base = {
        "skill": SKILL,
        "community": COMMUNITY,
        "goal_name_property": "short_name",
        "goal_short_name_default": "soil_drought",
        "gate_handle": None,
        "gate_elsewhere": True,
        "finished": False,
        "active_step": "open_goal",
    }
    assert faults({**base, "role_types": {"hypothesize": ["SurveyPlan"]}}, STATE) == []
    assert any(
        "at least 1 fields" in f for f in faults({**base, "role_types": {}}, STATE)
    )
    assert any(
        "at least 1 items" in f
        for f in faults({**base, "role_types": {"hypothesize": []}}, STATE)
    )


@pytest.mark.parametrize("reason", ["retry_unlock", "no_valid_passphrase"])
def test_a_key_that_cannot_be_opened_stops_the_command_at_that_call(
    publishing, symposium, tmp_path, monkeypatch, reason
):
    opened(publishing, tmp_path)
    report = {"error": "The key is shut.", "key_error": reason}
    calls = []

    def shut(_self, argv):
        calls.append(argv)
        raise RunError(report)

    monkeypatch.setattr(type(symposium), "__call__", shut)
    code, answer = publishing(
        "publish", "--publisher-handle", "qa_member", artifact_file(tmp_path, TABLE)
    )
    assert code == 4 and answer == report and len(calls) == 1
