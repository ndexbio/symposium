"""Sizing what a run publishes (skills/symposium/scripts/sizing.py, reference/SIZING.md): the
size-classes file against its schema, with its optional limits; each class's limit, at the limit
and one byte over; the thin form; the summary; stored files reused or refused; and `publishing
start --size-classes`, `publishing publish` and `publishing size` on the stand-ins of
tests/skills/test_publishing.py, with `data find name` and `data put` added."""

import importlib.util
import json
import sys

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))
sys.path.insert(0, str(REPO / "tools"))

import sizing  # noqa: E402
from goal_chooser import faults, load_schema  # noqa: E402
from publishing import REFERENCE  # noqa: E402
from symposium_rules.validate import EMBED_REVIEW  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "publishing_suite", REPO / "tests" / "skills" / "test_publishing.py"
)
_pub = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_pub)
# the publishing suite's fixtures, reused here
table, home, sessions, run_dir = _pub.table, _pub.home, _pub.sessions, _pub.run_dir
publishing = _pub.publishing
START, GOAL, COMMUNITY, MEMBER = _pub.START, _pub.GOAL, _pub.COMMUNITY, _pub.MEMBER

SCHEMA = load_schema(REFERENCE, sizing.SCHEMA)
SHORT = "soil_drought"
NARRATIVE = sizing.NARRATIVE_LIMIT
PART = sizing.PART_LIMIT


# ── building blocks ──────────────────────────────────────────────────────────────────────
def classes_doc(rules=None, limits=None):
    doc = {
        "$schema": "symposium-size-classes/1",
        "skill": "symposium-example",
        "rules": rules
        or [
            {"topic": "report", "property": "text", "class": "narrative"},
            {"topic": "report", "property": "*", "class": "table"},
            {"topic": "data_*", "property": "*", "class": "table"},
            {"topic": "pointer_*", "property": "*", "class": "cited"},
            {"topic": "goal", "property": "*", "class": "other"},
            {"topic": "*", "property": "*", "class": "other"},
        ],
    }
    if limits is not None:
        doc["limits"] = limits
    return doc


def loaded(rules=None, limits=None, tmp_path=None):
    path = tmp_path / "size_classes.json"
    path.write_text(json.dumps(classes_doc(rules, limits)))
    return sizing.load(path, EMBED_REVIEW, REFERENCE)


def csv_of(nbytes):
    """A CSV of about `nbytes`: a header and rows of fixed width."""
    rows = ["row_id,value"]
    while len("\n".join(rows)) < nbytes:
        rows.append(f"r{len(rows):06d},{'x' * 20}")
    text = "\n".join(rows)
    return text[:nbytes] if len(text) > nbytes else text


