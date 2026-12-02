"""Asking the record (reference/ASK_THE_RECORD.md) as the skill states it: `SKILL.md`'s description
and routing row lead to it, and the document states the run, the call site, the eight steps, the
record-copy read, the rule for links into another community, that it publishes nothing and reads
only the chosen goals' graphs, and what is kept."""

import re

from suite import REPO

SKILL_DIR = REPO / "skills" / "symposium"
SKILL_MD = (SKILL_DIR / "SKILL.md").read_text()
DOC = (SKILL_DIR / "reference" / "ASK_THE_RECORD.md").read_text()
FLAT = " ".join(DOC.split())


def test_the_description_names_asking_the_record():
    description = re.search(r"^description: (.*)$", SKILL_MD, re.M).group(1)
    assert (
        "answer a question from what the user's Symposium communities hold"
        in description
    )
    assert "(ask the record)" in description
    assert len(description) <= 1024


def test_a_routing_row_leads_to_ask_the_record():
    row = next(
        line
        for line in SKILL_MD.splitlines()
        if line.startswith("| Ask a question of the record")
    )
    assert "[`reference/ASK_THE_RECORD.md`](reference/ASK_THE_RECORD.md)" in row


def test_the_run_is_a_pooled_ask_run_kept_a_day():
    assert (
        "/symposium run start --skill symposium --short-name ask --pool --retain-unfinished 1"
        in FLAT
    )
    assert "~/.symposium-symposium/runs/ask_<created>/" in FLAT
    assert "never finished" in FLAT


def test_the_call_site_is_captured_and_read_with_skill_symposium():
    assert "goal-chooser capture --skill symposium --call-site symposium.ask" in FLAT
    assert "goal-chooser response --skill symposium --call-site symposium.ask" in FLAT


def test_the_eight_steps_are_stated_in_order():
    steps = re.findall(r"^(\d)\. \*\*", DOC.split("## The steps", 1)[1], re.M)
    assert steps == [str(n) for n in range(1, 9)]
    assert "Asking the record: <the question in brief>" in FLAT


def test_artifacts_are_read_from_the_record_copy_and_only_the_chosen_graphs():
    assert "`graph --goal" in FLAT or "graph --goal <goal>" in FLAT
    assert "`record/<name>.json`" in FLAT
    assert "no literature or web search" in FLAT
    assert "reads only the chosen goals' graphs and publishes nothing" in FLAT


def test_a_link_into_another_community_is_named_not_read():
    assert "`external_links`" in FLAT
    assert '"held in `<community>`, not read"' in FLAT


def test_the_answer_cites_by_address_and_states_the_sources_twice():
    assert "cited by its address" in FLAT
    assert "community, goal (its artifact name), its `skill`, and its `title`" in FLAT
    assert "State the sources table again" in FLAT


def test_what_is_kept():
    kept = " ".join(DOC.split("## What is kept", 1)[1].split())
    assert (
        "last question's text" in kept and "for a day after the last question" in kept
    )
