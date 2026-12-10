"""The goal commands (`goals.py`) against small records built here, offline.

Each case writes a record copy of a few artifacts and checks what `goals`, `graph`,
`provenance` and `check-goal` print: every clause of the graph's definition
(skills/symposium/reference/GOAL_GRAPH.md), reuse across goals, a shared community with a
decoy, a link into another community, superseded versions, the filters, the one-goal rule, and
`composite`, the input set of several goals in several communities.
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
        art(GOAL_A, "ResearchGoal", skill="s", mode="survey", short_name="alpha"),
        art(GOAL_B, "ResearchGoal", skill="s", mode="survey", short_name="beta"),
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
    # the finding once, by its latest version; its v1 is under `versions`
    want_owned = {"m_analyst_alpha_analysis_v1", "m_analyst_alpha_table_v1",
                  "m_researcher_alpha_finding_v2"}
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
    """Without --versions an owned item is listed once, by its latest serving version, the earlier
    one under `versions`; with --versions each version, the earlier superseded."""
    rec = write(tmp, record_two_goals())
    rc, out = run_cmd(rec, "graph", "--goal", GOAL_A)
    by = {e["name"]: e for e in out.get("artifacts", [])}
    v2 = by.get("m_researcher_alpha_finding_v2", {})
    once = "m_researcher_alpha_finding_v1" not in by and v2.get("versions") == ["m_researcher_alpha_finding_v1"] \
        and v2.get("current") is True
    rc2, out2 = run_cmd(rec, "graph", "--goal", GOAL_A, "--versions")
    by2 = {e["name"]: e for e in out2.get("artifacts", [])}
    v1 = by2.get("m_researcher_alpha_finding_v1", {})
    every = v1.get("current") is False and v1.get("superseded_by") == ["m_researcher_alpha_finding_v2"] \
        and by2.get("m_researcher_alpha_finding_v2", {}).get("current") is True
    return once and every, f"default {sorted(by)}; --versions v1 {v1}"


def goal(name, created_after=None, **h):
    return art(name, "ResearchGoal", **h)


def revised_record(withdraw=None):
    """goal_v1 owns pub_x_v1 and pub_x_v2 (both serving) and pub_z_v1, whose v2 serves no goal;
    goal_v2 revises the title; pub_w_v1 serves goal_v2 and cites pub_y_v1, later superseded.
    `withdraw` adds goal_v3 with that rationale."""
    g1, g2 = "m_principal_alpha_goal_v1", "m_principal_alpha_goal_v2"
    docs = [
        art("m_member_pub_y_v1", "Data", published_by="@m_member"),
        goal(g1, skill="s", short_name="alpha", title="First wording", published_by="@m_principal"),
        art("m_member_pub_x_v1", "Data", serves_goals=[f"@{g1}"]),
        art("m_member_pub_x_v2", "Data", serves_goals=[f"@{g1}"], supersedes=["@m_member_pub_x_v1"],
            supersedes_rationale="r"),
        art("m_member_pub_z_v1", "Data", serves_goals=[f"@{g1}"]),
        art("m_member_pub_z_v2", "Data", supersedes=["@m_member_pub_z_v1"], supersedes_rationale="r"),
        goal(g2, skill="s", short_name="alpha", title="Second wording", supersedes=[f"@{g1}"],
             supersedes_rationale="Clearer wording.", published_by="@m_principal"),
        art("m_member_pub_w_v1", "Argument", serves_goals=[f"@{g2}"], inputs=["@m_member_pub_y_v1"]),
        art("m_member_pub_y_v2", "Data", supersedes=["@m_member_pub_y_v1"], supersedes_rationale="r"),
    ]
    if withdraw is not None:
        docs.append(goal("m_member_alpha_goal_v3", skill="s", short_name="alpha", title="Second wording",
                         supersedes=[f"@{g2}"], supersedes_rationale=withdraw, published_by="@m_member"))
    return g1, g2, docs


def case_record_from_artifacts(tmp):
    """A Record built from artifacts already loaded gives what a Record of their folder gives:
    the goals, their versions and each goal's graph."""
    sub = tmp / "from_artifacts"
    sub.mkdir(exist_ok=True)
    _, g2, docs = revised_record(withdraw="Withdrawn by @m_member: answered elsewhere")
    rec_dir = write(sub, docs)
    by_dir = goals.Record(rec_dir)
    by_list = goals.Record.from_artifacts(goals.load_record(rec_dir))
    same = (
        by_list.groups() == by_dir.groups()
        and by_list.current() == by_dir.current()
        and goals.goal_graph(by_list, [g2]) == goals.goal_graph(by_dir, [g2])
    )
    return same, f"groups {by_list.groups()}; current {[g['name'] for g in by_list.current()]}"


