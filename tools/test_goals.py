"""The goal commands (`goals.py`) against small records built here, offline.

Each case writes a record copy of a few artifacts and checks what `goals`, `graph`,
`provenance` and `check-goal` print: every clause of the graph's definition
(skills/symposium/reference/GOAL_GRAPH.md), reuse across goals, a shared community with a
decoy, a link into another community, superseded versions, the filters, and the one-goal rule.
"""

from __future__ import annotations

import contextlib
import io
import json
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import goals  # noqa: E402

GOAL_A = "m_principal_alpha_goal_v1"
GOAL_B = "m_principal_beta_goal_v1"
import itertools  # noqa: E402

#: `created` stamps in publication order, one per artifact built
STAMP = (f"2026-01-01T{n // 3600:02d}:{n // 60 % 60:02d}:{n % 60:02d}+00:00" for n in itertools.count())


def art(name, type_, **header):
    objects = header.pop("objects", [])
    return {
        "artifact": {"name": name, "type": type_, "created": next(STAMP), **header},
        "objects": objects,
        "relationships": [],
    }


def ground(citation, name="g1"):
    return {"name": name, "type": "Ground", "citation": citation, "rationale": "r"}


def write(tmp, docs):
    record = tmp / "record"
    if record.exists():
        shutil.rmtree(record)
    record.mkdir(parents=True)
    for d in docs:
        (record / f"{d['artifact']['name']}.json").write_text(json.dumps(d))
    (record / "manifest.json").write_text("{}")  # not an artifact: must be skipped
    return record


