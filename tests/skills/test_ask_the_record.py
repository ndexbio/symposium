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


def test_artifacts_are_read_from_the_record_copy_and_only_the_sources_chosen():
    assert "goal-chooser graph --skill symposium --call-site symposium.ask" in FLAT
    assert "use its parts whose `goals_scope` is `chosen`" in FLAT
    assert '"Reading the set", says: by Search, or by Iterate' in FLAT
    assert (
        "Its record copy, brought up to date in step 4, is `<directory>/record/`"
        in FLAT
    )
    assert "Search it for the question's terms" in FLAT
    assert "never the whole record at once" in FLAT
    assert (
        "reads only the sources chosen, each community as its goals' graphs or as its "
        "whole record, and publishes nothing" in FLAT
    )


def test_a_link_into_another_community_is_named_not_read():
    assert "`external_links`" in FLAT
    assert '"held in `<community>`, not read"' in FLAT


def test_the_answer_cites_by_address_and_states_the_sources_twice():
    assert "cited by its address" in FLAT
    assert (
        'community, goal (its artifact name, or "whole record" for a community taken '
        "with no goal), its `skill`" in FLAT
    )
    assert "and its `title` where it carries one" in FLAT
    assert "State the sources table again" in FLAT


def test_what_is_kept():
    kept = " ".join(DOC.split("## What is kept", 1)[1].split())
    assert (
        "last question's text" in kept and "for a day after the last question" in kept
    )


def section(title):
    return " ".join(DOC.split(f"## {title}", 1)[1].split("\n## ", 1)[0].split())


def test_the_goal_chooser_is_the_only_way_the_sources_are_found():
    rule = section("The goal chooser is the only way the sources are found")
    assert (
        "Before `capture` has run at `symposium.ask`, nothing in any community is read"
        in rule
    )
    assert "no community's goals are listed, no community is synced" in rule
    assert "no record copy is opened" in rule
    assert "never picked by their names" in rule
    assert (
        "goes into the request's `user_provided`, and `capture` runs all the same"
        in rule
    )
    # the rule comes before the steps it binds
    assert DOC.index("## The goal chooser is the only way") < DOC.index("## The steps")


def test_step_two_records_the_question_and_status_in_run_json():
    steps = section("The steps")
    assert "It prints the run's folder, `path`." in steps
    assert "set `question` to the question and `status` to `asking`" in steps
    assert "Set `run.json`'s `status` to `answered`" in steps


def test_step_three_captures_in_order_with_its_commands_and_files():
    steps = section("The steps")
    order = [
        "`<path>/goal_chooser.symposium.ask.request.json`",
        "/symposium goal-chooser capture --skill symposium --call-site symposium.ask",
        "Show its page's `display` word for word, and hold the dialog `GOAL_CHOOSER.md` sets out",
        "/symposium goal-chooser page --skill symposium --call-site symposium.ask --at <key>",
        "`<path>/goal_chooser.symposium.ask.response.json`, after `capture`",
        "/symposium goal-chooser response --skill symposium --call-site symposium.ask",
    ]
    at = [steps.index(s) for s in order]
    assert at == sorted(at), at
    assert "`user_provided` holding each community and goal the question names" in steps


def test_a_changed_source_captures_again():
    assert (
        "a changed source, or a new topic, captures the sources again from step 3"
        in FLAT
    )


def test_step_four_syncs_before_the_sources_table_reads_each_goals_skill():
    four = (
        section("The steps")
        .split("4. **State the sources back.**", 1)[1]
        .split("5. **", 1)[0]
    )
    assert four.index("/symposium sync --user-context <user_context>") < four.index(
        "the sources in one table"
    )
    assert "its `skill` (read from the goal in the synced record copy)" in four
    five = section("The steps").split("5. **Read the sources**", 1)[1]
    assert "sync" not in five.split("6. **", 1)[0]
