"""`/symposium goal-supersede` (reference/GOAL_GRAPH.md, "Superseding a goal"): the next version
of a goal built from its latest version, revised or withdrawn, validated, and submitted with
Symposium's `publish` as `<community>/<h>`; and each refusal. On a temporary `~/.symposium/`, a
record copy built here, and a stand-in for the /symposium commands it runs (sync, access,
publish)."""

import json
import shutil
import sys

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))
sys.path.insert(0, str(REPO / "tools"))

from agent_process import AgentProcess, Process  # noqa: E402
from goal_supersede import command  # noqa: E402
from runs import RunError  # noqa: E402
from sessions import Sessions  # noqa: E402
from symposium_rules.validate import passed, validate  # noqa: E402

COMMUNITY = "field_lab"
G1 = "qa_member_principal_soil_drought_goal_v1"
G2 = "qa_member_principal_soil_drought_goal_v2"
SKILL_DOC = (REPO / "skills" / "symposium" / "SKILL.md").read_text()


class Table:
    def __init__(self):
        self.rows = {
            1: Process(1, 0, "boot", "init"),
            200: Process(200, 1, "a1", "agent"),
            300: Process(300, 200, "s1", "zsh"),
        }

    def get(self, pid):
        return self.rows.get(pid)


def art(name, type_, created, **header):
    return {
        "artifact": {
            "name": name,
            "type": type_,
            "specification_version": "1.0",
            "created": created,
            "groundable": False,
            **header,
        },
        "objects": [],
        "relationships": [],
    }


def goal(name, created, **header):
    base = {
        "published_by": "@qa_member",
        "authors": ["qa_member"],
        "title": "How drought shapes soil microbes",
        "text": "Does drought change soil microbes?",
        "description": "The scope.",
        "skill": "example-skill",
        "mode": "survey",
        "short_name": "soil_drought",
    }
    return art(name, "ResearchGoal", created, **{**base, **header})


class Symposium:
    """Stands in for sync, access and publish; `refuse` makes publish refuse."""

    def __init__(self):
        self.calls = []
        self.published = []
        self.refuse = False

    def __call__(self, argv):
        self.calls.append(argv)
        if argv[0] == "publish":
            if self.refuse:
                return 1, "REFUSED: name taken"
            self.published.append(json.loads(open(argv[-1]).read()))
            return 0, f"session: {argv[2]}\n  submitted\n"
        return 0, {}


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


def make_sessions(home, members):
    root = home / ".symposium"
    for handle, grants in members:
        directory = root / "member" / COMMUNITY / handle
        (directory / ".symposium").mkdir(parents=True)
        (directory / "record").mkdir()
        (directory / ".symposium" / "context.json").write_text(
            json.dumps(
                {
                    "community": COMMUNITY,
                    "handle": handle,
                    "home": COMMUNITY,
                    "access": {"roles": [], "context": {"grants": grants}},
                }
            )
        )
    return Sessions(root, home, AgentProcess(Table(), windows=False, start=300))


@pytest.fixture
def sessions(home):
    return make_sessions(
        home,
        [
            ("qa_member", {"publish": None, "read": ["*"]}),
            ("qa_other", {"publish": None, "read": ["*"]}),
            ("qa_reader", {"read": ["*"]}),
        ],
    )


def record_of(home, docs, handles=("qa_member", "qa_other", "qa_reader")):
    for handle in handles:
        record = home / ".symposium" / "member" / COMMUNITY / handle / "record"
        for d in docs:
            (record / f"{d['artifact']['name']}.json").write_text(json.dumps(d))
    return docs


@pytest.fixture
def symposium():
    return Symposium()


def run(sessions, symposium, *argv):
    return command(list(argv), sessions=sessions, symposium=symposium)