def run_cmd(record, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = goals.main([*argv, "--record", str(record)])
    return rc, json.loads(out.getvalue())


def record_two_goals():
    """Goal A owns an analysis, its output, a finding and a supersession; goal B (the decoy)
    owns a table A's analysis reuses and a model; a publication nobody's goal owns."""
    return [
        art(GOAL_A, "ResearchGoal", skill="s", mode="analyze", short_name="alpha"),
        art(GOAL_B, "ResearchGoal", skill="s", mode="analyze", short_name="beta"),
        art("m_importer_beta_input_v1", "Data", serves_goals=[f"@{GOAL_B}"]),
        art("m_analyst_beta_analysis_v1", "Analysis", serves_goals=[f"@{GOAL_B}"],
            inputs=["@m_importer_beta_input_v1"], procedure="p"),
        art("m_analyst_beta_table_v1", "Data", serves_goals=[f"@{GOAL_B}"],
            produced_by="@m_analyst_beta_analysis_v1"),
        art("m_analyst_beta_model_v1", "Model", serves_goals=[f"@{GOAL_B}"]),
        art("m_importer_paper_v1", "ScientificPublication", authors=["x"]),
        art("m_analyst_alpha_analysis_v1", "Analysis", serves_goals=[f"@{GOAL_A}"],
            inputs=["@m_analyst_beta_table_v1"], used_models=["@m_analyst_beta_model_v1"],
            procedure="p"),
        art("m_analyst_alpha_table_v1", "Data", serves_goals=[f"@{GOAL_A}"],
            produced_by="@m_analyst_alpha_analysis_v1",
            objects=[{"name": "link", "type": "Content", "groundable": False,
                      "location": "http://h:8790/v1/communities/elsewhere/artifacts/x_table_v1"}]),
        art("m_researcher_alpha_finding_v1", "Argument", serves_goals=[f"@{GOAL_A}"],
            extracted_from="@m_importer_paper_v1",
            objects=[ground("@m_analyst_alpha_table_v1.t#t_csv.row=1"),
                     ground("@m_missing_v1.t#t_csv.row=1", "g2")]),
        art("m_researcher_alpha_finding_v2", "Argument", serves_goals=[f"@{GOAL_A}"],
            supersedes=["@m_researcher_alpha_finding_v1"], supersedes_rationale="r"),
    ]


def case_owned_and_cited(tmp):
    rc, out = run_cmd(write(tmp, record_two_goals()), "graph", "--goal", GOAL_A)
    rel = {e["name"]: e["relation"] for e in out.get("artifacts", [])}
    want_owned = {"m_analyst_alpha_analysis_v1", "m_analyst_alpha_table_v1",
                  "m_researcher_alpha_finding_v1", "m_researcher_alpha_finding_v2"}
    want_cited = {"m_analyst_beta_table_v1",  # inputs
                  "m_analyst_beta_model_v1",  # used_models
                  "m_importer_paper_v1"}  # extracted_from
    owned = {n for n, r in rel.items() if r == "owned"}
    cited = {n for n, r in rel.items() if r == "cited"}
    ok = rc == 0 and owned == want_owned and cited == want_cited and rel.get(GOAL_A) == "goal"
    return ok, f"owned {sorted(owned)}, cited {sorted(cited)}"


def case_one_hop_only(tmp):
    rc, out = run_cmd(write(tmp, record_two_goals()), "graph", "--goal", GOAL_A)
    names = {e["name"] for e in out.get("artifacts", [])}
    # the reused table's producer and its input are cited only by a cited artifact
    leaked = names & {"m_analyst_beta_analysis_v1", "m_importer_beta_input_v1", GOAL_B}
    return rc == 0 and not leaked, f"second-hop artifacts in the graph: {sorted(leaked)}"


def case_cited_keeps_its_owner(tmp):
    rc, out = run_cmd(write(tmp, record_two_goals()), "graph", "--goal", GOAL_A)
    by = {e["name"]: e for e in out.get("artifacts", [])}
    table = by.get("m_analyst_beta_table_v1", {})
    paper = by.get("m_importer_paper_v1", {})
    ok = table.get("belongs_to") == [GOAL_B] and paper.get("belongs_to") == []
    return ok, f"belongs_to: table {table.get('belongs_to')}, paper {paper.get('belongs_to')}"


def case_ground_citation_cites(tmp):
    docs = [art(GOAL_A, "ResearchGoal"),
            art("m_x_table_v1", "Data"),
            art("m_x_finding_v1", "Argument", serves_goals=[f"@{GOAL_A}"],
                objects=[ground("@m_x_table_v1.t#t_csv.row=2")])]
    rc, out = run_cmd(write(tmp, docs), "graph", "--goal", GOAL_A)
    rel = {e["name"]: e["relation"] for e in out.get("artifacts", [])}
    return rc == 0 and rel.get("m_x_table_v1") == "cited", f"relations {rel}"


def case_supersedes_and_prose_do_not_cite(tmp):
    docs = [art(GOAL_A, "ResearchGoal"),
            art("m_other_v1", "Data"),
            art("m_prose_v1", "Data"),
            art("m_x_v2", "Data", serves_goals=[f"@{GOAL_A}"], supersedes=["@m_other_v1"],
                supersedes_rationale="r", description="see [the table](@m_prose_v1)")]
    rc, out = run_cmd(write(tmp, docs), "graph", "--goal", GOAL_A)
    names = {e["name"] for e in out.get("artifacts", [])}
    leaked = names & {"m_other_v1", "m_prose_v1"}
    return rc == 0 and not leaked, f"in the graph through supersedes or prose: {sorted(leaked)}"


def case_superseded_versions_kept(tmp):
    rc, out = run_cmd(write(tmp, record_two_goals()), "graph", "--goal", GOAL_A)
    by = {e["name"]: e for e in out.get("artifacts", [])}
    v1, v2 = by.get("m_researcher_alpha_finding_v1", {}), by.get("m_researcher_alpha_finding_v2", {})
    ok = v1.get("current") is False and v1.get("superseded_by") == ["m_researcher_alpha_finding_v2"] \
        and v2.get("current") is True
    return ok, f"v1 current {v1.get('current')}, v2 current {v2.get('current')}"


def case_external_and_unresolved(tmp):
    rc, out = run_cmd(write(tmp, record_two_goals()), "graph", "--goal", GOAL_A)
    ext = out.get("external_links", [])
    ok = rc == 0 and ext == [{"from": "m_analyst_alpha_table_v1", "content": "link",
                              "community": "elsewhere", "artifact": "x_table_v1"}] \
        and out.get("unresolved") == ["@m_missing_v1.t#t_csv.row=1"]
    names = {e["name"] for e in out.get("artifacts", [])}
    ok = ok and "x_table_v1" not in names  # reported, not followed
    return ok, f"external {ext}, unresolved {out.get('unresolved')}"


def case_several_goals_and_type(tmp):
    rc, out = run_cmd(write(tmp, record_two_goals()), "graph", "--goal", GOAL_A,
                      "--goal", GOAL_B, "--type", "Data")
    rows = out.get("artifacts", [])
    types = {e["type"] for e in rows if e["relation"] != "goal"}
    goals_shown = [e["name"] for e in rows if e["relation"] == "goal"]
    table = next((e for e in rows if e["name"] == "m_analyst_beta_table_v1"), {})
    ok = rc == 0 and types == {"Data"} and goals_shown == [GOAL_A, GOAL_B] \
        and table.get("relation") == "owned"  # owned by B, so owned in the union
    return ok, f"types {types}, goals {goals_shown}, beta table {table.get('relation')}"


def case_goals_filter(tmp):
    record = write(tmp, record_two_goals())
    rc, out = run_cmd(record, "goals", "--where", "skill=s", "--where", "short_name=beta")
    rc2, all_ = run_cmd(record, "goals")
    rc3, bad = run_cmd(record, "goals", "--where", "nonsense")
    ok = rc == 0 and [g["name"] for g in out["goals"]] == [GOAL_B] \
        and all_["count"] == 2 and out["goals"][0]["properties"]["mode"] == "analyze" \
        and rc3 == 1 and "error" in bad
    return ok, f"filtered {[g['name'] for g in out['goals']]}, all {all_['count']}"


def case_provenance(tmp):
    rc, out = run_cmd(write(tmp, record_two_goals()), "provenance",
                      "--artifact", "m_analyst_alpha_table_v1")
    chain = [(s["artifact"], s["depth"]) for s in out.get("provenance", [])]
    want = [("m_analyst_alpha_analysis_v1", 1), ("m_analyst_beta_table_v1", 2),
            ("m_analyst_beta_model_v1", 2), ("m_analyst_beta_analysis_v1", 3),
            ("m_importer_beta_input_v1", 4)]
    return rc == 0 and chain == want, f"chain {chain}"


def case_check_goal(tmp):
    docs = [art(GOAL_A, "ResearchGoal"), art(GOAL_B, "ResearchGoal"),
            art("m_b_table_v1", "Data", serves_goals=[f"@{GOAL_B}"]),
            art("m_a_table_v1", "Data", serves_goals=[f"@{GOAL_A}"]),
            art("m_a_shared_v1", "Data", serves_goals=[f"@{GOAL_A}", f"@{GOAL_B}"]),
            art("m_a_takeover_v2", "Data", serves_goals=[f"@{GOAL_A}"],
                supersedes=["@m_b_table_v1"], supersedes_rationale="r"),
            art("m_a_table_v2", "Data", serves_goals=[f"@{GOAL_A}"],
                supersedes=["@m_a_table_v1"], supersedes_rationale="r")]
    record = write(tmp, docs)
    rc, out = run_cmd(record, "check-goal", "--goal", GOAL_A)
    shared = [x["artifact"] for x in out.get("serves_other_goals_too", [])]
    foreign = [x["artifact"] for x in out.get("supersedes_another_goals_artifact", [])]
    # goal B owns the shared artifact too, so it breaks the rule as well, and nothing else
    rc2, b = run_cmd(record, "check-goal", "--goal", GOAL_B)
    b_shared = [x["artifact"] for x in b.get("serves_other_goals_too", [])]
    ok = rc == 0 and out.get("ok") is False and shared == ["m_a_shared_v1"] \
        and foreign == ["m_a_takeover_v2"] and b.get("ok") is False \
        and b_shared == ["m_a_shared_v1"] and b.get("supersedes_another_goals_artifact") == []
    return ok, f"A shared {shared}, foreign {foreign}; B shared {b_shared}"


def case_one_artifact(tmp):
    """The one-goal rule on one artifact not yet in the record, as `publishing publish` makes
    it before submitting."""
    record = goals.Record(write(tmp, [
        art(GOAL_A, "ResearchGoal"), art(GOAL_B, "ResearchGoal"),
        art("m_a_table_v1", "Data", serves_goals=[f"@{GOAL_A}"]),
        art("m_b_table_v1", "Data", serves_goals=[f"@{GOAL_B}"])]))
    owned = record.owned(GOAL_A)

    def check(**header):
        return goals.one_goal_faults(record, art("m_a_new_v2", "Data", **header), GOAL_A, owned)

    keeps = check(serves_goals=[f"@{GOAL_A}"], supersedes=["@m_a_table_v1"],
                  supersedes_rationale="r")
    other = check(serves_goals=[f"@{GOAL_B}"])
    both = check(serves_goals=[f"@{GOAL_A}", f"@{GOAL_B}"])
    none = check()
    takeover = check(serves_goals=[f"@{GOAL_A}"], supersedes=["@m_b_table_v1"],
                     supersedes_rationale="r")
    ok = keeps == (None, []) and other[0] and both[0] and none[0] \
        and takeover[0] is None and takeover[1] == [
            {"artifact": "m_a_new_v2", "supersedes": "m_b_table_v1"}]
    return ok, f"keeps {keeps}, other {other}, both {both}, none {none}, takeover {takeover}"


def case_errors(tmp):
    record = write(tmp, record_two_goals())
    rc1, missing = run_cmd(record, "graph", "--goal", "m_nobody_v1")
    rc2, wrong = run_cmd(record, "graph", "--goal", "m_importer_paper_v1")
    rc3, none = run_cmd(record, "graph")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc4 = goals.main(["goals", "--record", str(tmp / "absent")])
    ok = (rc1, rc2, rc3, rc4) == (1, 1, 1, 1) and "ResearchGoal" in wrong["error"] \
        and "error" in missing and "error" in none and "sync" in json.loads(out.getvalue())["error"]
    return ok, f"exit codes {(rc1, rc2, rc3, rc4)}"


CASES = [
    ("graph: owned by serves_goals; cited through inputs, used_models, extracted_from", case_owned_and_cited),
    ("graph: one hop only, nothing a cited artifact cites", case_one_hop_only),
    ("graph: a cited artifact keeps the goal that owns it", case_cited_keeps_its_owner),
    ("graph: a Ground's citation makes its artifact cited", case_ground_citation_cites),
    ("graph: supersedes and prose links do not make an artifact cited", case_supersedes_and_prose_do_not_cite),
    ("graph: superseded versions kept, the newest current", case_superseded_versions_kept),
    ("graph: another community's artifact reported, not followed; unresolved listed", case_external_and_unresolved),
    ("graph: several goals at once, and the type filter", case_several_goals_and_type),
    ("goals: the property filter", case_goals_filter),
    ("provenance: producer and inputs, followed back", case_provenance),
    ("check-goal: shared serves_goals and another goal's supersession refused", case_check_goal),
    ("the one-goal rule on one artifact before it is submitted", case_one_artifact),
    ("errors: unknown goal, not a goal, no goal, no record copy", case_errors),
]


def run() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="symposium-goals-"))
    try:
        ok = 0
        for label, fn in CASES:
            good, detail = fn(tmp)
            ok += good
            print(f"  [{'ok ' if good else 'FAIL'}] {label}")
            if not good:
                print(f"         {detail}")
        print(f"\n  goal commands: {ok}/{len(CASES)}")
        return 0 if ok == len(CASES) else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(run())