def exactly(n, char="a"):
    """`n` bytes of words, so no unbroken run reads as base64."""
    return ((char * 7 + " ") * (n // 8 + 1))[:n]


def header(name, type_="Data", **props):
    return {
        "name": name,
        "type": type_,
        "created": None,
        "published_by": "@qa_member",
        "specification_version": "1.0",
        "serves_goals": [f"@{GOAL}"],
        **props,
    }


def data_doc(prop, value, name=f"qa_member_analyst_{SHORT}_data_scores_v1"):
    return {
        "artifact": header(name, "Data", title="Scores", **{prop: value}),
        "objects": [
            {
                "name": f"{prop}_csv",
                "type": "Content",
                "groundable": True,
                "description": f"the table {prop}",
                "addressing_method": "row=<row_id>&col=<column name>",
            }
        ],
        "relationships": [],
    }


def report_doc(text, summary="What we found, in brief.", **more):
    head = header(
        f"qa_member_scout_{SHORT}_report_v1",
        "NonGroundable",
        title="Report",
        text=text,
        **more,
    )
    if summary is not None:
        head["summary"] = summary
    return {
        "artifact": head,
        "objects": [
            {
                "name": "text_span",
                "type": "Content",
                "groundable": False,
                "description": "the report text",
                "addressing_method": "quote=<passage>",
            }
        ],
        "relationships": [],
    }


class Store:
    """Stands in for `data find name` and `data put` on the `files` collection."""

    def __init__(self):
        self.files = {}
        self.puts = []

    def lookup(self, name):
        return self.files.get(name)

    def store(self, path, name, metadata):
        import hashlib

        body = path.read_bytes()
        stat = {
            "citation": f"symposium-data:{len(self.files):08d}-0000-0000-0000-000000000000@v1",
            "sha256": hashlib.sha256(body).hexdigest(),
            "name": name,
            "metadata": metadata,
        }
        self.files[name] = stat
        self.puts.append(name)
        return stat


def sized(doc, classes, tmp_path, store=None):
    store = store or Store()
    out, moved = sizing.size(
        doc,
        classes,
        SHORT,
        EMBED_REVIEW,
        tmp_path,
        store.lookup,
        store.store,
        {"skill": "symposium-example", "goal": GOAL},
    )
    return out, moved, store


def names(doc):
    return {o["name"] for o in doc["objects"]}


# ── the schema ───────────────────────────────────────────────────────────────────────────
def test_a_complete_file_and_one_without_limits_pass_the_schema():
    assert faults(classes_doc(), SCHEMA) == []
    assert faults(classes_doc(limits={}), SCHEMA) == []
    assert (
        faults(classes_doc(limits={"NARRATIVE_LIMIT": 100, "PART_LIMIT": 200}), SCHEMA)
        == []
    )


@pytest.mark.parametrize(
    "change, fault",
    [
        (lambda d: d.pop("$schema"), "missing '$schema'"),
        (lambda d: d.pop("skill"), "missing 'skill'"),
        (lambda d: d.pop("rules"), "missing 'rules'"),
        (lambda d: d.update({"$schema": "symposium-size-classes/2"}), "should be"),
        (lambda d: d.update({"rules": []}), "at least 1 items"),
        (lambda d: d.update({"extra": 1}), "unknown field 'extra'"),
        (lambda d: d["rules"][0].update({"class": "huge"}), "should be one of"),
        (lambda d: d.update({"limits": {"OTHER_LIMIT": 5}}), "unknown field"),
        (lambda d: d.update({"limits": {"PART_LIMIT": "16"}}), "should be integer"),
        (lambda d: d.update({"limits": {"PART_LIMIT": 1.5}}), "should be integer"),
        (lambda d: d.update({"limits": {"PART_LIMIT": True}}), "should be integer"),
        (lambda d: d.update({"limits": {"NARRATIVE_LIMIT": 0}}), "at least 1"),
        (lambda d: d.update({"limits": {"NARRATIVE_LIMIT": -3}}), "at least 1"),
    ],
)
def test_the_schema_refuses_a_malformed_file(change, fault):
    doc = classes_doc()
    change(doc)
    assert any(fault in f for f in faults(doc, SCHEMA)), faults(doc, SCHEMA)


def test_load_refuses_a_limit_over_embed_review(tmp_path):
    with pytest.raises(sizing.Refused, match="over EMBED_REVIEW"):
        loaded(limits={"PART_LIMIT": EMBED_REVIEW + 1}, tmp_path=tmp_path)
    assert (
        loaded(limits={"PART_LIMIT": EMBED_REVIEW}, tmp_path=tmp_path)["limits"][
            "PART_LIMIT"
        ]["value"]
        == EMBED_REVIEW
    )


# ── the limits: defaults and overrides ───────────────────────────────────────────────────
@pytest.mark.parametrize(
    "limits, narrative, part",
    [
        (None, (NARRATIVE, "default"), (PART, "default")),
        ({}, (NARRATIVE, "default"), (PART, "default")),
        ({"NARRATIVE_LIMIT": 500, "PART_LIMIT": 900}, (500, "file"), (900, "file")),
        ({"NARRATIVE_LIMIT": 500}, (500, "file"), (PART, "default")),
        ({"PART_LIMIT": 900}, (NARRATIVE, "default"), (900, "file")),
    ],
)
def test_limits_resolve_to_the_file_or_the_default(tmp_path, limits, narrative, part):
    got = loaded(limits=limits, tmp_path=tmp_path)["limits"]
    assert (
        got["NARRATIVE_LIMIT"]["value"],
        got["NARRATIVE_LIMIT"]["source"],
    ) == narrative
    assert (got["PART_LIMIT"]["value"], got["PART_LIMIT"]["source"]) == part


@pytest.mark.parametrize(
    "limits",
    [
        None,
        {},
        {"NARRATIVE_LIMIT": 500, "PART_LIMIT": 900},
        {"NARRATIVE_LIMIT": 500},
        {"PART_LIMIT": 900},
    ],
)
def test_each_limit_holds_at_the_limit_and_moves_one_byte_over(tmp_path, limits):
    classes = loaded(limits=limits, tmp_path=tmp_path)
    narrative = classes["limits"]["NARRATIVE_LIMIT"]
    part = classes["limits"]["PART_LIMIT"]

    at = sizing.plan(
        report_doc(exactly(narrative["value"])), classes, SHORT, EMBED_REVIEW
    )
    assert at["moves"] == [] and at["summary"] == "drop"
    over = sizing.plan(
        report_doc(exactly(narrative["value"] + 1)), classes, SHORT, EMBED_REVIEW
    )
    assert [m["part"] for m in over["moves"]] == ["text"]
    assert over["moves"][0]["limit"] == "NARRATIVE_LIMIT"
    assert over["moves"][0]["limit_value"] == narrative["value"]
    assert over["moves"][0]["limit_source"] == narrative["source"]

    table_at = sizing.plan(
        data_doc("scores", csv_of(part["value"])), classes, SHORT, EMBED_REVIEW
    )
    assert table_at["moves"] == []
    table_over = sizing.plan(
        data_doc("scores", csv_of(part["value"] + 1)), classes, SHORT, EMBED_REVIEW
    )
    assert [m["part"] for m in table_over["moves"]] == ["scores"]
    assert table_over["moves"][0]["limit"] == "PART_LIMIT"
    assert table_over["moves"][0]["limit_value"] == part["value"]
    assert table_over["moves"][0]["limit_source"] == part["source"]


def test_one_override_leaves_the_other_limit_at_its_default(tmp_path):
    classes = loaded(limits={"NARRATIVE_LIMIT": 500}, tmp_path=tmp_path)
    # a table between the override and the default stays: PART_LIMIT kept its default
    assert (
        sizing.plan(data_doc("scores", csv_of(600)), classes, SHORT, EMBED_REVIEW)[
            "moves"
        ]
        == []
    )
    classes = loaded(limits={"PART_LIMIT": 900}, tmp_path=tmp_path)
    assert (
        sizing.plan(report_doc(exactly(1000)), classes, SHORT, EMBED_REVIEW)["moves"]
        == []
    )


# ── the classes ──────────────────────────────────────────────────────────────────────────
def test_within_limits_nothing_moves_and_nothing_is_stored(tmp_path):
    classes = loaded(tmp_path=tmp_path)
    doc = data_doc("scores", csv_of(100))
    out, moved, store = sized(doc, classes, tmp_path)
    assert moved == [] and store.puts == []
    assert out == doc


def test_a_narrative_moves_and_its_summary_becomes_text(tmp_path):
    classes = loaded(tmp_path=tmp_path)
    body = "# Report\n\n" + exactly(NARRATIVE + 10, "b")
    out, moved, store = sized(
        report_doc(body, summary="The short answer."), classes, tmp_path
    )
    assert out["artifact"]["text"] == "The short answer."
    assert "summary" not in out["artifact"]
    download = next(o for o in out["objects"] if o["name"] == "text_download")
    assert download["groundable"] is False
    assert download["location"] == moved[0]["citation"]
    assert download["sha256"] == store.files[moved[0]["file"]]["sha256"]
    assert "data get" in download["access_method"]
    assert "text_span" in names(out)  # it now addresses the summary
    assert moved[0]["file"] == f"qa_member_scout_{SHORT}_report_v1.text_download.md"
    assert (tmp_path / "upload" / moved[0]["file"]).read_text() == body
    assert store.files[moved[0]["file"]]["metadata"]["content"] == "text_download"


def test_a_short_narrative_keeps_its_text_and_drops_its_summary(tmp_path):
    out, moved, _ = sized(
        report_doc("Short body."), loaded(tmp_path=tmp_path), tmp_path
    )
    assert moved == [] and out["artifact"]["text"] == "Short body."
    assert "summary" not in out["artifact"]


@pytest.mark.parametrize("summary", [None, "", "   "])
def test_a_narrative_without_a_summary_is_refused(tmp_path, summary):
    with pytest.raises(sizing.Refused, match="carries a `summary`"):
        sized(
            report_doc("Short.", summary=summary), loaded(tmp_path=tmp_path), tmp_path
        )


def test_a_summary_over_the_narrative_limit_is_refused(tmp_path):
    classes = loaded(limits={"NARRATIVE_LIMIT": 50}, tmp_path=tmp_path)
    with pytest.raises(sizing.Refused, match="over NARRATIVE_LIMIT") as e:
        sized(report_doc("x" * 200, summary="s" * 51), classes, tmp_path)
    assert e.value.report["limit_source"] == "file"


def test_a_table_moves_and_its_csv_content_goes(tmp_path):
    table_text = csv_of(PART + 500)
    out, moved, _ = sized(
        data_doc("scores", table_text), loaded(tmp_path=tmp_path), tmp_path
    )
    assert "scores" not in out["artifact"]
    assert "scores_csv" not in names(out)
    download = next(o for o in out["objects"] if o["name"] == "scores_download")
    assert download["groundable"] is True  # a Data table keeps its groundable flag
    rows = table_text.count("\n")
    assert f"{rows} rows and 2 columns (row_id, value)" in download["description"]
    assert moved[0]["file"].endswith(".scores_download.csv")


def test_a_report_table_moves_as_a_non_groundable_file(tmp_path):
    doc = report_doc("Short.")
    doc["artifact"]["findings_table"] = csv_of(PART + 1)
    doc["objects"].append(
        {
            "name": "findings_table_csv",
            "type": "Content",
            "groundable": False,
            "description": "the findings",
            "addressing_method": "row=<row_id>&col=<column name>",
        }
    )
    out, moved, _ = sized(doc, loaded(tmp_path=tmp_path), tmp_path)
    download = next(o for o in out["objects"] if o["name"] == "findings_table_download")
    assert download["groundable"] is False


def test_a_table_rule_on_a_property_without_csv_is_measured_as_other(tmp_path):
    doc = data_doc("scores", "small")
    doc["artifact"]["notes"] = exactly(PART + 1)
    with pytest.raises(sizing.Refused, match="`notes` is .* over PART_LIMIT"):
        sized(doc, loaded(tmp_path=tmp_path), tmp_path)


def test_other_over_its_limit_is_refused_and_never_moves(tmp_path):
    doc = {
        "artifact": header(
            f"qa_member_principal_{SHORT}_goal_v1", "ResearchGoal", text="q"
        ),
        "objects": [],
        "relationships": [],
    }
    doc["artifact"]["description"] = exactly(PART + 1)
    with pytest.raises(sizing.Refused, match="shorten it") as e:
        sized(doc, loaded(tmp_path=tmp_path), tmp_path)
    assert e.value.report["limit"] == "PART_LIMIT"
    assert e.value.report["limit_source"] == "default"


def test_text_on_a_non_narrative_topic_is_measured_as_other(tmp_path):
    doc = {
        "artifact": header(
            f"qa_member_principal_{SHORT}_goal_v1",
            "ResearchGoal",
            text=exactly(PART + 1),
        ),
        "objects": [],
        "relationships": [],
    }
    with pytest.raises(sizing.Refused, match="`text` is"):
        sized(doc, loaded(tmp_path=tmp_path), tmp_path)


def test_cited_content_never_moves_and_is_refused_over_embed_review(tmp_path):
    name = f"qa_member_importer_{SHORT}_pointer_rows_v1"
    small = data_doc("rows", csv_of(PART + 1000), name)
    out, moved, _ = sized(small, loaded(tmp_path=tmp_path), tmp_path)
    assert moved == [] and out["artifact"]["rows"] == small["artifact"]["rows"]
    big = data_doc("rows", csv_of(EMBED_REVIEW + 10), name)
    with pytest.raises(sizing.Refused, match="narrow to the rows") as e:
        sized(big, loaded(tmp_path=tmp_path), tmp_path)
    assert e.value.report["limit"] == "EMBED_REVIEW"


@pytest.mark.parametrize(
    "value",
    ["see data:image/png;base64,iVBORw0KGgo=", "A" * 2400],
)
def test_an_embedded_image_is_refused(tmp_path, value):
    with pytest.raises(sizing.Refused, match="embeds an image"):
        sized(data_doc("scores", value), loaded(tmp_path=tmp_path), tmp_path)


# ── the rules ────────────────────────────────────────────────────────────────────────────
def test_an_unmatched_topic_is_refused(tmp_path):
    rules = [{"topic": "report", "property": "*", "class": "other"}]
    with pytest.raises(sizing.Refused, match="no rule .* `data_scores`"):
        sized(data_doc("scores", "x"), loaded(rules=rules, tmp_path=tmp_path), tmp_path)


def test_the_first_matching_rule_wins(tmp_path):
    rules = [
        {"topic": "data_scores", "property": "*", "class": "cited"},
        {"topic": "data_*", "property": "*", "class": "table"},
    ]
    doc = data_doc("scores", csv_of(PART + 100))
    out, moved, _ = sized(doc, loaded(rules=rules, tmp_path=tmp_path), tmp_path)
    assert moved == []  # cited, by the first rule
    rules.reverse()
    out, moved, _ = sized(doc, loaded(rules=rules, tmp_path=tmp_path), tmp_path)
    assert [m["part"] for m in moved] == ["scores"]


def test_the_topic_takes_off_the_prefix_and_version():
    assert (
        sizing.topic(f"qa_member_analyst_{SHORT}_data_scores_v12", SHORT)
        == "data_scores"
    )
    assert sizing.topic(f"a_b_c_{SHORT}_report_v1", SHORT) == "report"
    with pytest.raises(sizing.Refused):
        sizing.topic("qa_member_analyst_other_report_v1", SHORT)


# ── stored files ─────────────────────────────────────────────────────────────────────────
def test_a_rerun_reuses_the_stored_file(tmp_path):
    classes = loaded(tmp_path=tmp_path)
    doc = data_doc("scores", csv_of(PART + 100))
    first, moved, store = sized(doc, classes, tmp_path)
    again, moved_again, store = sized(doc, classes, tmp_path, store)
    assert store.puts == [moved[0]["file"]]  # stored once
    assert moved_again[0]["citation"] == moved[0]["citation"]
    assert again == first


def test_a_changed_body_under_a_stored_name_is_refused(tmp_path):
    classes = loaded(tmp_path=tmp_path)
    _, _, store = sized(data_doc("scores", csv_of(PART + 100)), classes, tmp_path)
    changed = data_doc("scores", csv_of(PART + 200))
    with pytest.raises(sizing.Refused, match="new `_v<N>`"):
        sized(changed, classes, tmp_path, store)


def test_link_faults_keeps_failures_and_leaves_out_size():
    def validate(doc, record, members):
        return [
            {"level": "FAIL", "check": "ADDRESS", "msg": "no @x"},
            {"level": "FAIL", "check": "SIZE", "msg": "big"},
            {"level": "REVIEW", "check": "STYLE", "msg": "fine"},
        ]

    assert sizing.link_faults({}, [], set(), validate) == [
        {"level": "FAIL", "check": "ADDRESS", "msg": "no @x"}
    ]


# ── through `publishing` ─────────────────────────────────────────────────────────────────
class DataSymposium(_pub.Symposium):
    """The publishing suite's stand-in, with `data find name` and `data put` on `files`."""

    def __init__(self, record):
        super().__init__(record)
        self.store = Store()

    def __call__(self, argv):
        if argv[:3] == ["data", "find", "name"]:
            name = argv[argv.index("--name") + 1]
            found = self.store.lookup(name)
            return (0, found) if found else (1, {"error": f"no file named '{name}'"})
        if argv[:2] == ["data", "put"]:
            from pathlib import Path

            self.calls.append(argv)
            name = argv[argv.index("--name") + 1]
            metadata = json.loads(argv[argv.index("--metadata") + 1])
            assert argv[argv.index("--collection") + 1] == "files"
            return 0, self.store.store(Path(argv[2]), name, metadata)
        return super().__call__(argv)


@pytest.fixture
def symposium(home):
    return DataSymposium(
        home / ".symposium" / "member" / COMMUNITY / "qa_member" / "record"
    )


def classes_file(tmp_path, **kw):
    path = tmp_path / "size_classes.json"
    path.write_text(json.dumps(classes_doc(**kw)))
    return str(path)


def valid_goal(tmp_path):
    """The run's goal, as Symposium's validator accepts it."""
    path = tmp_path / f"{GOAL}.json"
    head = header(
        GOAL,
        "ResearchGoal",
        text="Does drought change the soil?",
        groundable=False,
        skill="symposium-example",
        short_name=SHORT,
    )
    head.pop("serves_goals")
    path.write_text(json.dumps({"artifact": head, "objects": [], "relationships": []}))
    return str(path)


def started(publishing, tmp_path, **kw):
    code, answer = publishing(
        *START,
        "--gate-handle",
        "qa_gate",
        "--size-classes",
        classes_file(tmp_path, **kw),
    )
    assert code == 0, answer
    code, answer = publishing(
        "publish", "--publisher-handle", "qa_member", valid_goal(tmp_path)
    )
    assert code == 0 and answer["decision"] == "accepted", answer
    return answer


def test_start_records_the_size_classes_path_and_refuses_a_bad_file(
    publishing, run_dir, tmp_path
):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"skill": "x"}))
    code, answer = publishing(*START, "--no-gate", "--size-classes", str(bad))
    assert code == 1 and "breaks size_classes.schema.json" in answer["error"]
    assert not (run_dir / "publishing.json").exists()
    good = classes_file(tmp_path)
    code, answer = publishing(*START, "--no-gate", "--size-classes", good)
    assert code == 0 and answer["publishing"]["size_classes"] == good
    code, answer = publishing(*START, "--no-gate")
    assert code == 1 and "size classes or role types is a new run" in answer["error"]