def case_versions_of_one_type(tmp):
    """Versions join artifacts of one type only: a Data artifact superseding a goal makes no
    version; a merge joins its sources; a branch is listed once, the other under --versions."""
    g1 = "m_principal_a_goal_v1"
    docs = [goal(g1, short_name="a"), art("m_x_data_v1", "Data", supersedes=[f"@{g1}"], supersedes_rationale="r"),
            goal("m_principal_b_goal_v1", short_name="b"), goal("m_principal_c_goal_v1", short_name="c"),
            goal("m_principal_bc_goal_v2", short_name="bc", supersedes=["@m_principal_b_goal_v1", "@m_principal_c_goal_v1"],
                 supersedes_rationale="merge"),
            goal("m_principal_d_goal_v1", short_name="d"),
            goal("m_principal_d_goal_v2", short_name="d", supersedes=["@m_principal_d_goal_v1"], supersedes_rationale="one"),
            goal("m_principal_d_goal_v2b", short_name="d", supersedes=["@m_principal_d_goal_v1"], supersedes_rationale="two")]
    rec = goals.Record(write(tmp, docs))
    _, out = run_cmd(rec_dir := tmp / "record", "goals")
    names = [g["name"] for g in out["goals"]]
    _, every = run_cmd(rec_dir, "goals", "--versions")
    d_rows = [g["name"] for g in every["goals"] if g["properties"].get("short_name") == "d"]
    ok = (rec.versions(g1) == [g1] and set(rec.versions("m_principal_b_goal_v1")) == {
          "m_principal_b_goal_v1", "m_principal_c_goal_v1", "m_principal_bc_goal_v2"}
          and names == [g1, "m_principal_bc_goal_v2", "m_principal_d_goal_v2b"]
          and len(d_rows) == 3)
    return ok, f"goals {names}; d versions {d_rows}"


def case_goals_by_latest_version(tmp):
    """After a revision `goals` lists v2 once; --versions lists v1 and v2, v2 with its rationale;
    --where tests the latest version, or every version with --versions."""
    g1, g2, docs = revised_record()
    rec = write(tmp, docs)
    _, out = run_cmd(rec, "goals")
    _, every = run_cmd(rec, "goals", "--versions")
    _, short = run_cmd(rec, "goals", "--where", "short_name=alpha")
    _, old_title = run_cmd(rec, "goals", "--where", "title=First wording")
    _, old_title_v = run_cmd(rec, "goals", "--where", "title=First wording", "--versions")
    rows = {g["name"]: g for g in every["goals"]}
    ok = ([g["name"] for g in out["goals"]] == [g2] and out["goals"][0]["versions"] == [g1, g2]
          and list(rows) == [g1, g2] and rows[g2]["supersedes_rationale"] == "Clearer wording."
          and rows[g1]["supersedes_rationale"] == "" and rows[g1]["current"] is False
          and [g["name"] for g in short["goals"]] == [g2] and old_title["goals"] == []
          and [g["name"] for g in old_title_v["goals"]] == [g1])
    return ok, f"goals {out['goals']}; versions {list(rows)}"


def case_withdrawn_goal(tmp):
    """A goal whose latest version carries the marker is left out of `goals` and listed with
    --versions; the marker is case-sensitive, needs a handle that has published, and the colon."""
    results = {}
    for label, rationale in (("marker", "Withdrawn by @m_member: answered elsewhere"),
                             ("lower case", "withdrawn by @m_member: answered elsewhere"),
                             ("unknown handle", "Withdrawn by @nobody: answered elsewhere"),
                             ("no colon", "Withdrawn by @m_member answered elsewhere")):
        sub = tmp / label.replace(" ", "_")
        sub.mkdir(exist_ok=True)
        _, _, docs = revised_record(withdraw=rationale)
        rec = write(sub, docs)
        _, out = run_cmd(rec, "goals")
        _, every = run_cmd(rec, "goals", "--versions")
        results[label] = ([g["name"] for g in out["goals"]], len(every["goals"]))
    ok = (results["marker"] == ([], 3) and all(results[k][0] == ["m_member_alpha_goal_v3"]
                                                for k in ("lower case", "unknown handle", "no colon")))
    return ok, results