def base_record(home):
    return record_of(
        home,
        [
            goal(G1, "2026-01-01T00:00:01+00:00"),
            goal(
                G2,
                "2026-01-01T00:00:02+00:00",
                title="How drought shapes soil microbes, over time",
                supersedes=[f"@{G1}"],
                supersedes_rationale="Adds the time course.",
            ),
            art(
                "qa_member_importer_soil_drought_input_v1",
                "Data",
                "2026-01-01T00:00:03+00:00",
                published_by="@qa_member",
                serves_goals=[f"@{G1}"],
            ),
        ],
    )


def test_revising_builds_the_next_version_from_the_latest(
    home, sessions, symposium, tmp_path
):
    docs = base_record(home)
    revision = tmp_path / "new.json"
    revision.write_text(
        json.dumps({"text": "Does drought change soil microbes over a year?"})
    )
    code, answer = run(
        sessions,
        symposium,
        "--goal",
        G1,
        "--reason",
        "Names the year.",
        "--publisher-handle",
        "qa_other",
        "--goal-file",
        str(revision),
    )
    assert code == 0, answer
    assert answer["goal"] == G2 and answer["withdrawn"] is False
    assert answer["superseding"] == "qa_other_principal_soil_drought_goal_v3"
    new = symposium.published[0]["artifact"]
    latest = docs[1]["artifact"]
    carried = {
        k: v
        for k, v in latest.items()
        if k
        not in (
            "name",
            "created",
            "published_by",
            "authors",
            "supersedes",
            "supersedes_rationale",
            "text",
        )
    }
    assert {k: new[k] for k in carried} == carried
    assert new["text"] == "Does drought change soil microbes over a year?"
    assert (
        new["supersedes"] == [f"@{G2}"]
        and new["supersedes_rationale"] == "Names the year."
    )
    assert new["authors"] == ["qa_other"] and new["published_by"] == "@qa_other"
    publish = next(c for c in symposium.calls if c[0] == "publish")
    assert publish[1:5] == [
        "--user-context",
        f"{COMMUNITY}/qa_other",
        "--role",
        "principal",
    ]
    candidate = {
        **symposium.published[0],
        "artifact": {**new, "created": "2026-01-01T00:00:09+00:00"},
    }
    findings = validate(candidate, docs, {"qa_member", "qa_other"})
    assert passed(findings), findings


@pytest.mark.parametrize("two_servers", [False, True])
def test_a_goal_in_two_communities_is_superseded_in_the_one_named(
    home, sessions, symposium, two_servers
):
    """A cloned goal: the same name and publisher in two communities of one data server, or in
    one community name on two."""
    base_record(home)
    root = home / ".symposium" / "member"
    source = root / COMMUNITY / "qa_member"
    urls = [
        "http://hosta:8790",
        "http://hostb:8790" if two_servers else "http://hosta:8790",
    ]
    copy = (
        root / COMMUNITY / "qa_member@hostb_8790"
        if two_servers
        else root / "copy_lab" / "qa_member"
    )
    shutil.copytree(source, copy)
    for folder, url in zip((source, copy), urls):
        path = folder / ".symposium" / "context.json"
        context = {**json.loads(path.read_text()), "data-server-url": url}
        context.update(server_id=url, community=COMMUNITY)
        if folder == copy and not two_servers:
            context.update(community="copy_lab", home="copy_lab")
        path.write_text(json.dumps(context))
    named = (
        [f"hosta:8790/{COMMUNITY}", f"hostb:8790/{COMMUNITY}"]
        if two_servers
        else ["copy_lab", COMMUNITY]
    )
    argv = ["--goal", G2, "--reason", "Done.", "--publisher-handle", "qa_member"]
    code, answer = run(sessions, symposium, *argv, "--withdraw")
    assert code == 1 and "pass it as --community" in answer["error"]
    assert answer["communities"] == named
    assert answer["user_contexts"] == [f"{c}/qa_member" for c in named]
    assert symposium.published == []
    for community in named:
        code, answer = run(
            sessions, symposium, *argv, "--withdraw", "--community", community
        )
        assert code == 0, answer
        publish = [c for c in symposium.calls if c[0] == "publish"][-1]
        assert publish[2] == f"{community}/qa_member"
    code, answer = run(
        sessions, symposium, *argv, "--withdraw", "--community", "nowhere"
    )
    assert code == 1 and "no session of qa_member in nowhere" in answer["error"]