def test_a_run_without_size_classes_publishes_unchanged(
    publishing, symposium, tmp_path
):
    assert publishing(*START, "--gate-handle", "qa_gate")[0] == 0
    goal = _pub.goal_file(tmp_path)
    assert publishing("publish", "--publisher-handle", "qa_member", goal)[0] == 0
    path = tmp_path / "big.json"
    doc = data_doc("scores", csv_of(PART + 100))
    path.write_text(json.dumps(doc))
    code, answer = publishing("publish", "--publisher-handle", "qa_member", str(path))
    assert code == 0 and "moved" not in answer
    assert json.loads(path.read_text()) == doc
    assert not any(c[:2] == ["data", "put"] for c in symposium.calls)


def test_publish_moves_a_large_table_stores_it_and_submits_the_thin_form(
    publishing, symposium, tmp_path
):
    started(publishing, tmp_path)
    path = tmp_path / "scores.json"
    path.write_text(json.dumps(data_doc("scores", csv_of(PART + 100))))
    code, answer = publishing("publish", "--publisher-handle", "qa_member", str(path))
    assert code == 0, answer
    assert [m["part"] for m in answer["moved"]] == ["scores"]
    assert answer["moved"][0]["limit_source"] == "default"
    put = next(c for c in symposium.calls if c[:2] == ["data", "put"])
    assert put[put.index("--user-context") + 1] == MEMBER
    submitted = json.loads(path.read_text())
    assert "scores" not in submitted["artifact"]
    assert "scores_download" in names(submitted)
    accepted = json.loads(
        (symposium.record / f"{submitted['artifact']['name']}.json").read_text()
    )
    assert accepted == submitted