def case_graph_over_goal_versions(tmp):
    """graph --goal v1 and v2 give the same graph: work serving either version; an item whose
    versions both serve listed once with `versions`; an item whose newer version serves nothing
    listed by the version that serves, with `superseded_by`; a cited artifact at the version cited;
    check-goal against v2 passes for v1's work."""
    g1, g2, docs = revised_record()
    rec = write(tmp, docs)
    _, a = run_cmd(rec, "graph", "--goal", g1)
    _, b = run_cmd(rec, "graph", "--goal", g2)
    _, every = run_cmd(rec, "graph", "--goal", g2, "--versions")
    by = {e["name"]: e for e in b["artifacts"]}
    _, check = run_cmd(rec, "check-goal", "--goal", g2)
    ok = (a["artifacts"] == b["artifacts"]
          and by["m_member_pub_x_v2"]["versions"] == ["m_member_pub_x_v1"] and "m_member_pub_x_v1" not in by
          and by["m_member_pub_z_v1"]["superseded_by"] == ["m_member_pub_z_v2"]
          and by["m_member_pub_y_v1"]["relation"] == "cited" and "m_member_pub_y_v2" not in by
          and by[g2]["relation"] == "goal" and g1 not in by
          and {"m_member_pub_x_v1", "m_member_pub_x_v2"} <= {e["name"] for e in every["artifacts"]}
          and check.get("ok") is True and check.get("owned") == 4)
    return ok, f"names {sorted(by)}; check {check}"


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
        and all_["count"] == 2 and out["goals"][0]["properties"]["mode"] == "survey" \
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


def part(tmp, key_community, docs, goals_, scope="chosen"):
    sub = tmp / key_community
    sub.mkdir(exist_ok=True)
    return {"key": f"h:8790/{key_community}", "community": key_community,
            "user_context": f"{key_community}/m", "goals_scope": scope,
            "record": goals.Record(write(sub, docs)), "goals": goals_}


def case_composite_goals_in_one_community(tmp):
    """Two goals of one community in one part: their graphs together, each artifact once,
    tagged with the community; the same as `graph` with both goals."""
    docs = record_two_goals()
    out = goals.composite([part(tmp, "lib", docs, [GOAL_A, GOAL_B])])
    rc, plain = run_cmd(tmp / "lib" / "record", "graph", "--goal", GOAL_A, "--goal", GOAL_B)
    names = [a["name"] for a in out["artifacts"]]
    ok = (rc == 0 and names == [e["name"] for e in plain["artifacts"]]
          and len(names) == len(set(names)) and {a["key"] for a in out["artifacts"]} == {"h:8790/lib"}
          and out["parts"][0]["goals"] == [GOAL_A, GOAL_B])
    return ok, f"names {names}"


def case_composite_two_communities(tmp):
    """Goals in two communities: one set, each artifact tagged with its community; the same
    name in both stays two artifacts; a link into the other community is in the set when it
    names an artifact there, and not when it names one outside."""
    link = lambda c, a: {"name": "link", "type": "Content", "groundable": False,  # noqa: E731
                         "location": f"http://h:8790/v1/communities/{c}/artifacts/{a}"}
    one = [art(GOAL_A, "ResearchGoal"),
           art("m_x_shared_name_v1", "Data", serves_goals=[f"@{GOAL_A}"],
               objects=[link("two", "m_y_table_v1")]),
           art("m_x_out_v1", "Data", serves_goals=[f"@{GOAL_A}"],
               objects=[link("two", "m_y_hidden_v1")])]
    two = [art(GOAL_B, "ResearchGoal"),
           art("m_x_shared_name_v1", "Data", serves_goals=[f"@{GOAL_B}"]),
           art("m_y_table_v1", "Data", serves_goals=[f"@{GOAL_B}"]),
           art("m_y_hidden_v1", "Data")]
    out = goals.composite([part(tmp, "one", one, [GOAL_A]), part(tmp, "two", two, [GOAL_B])])
    pairs = sorted((a["community"], a["name"]) for a in out["artifacts"])
    ins = {x["artifact"]: x["in_set"] for x in out["external_links"]}
    ok = (("one", "m_x_shared_name_v1") in pairs and ("two", "m_x_shared_name_v1") in pairs
          and ("two", "m_y_hidden_v1") not in pairs
          and ins == {"m_y_table_v1": True, "m_y_hidden_v1": False}
          and all(x["key"] == "h:8790/one" for x in out["external_links"]))
    return ok, f"pairs {pairs}; in_set {ins}"