def test_withdrawing_writes_the_marker_exactly(home, sessions, symposium):
    docs = base_record(home)
    code, answer = run(
        sessions,
        symposium,
        "--goal",
        G2,
        "--reason",
        "Answered elsewhere.",
        "--publisher-handle",
        "qa_member",
        "--withdraw",
    )
    assert code == 0, answer
    new = symposium.published[0]["artifact"]
    assert answer["withdrawn"] is True
    assert new["supersedes_rationale"] == "Withdrawn by @qa_member: Answered elsewhere."
    assert {k: new[k] for k in ("text", "title", "description", "skill", "mode")} == {
        k: docs[1]["artifact"][k]
        for k in ("text", "title", "description", "skill", "mode")
    }
    assert new["name"] == "qa_member_principal_soil_drought_goal_v3"


@pytest.mark.parametrize(
    "argv, error",
    [
        (
            [
                "--goal",
                "missing_goal_v1",
                "--reason",
                "r",
                "--publisher-handle",
                "qa_member",
                "--withdraw",
            ],
            "no goal named missing_goal_v1",
        ),
        (
            [
                "--goal",
                "qa_member_importer_soil_drought_input_v1",
                "--reason",
                "r",
                "--publisher-handle",
                "qa_member",
                "--withdraw",
            ],
            "not a ResearchGoal",
        ),
        (
            ["--goal", G1, "--reason", "r", "--publisher-handle", "qa_member"],
            "exactly one of",
        ),
        (
            [
                "--goal",
                G1,
                "--reason",
                "r",
                "--publisher-handle",
                "qa_member",
                "--withdraw",
                "--goal-file",
                "x.json",
            ],
            "exactly one of",
        ),
        (["--goal", G1, "--publisher-handle", "qa_member", "--withdraw"], "--reason"),
        (
            [
                "--goal",
                G1,
                "--reason",
                "r",
                "--publisher-handle",
                "qa_reader",
                "--withdraw",
            ],
            "does not hold the `publish` grant",
        ),
        (
            [
                "--goal",
                G1,
                "--reason",
                "r",
                "--publisher-handle",
                "nobody",
                "--withdraw",
            ],
            "no session of nobody",
        ),
        (
            [
                "--goal",
                G1,
                "--reason",
                "r",
                "--publisher-handle",
                "qa_member",
                "--goal-file",
                "/nonexistent.json",
            ],
            "not readable",
        ),
        (
            [
                "--goal",
                G1,
                "--reason",
                "r",
                "--publisher-handle",
                "qa_member",
                "--withdraw",
                "--force",
            ],
            "takes no --force",
        ),
    ],
)
def test_refusals(home, sessions, symposium, argv, error):
    base_record(home)
    code, answer = run(sessions, symposium, *argv)
    assert code == 1 and error in answer["error"], answer
    assert symposium.published == []


@pytest.mark.parametrize(
    "content, error", [({}, "at least one"), ({"skill": "x"}, "not ['skill']")]
)
def test_a_goal_file_empty_or_holding_another_key_is_refused(
    home, sessions, symposium, tmp_path, content, error
):
    base_record(home)
    revision = tmp_path / "new.json"
    revision.write_text(json.dumps(content))
    code, answer = run(
        sessions,
        symposium,
        "--goal",
        G1,
        "--reason",
        "r",
        "--publisher-handle",
        "qa_member",
        "--goal-file",
        str(revision),
    )
    assert code == 1 and error in answer["error"], answer