def test_publish_refuses_an_artifact_the_rules_refuse(publishing, symposium, tmp_path):
    started(publishing, tmp_path)
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report_doc(exactly(NARRATIVE + 1), summary=None)))
    code, answer = publishing("publish", "--publisher-handle", "qa_member", str(path))
    assert code == 1 and "carries a `summary`" in answer["error"]
    assert not any(c[0] == "publish" and str(path) in c for c in symposium.calls)


def test_publish_refuses_a_broken_link_before_anything_moves(
    publishing, symposium, tmp_path
):
    started(publishing, tmp_path)
    path = tmp_path / "report.json"
    body = "See [the scores](@qa_member_analyst_nowhere_v1).\n" + exactly(NARRATIVE + 1)
    path.write_text(json.dumps(report_doc(body)))
    code, answer = publishing("publish", "--publisher-handle", "qa_member", str(path))
    assert code == 1 and "fails Symposium's validator" in answer["error"]
    assert not any(c[:2] == ["data", "put"] for c in symposium.calls)


def test_size_reports_what_would_move_and_changes_nothing(
    publishing, symposium, tmp_path
):
    started(publishing, tmp_path, limits={"PART_LIMIT": 900})
    path = tmp_path / "scores.json"
    doc = data_doc("scores", csv_of(1000))
    path.write_text(json.dumps(doc))
    code, answer = publishing("size", "--publisher-handle", "qa_member", str(path))
    assert code == 0, answer
    assert answer["would_move"][0]["part"] == "scores"
    assert answer["would_move"][0]["limit_value"] == 900
    assert answer["would_move"][0]["limit_source"] == "file"
    assert json.loads(path.read_text()) == doc
    assert not any(c[:2] == ["data", "put"] for c in symposium.calls)