def case_composite_shared_citation_once(tmp):
    """An artifact two chosen goals both cite is in the set once."""
    docs = [art(GOAL_A, "ResearchGoal"), art(GOAL_B, "ResearchGoal"),
            art("m_p_paper_v1", "ScientificPublication", authors=["x"]),
            art("m_a_note_v1", "Data", serves_goals=[f"@{GOAL_A}"], inputs=["@m_p_paper_v1"]),
            art("m_b_note_v1", "Data", serves_goals=[f"@{GOAL_B}"], inputs=["@m_p_paper_v1"])]
    out = goals.composite([part(tmp, "lib", docs, [GOAL_A, GOAL_B])])
    paper = [a for a in out["artifacts"] if a["name"] == "m_p_paper_v1"]
    return len(paper) == 1 and paper[0]["relation"] == "cited", f"paper rows {paper}"


def case_composite_whole_community_and_type(tmp):
    """A community captured whole gives every artifact in it, relation `community`; the type
    filter keeps one type, and keeps the goals only where goals were chosen."""
    docs = record_two_goals()
    whole = goals.composite([part(tmp, "lib", docs, None, "none")])
    rows = {a["name"]: a["relation"] for a in whole["artifacts"]}
    typed = goals.composite([part(tmp, "lib", docs, None, "none")], "Data")
    chosen = goals.composite([part(tmp, "lib2", docs, [GOAL_A])], "Data")
    ok = (len(rows) == len(docs) and set(rows.values()) == {"community"}
          and whole["parts"][0]["goals"] is None
          and {a["type"] for a in typed["artifacts"]} == {"Data"}
          and {a["type"] for a in chosen["artifacts"]} == {"Data", "ResearchGoal"})
    return ok, f"whole {len(rows)} of {len(docs)}; typed {[a['name'] for a in typed['artifacts']]}"


def case_composite_one_part_per_community(tmp):
    docs = record_two_goals()
    try:
        goals.composite([part(tmp, "lib", docs, [GOAL_A]), part(tmp, "lib", docs, [GOAL_B])])
    except ValueError as e:
        return "repeat" in str(e), str(e)
    return False, "two parts for one community were taken"


CASES = [
    ("graph: owned by serves_goals; cited through inputs, used_models, extracted_from", case_owned_and_cited),
    ("graph: one hop only, nothing a cited artifact cites", case_one_hop_only),
    ("graph: a cited artifact keeps the goal that owns it", case_cited_keeps_its_owner),
    ("graph: a Ground's citation makes its artifact cited", case_ground_citation_cites),
    ("graph: supersedes and prose links do not make an artifact cited", case_supersedes_and_prose_do_not_cite),
    ("graph: an item once by its latest version; every version with --versions", case_superseded_versions_kept),
    ("record: built from loaded artifacts, the same as from its folder", case_record_from_artifacts),
    ("versions: one type only; a merge joins; a branch listed once", case_versions_of_one_type),
    ("goals: by latest version, every version with --versions, --where in both", case_goals_by_latest_version),
    ("goals: a withdrawn goal left out, listed with --versions; the marker exactly", case_withdrawn_goal),
    ("graph: the same for every version of the goal; check-goal over versions", case_graph_over_goal_versions),
    ("graph: another community's artifact reported, not followed; unresolved listed", case_external_and_unresolved),
    ("graph: several goals at once, and the type filter", case_several_goals_and_type),
    ("goals: the property filter", case_goals_filter),
    ("provenance: producer and inputs, followed back", case_provenance),
    ("check-goal: shared serves_goals and another goal's supersession refused", case_check_goal),
    ("the one-goal rule on one artifact before it is submitted", case_one_artifact),
    ("errors: unknown goal, not a goal, no goal, no record copy", case_errors),
    ("composite: several goals of one community, as graph gives them", case_composite_goals_in_one_community),
    ("composite: two communities; names kept apart; links in and out of the set", case_composite_two_communities),
    ("composite: an artifact two goals cite, once", case_composite_shared_citation_once),
    ("composite: a community captured whole; the type filter", case_composite_whole_community_and_type),
    ("composite: one part per community", case_composite_one_part_per_community),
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