def test_a_withdrawn_goal_is_refused(home, sessions, symposium):
    base_record(home)
    record_of(
        home,
        [
            goal(
                "qa_member_principal_soil_drought_goal_v3",
                "2026-01-01T00:00:05+00:00",
                supersedes=[f"@{G2}"],
                supersedes_rationale="Withdrawn by @qa_member: done",
            )
        ],
    )
    code, answer = run(
        sessions,
        symposium,
        "--goal",
        G1,
        "--reason",
        "r",
        "--publisher-handle",
        "qa_member",
        "--withdraw",
    )
    assert code == 1 and "withdrawal is final" in answer["error"]


def test_several_latest_versions_are_refused_and_named(home, sessions, symposium):
    base_record(home)
    record_of(
        home,
        [
            goal(
                "qa_member_principal_soil_drought_goal_v2b",
                "2026-01-01T00:00:06+00:00",
                supersedes=[f"@{G1}"],
                supersedes_rationale="Another branch.",
            )
        ],
    )
    code, answer = run(
        sessions,
        symposium,
        "--goal",
        G1,
        "--reason",
        "r",
        "--publisher-handle",
        "qa_member",
        "--withdraw",
    )
    assert code == 1 and "several latest versions" in answer["error"]
    assert sorted(answer["latest"]) == [G2, "qa_member_principal_soil_drought_goal_v2b"]


def test_a_refusal_from_publish_is_passed_through(home, sessions, symposium):
    base_record(home)
    symposium.refuse = True
    code, answer = run(
        sessions,
        symposium,
        "--goal",
        G1,
        "--reason",
        "r",
        "--publisher-handle",
        "qa_member",
        "--withdraw",
    )
    assert code == 1 and answer["publish_output"] == "REFUSED: name taken"


def test_a_goal_not_named_by_the_goal_naming_rule_is_refused(home, sessions, symposium):
    """goal-supersede reads the short name from the latest version's name: a goal named any other
    way is refused, and GOAL_GRAPH.md says so and how its next version is published instead."""
    record_of(home, [goal("qa_member_my_own_goal_v1", "2026-01-01T00:00:01+00:00")])
    code, answer = run(
        sessions,
        symposium,
        "--goal",
        "qa_member_my_own_goal_v1",
        "--reason",
        "r",
        "--publisher-handle",
        "qa_member",
        "--withdraw",
    )
    assert code == 1 and "<handle>_principal_<short name>_goal_v<N>" in answer["error"]
    doc = " ".join(
        (REPO / "skills/symposium/reference/GOAL_GRAPH.md").read_text().split()
    )
    assert "it supersedes only a goal whose latest version is named" in doc
    assert "its next version is published by hand with `publish`" in doc


def test_skill_md_routes_revising_and_withdrawing_a_goal():
    assert "Revise or supersede a research goal" in SKILL_DOC
    assert "Withdraw, retire, stop, delete or remove a research goal" in SKILL_DOC
    assert "goal-supersede" in SKILL_DOC
    graph_doc = REPO / "skills" / "symposium" / "reference" / "GOAL_GRAPH.md"
    assert "[--community <c>]" in SKILL_DOC
    assert "[--community <c>]" in graph_doc.read_text()
    assert "[--community <c>]" in command([])[1]["usage"]


@pytest.mark.parametrize("reason", ["retry_unlock", "no_valid_passphrase"])
def test_a_key_that_cannot_be_opened_stops_it_at_that_call(home, sessions, reason):
    base_record(home)
    report = {"error": "The key is shut.", "key_error": reason}
    calls = []

    def shut(argv):
        calls.append(argv)
        raise RunError(report)

    code, answer = run(
        sessions, shut, "--goal", G1, "--reason", "r", "--publisher-handle",
        "qa_member", "--withdraw",
    )  # fmt: skip
    assert code == 4 and answer == report and len(calls) == 1
