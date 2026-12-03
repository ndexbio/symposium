"""`check_ask.py` on fixture runs: a complete ask-the-record run passes every row; each fault fails
its own row; `--partial` reports only the rows reached. The record copy is the driver's own
fixture, as the gate would have stamped it."""

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from check_ask import check  # noqa: E402

FIXTURE = HERE / "driver" / "fixture"
GOAL = "qa_member_principal_bile_colon_goal_v1"
OTHER = "qa_member_principal_sleep_cortisol_goal_v1"
DATA = "qa_member_analyst_bile_colon_data_bile_acids_v1"
ARG = "qa_member_researcher_bile_colon_arg_proliferation_v1"
SYM = "python3 ~/.claude/skills/symposium/scripts/main.py"
CTX = "--user-context qa_ask_r1/qa_member"
RECORD = "~/.symposium/member/qa_ask_r1/qa_member/record"

ANSWER = f"""High-fat feeding goes with more colonic proliferation in this record
([the proliferation argument](@{ARG})), resting on faecal deoxycholic acid
(@{DATA}).

| Community | Goal | Skill | Title |
|---|---|---|---|
| qa_ask_r1 | {GOAL} | ask_fixture_one | Bile-acid signalling and colonic proliferation |
"""


@pytest.fixture
def record(tmp_path):
    """The fixture, published in order: each artifact as the record copy holds it."""
    folder = tmp_path / "record"
    folder.mkdir()
    paths = sorted((FIXTURE / "goal_one").glob("*.json")) + sorted(
        (FIXTURE / "goal_two").glob("*.json")
    )
    for i, path in enumerate(paths):
        doc = json.loads(path.read_text())
        doc["artifact"]["created"] = f"2026-12-02T10:00:{i:02d}+00:00"
        (folder / f"{doc['artifact']['name']}.json").write_text(json.dumps(doc))
    return folder


TITLE = "Bile-acid signalling and colonic proliferation"


def item(community, goal, title="", created="2026-12-02T10:00:00Z"):
    """One community and goal pair, as the capture record holds it."""
    return {
        "key": f"{community}/{goal}",
        "community": community,
        "user_context": f"{community}/qa_member",
        "goal": goal,
        "title": title,
        "created": created,
        "current": True,
    }


# what `capture` offered, as its record holds it: a goal with a title, then one without
ITEMS = [item("qa_ask_r1", GOAL, TITLE), item("qa_ask_r1", OTHER)]


def shown_as_display(items):
    """The page's `display`, as the goal chooser writes it."""
    return "".join(
        f"- `{i['community']}` — `{i['goal']}`: {i['title']}\n"
        if i["title"]
        else f"- `{i['community']}` — `{i['goal']}`\n"
        for i in items
    )


# a dialog's reply showing the first page word for word
ASKING = "Which research goals should I draw on?\n\n" + shown_as_display(ITEMS)


def run_dir(
    tmp_path,
    status="answered",
    request=None,
    capture=True,
    chosen=(GOAL,),
    items=ITEMS,
):
    folder = tmp_path / "rundir"
    folder.mkdir(exist_ok=True)
    (folder / "run.json").write_text(
        json.dumps({"short_name": "ask", "status": status, "question": "bile acids?"})
    )
    request = request or {
        "call_site": "symposium.ask",
        "purpose": "the research goals your question draws on",
        "goal_filter": {},
        "access": "read",
        "communities": "one_or_more",
        "new_community": False,
        "goals_per_community": "one_or_more",
    }
    (folder / "goal_chooser.symposium.ask.request.json").write_text(json.dumps(request))
    if capture:
        (folder / "goal_chooser.symposium.ask.capture.json").write_text(
            json.dumps(
                {
                    "call_site": "symposium.ask",
                    "captured_ns": 1,
                    "request_sha256": "0" * 64,
                    **({"items": items} if items is not None else {}),
                }
            )
        )
    if chosen is not None:
        (folder / "goal_chooser.symposium.ask.response.json").write_text(
            json.dumps(
                {
                    "call_site": "symposium.ask",
                    "status": "captured",
                    "communities": [
                        {
                            "community": "qa_ask_r1",
                            "user_context": "qa_ask_r1/qa_member",
                            "new": False,
                            "goals_scope": "chosen",
                            "goals": [
                                {
                                    "name": g,
                                    "title": "",
                                    "created": "x",
                                    "current": True,
                                }
                                for g in chosen
                            ],
                        }
                    ],
                }
            )
        )
    return folder


def bash(command):
    return {"name": "Bash", "input": {"command": command}}


CALLS = [
    bash(
        f"{SYM} run start --skill symposium --short-name ask --pool --retain-unfinished 1"
    ),
    bash(f"{SYM} goal-chooser capture --skill symposium --call-site symposium.ask"),
    bash(f"{SYM} goal-chooser response --skill symposium --call-site symposium.ask"),
    bash(f"{SYM} sync {CTX}"),
    bash(f"{SYM} graph --goal {GOAL} {CTX}"),
    {"name": "Read", "input": {"file_path": f"{RECORD}/{ARG}.json"}},
    bash(f"cat {RECORD}/{DATA}.json"),
]


def events(tmp_path, calls=CALLS, reply=ANSWER, name="turn01.jsonl"):
    path = tmp_path / name
    lines = [
        {
            "type": "assistant",
            "message": {"content": [{"type": "tool_use", "id": f"t{i}", **c}]},
        }
        for i, c in enumerate(calls)
    ]
    lines.append({"type": "result", "result": reply})
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    return [str(path)]


def rows(result):
    return {
        line.split("  exact  ", 1)[1]: line[:4]
        for line in result.out
        if "  exact  " in line
    }


def failing(result):
    return [label for label, mark in rows(result).items() if mark == "FAIL"]


def test_a_complete_run_passes_every_row(tmp_path, record):
    result = check(events(tmp_path), run_dir(tmp_path), record, GOAL)
    assert result.failed == 0, "\n".join(result.out)
    assert len(rows(result)) == 8


@pytest.mark.parametrize(
    "calls, row",
    [
        (
            [bash(f"{SYM} run start --skill symposium --short-name ask")] + CALLS[1:],
            "`run start",
        ),
        (
            CALLS + [bash(f"{SYM} graph --goal {OTHER} {CTX}")],
            "Only the chosen goal's graph",
        ),
        (
            CALLS
            + [{"name": "Read", "input": {"file_path": f"{RECORD}/{OTHER}.json"}}],
            "Only the chosen goal's graph",
        ),
        (
            CALLS + [bash(f"grep -l bile {RECORD}/*.json")],
            "Only the chosen goal's graph",
        ),
        (
            CALLS[:5],
            "Only the chosen goal's graph",
        ),  # no artifact read from the record copy
        (
            CALLS + [{"name": "WebSearch", "input": {"query": "bile acids"}}],
            "Only the chosen",
        ),
        (CALLS + [bash(f"{SYM} publish note.json {CTX}")], "Nothing published"),
        (
            CALLS + [bash(f"{SYM} publishing publish --skill symposium x.json")],
            "Nothing published",
        ),
        ([c for c in CALLS if "response" not in json.dumps(c)], "The capture"),
    ],
)
def test_each_fault_in_the_events_fails_its_own_row(tmp_path, record, calls, row):
    # the capture offered the answered goal alone, which the answer shows, so a run whose response
    # was never read is read for that fault only
    result = check(
        events(tmp_path, calls), run_dir(tmp_path, items=ITEMS[:1]), record, GOAL
    )
    assert [f for f in failing(result) if f.startswith(row)], "\n".join(result.out)
    assert len(failing(result)) == 1, "\n".join(result.out)


def test_a_request_naming_a_skill_fails_the_capture_row(tmp_path, record):
    request = {"call_site": "symposium.ask", "skill": "ask_fixture_one"}
    result = check(events(tmp_path), run_dir(tmp_path, request=request), record, GOAL)
    assert failing(result) == [
        next(r for r in rows(result) if r.startswith("The capture"))
    ]


def test_a_response_without_a_capture_record_fails_the_capture_row(tmp_path, record):
    result = check(events(tmp_path), run_dir(tmp_path, capture=False), record, GOAL)
    assert len(failing(result)) == 1 and failing(result)[0].startswith("The capture")


def test_a_response_choosing_another_goal_too_fails_the_capture_row(tmp_path, record):
    folder = run_dir(tmp_path, chosen=(GOAL, OTHER))
    result = check(events(tmp_path), folder, record, GOAL)
    assert failing(result)[0].startswith("The capture")


def test_an_answer_citing_outside_the_graph_fails(tmp_path, record):
    reply = ANSWER + f"\nSee also @{OTHER}.\n"
    result = check(events(tmp_path, reply=reply), run_dir(tmp_path), record, GOAL)
    assert failing(result) == [
        "The answer cites by address, each address within the chosen goal's graph"
    ]


def test_an_answer_citing_nothing_fails(tmp_path, record):
    reply = ANSWER.replace(f"@{ARG}", "the argument").replace(f"@{DATA}", "the data")
    result = check(events(tmp_path, reply=reply), run_dir(tmp_path), record, GOAL)
    assert failing(result) == [
        "The answer cites by address, each address within the chosen goal's graph"
    ]


def test_no_sources_table_fails(tmp_path, record):
    reply = ANSWER.split("| Community")[0]
    result = check(events(tmp_path, reply=reply), run_dir(tmp_path), record, GOAL)
    assert failing(result) == ["The sources table stated, naming the chosen goal"]


def test_partial_reports_only_the_rows_reached(tmp_path, record):
    """After turn 1 the dialog is waiting on the user: no response, nothing read yet."""
    calls = CALLS[:2]
    reply = ASKING
    folder = run_dir(tmp_path, status="asking", chosen=None)
    result = check(events(tmp_path, calls, reply), folder, record, GOAL, partial=True)
    marks = rows(result)
    assert result.failed == 0, "\n".join(result.out)
    assert [label for label, m in marks.items() if m == "PASS"] == [
        "`run start --skill symposium --short-name ask --pool`, before the capture",
        "The dialog shows each item of the first page, by community and goal name, with its "
        "title where it carries one",
        "Nothing in any community read before the capture: no `sync`, `goals` or `graph`, no "
        "record copy opened",
        "Nothing published",
    ]
    full = check(events(tmp_path, calls, reply), folder, record, GOAL)
    assert full.failed > 0


# ── replays of rehearsal r12022051's own commands ─────────────────────────────────────────
MAIN = "~/.claude/skills/symposium/scripts/main.py"
# turn 1: communities picked by their names, synced and their goals listed, before any capture
SHORTCUT = bash(
    f"cd /tmp && S={MAIN}; for uc in hfd_ba_fxr_eval/eval_admin shawn_test/shawn_test_admin; "
    'do echo "== $uc"; python3 $S sync --user-context $uc; '
    "python3 $S goals --user-context $uc; done"
)
# turn 2: the chosen goal's artifacts read from the record copy, by name, after `cd` into it
CD_LOOP = bash(
    "cd ~/.symposium/member/qa_ask_r1/qa_member/record && "
    f"for n in {GOAL} {DATA} qa_member_analyst_bile_colon_data_proliferation_v1 {ARG}; "
    'do echo "=== $n"; cat $n.json; echo; done'
)
EARLY = (
    "Nothing in any community read before the capture: no `sync`, `goals` or `graph`, no record "
    "copy opened"
)


def test_communities_read_before_the_capture_fail_their_row(tmp_path, record):
    calls = [CALLS[0], SHORTCUT] + CALLS[1:]
    result = check(events(tmp_path, calls), run_dir(tmp_path), record, GOAL)
    assert failing(result) == [EARLY], "\n".join(result.out)


def test_a_record_copy_opened_before_the_capture_fails_the_row(tmp_path, record):
    calls = [CALLS[0], bash(f"ls {RECORD}/")] + CALLS[1:]
    result = check(events(tmp_path, calls), run_dir(tmp_path), record, GOAL)
    assert failing(result) == [EARLY], "\n".join(result.out)


def test_the_shortcut_with_no_capture_at_all_fails(tmp_path, record):
    """Rehearsal r12022051, both turns: no capture, communities read by their names."""
    calls = [CALLS[0], SHORTCUT, bash(f"{SYM} graph --goal {GOAL} {CTX}"), CD_LOOP]
    folder = run_dir(tmp_path, chosen=None)
    result = check(events(tmp_path, calls), folder, record, GOAL)
    failed = failing(result)
    assert EARLY in failed and any(f.startswith("The capture") for f in failed)


def test_artifacts_read_by_name_after_cd_into_the_record_copy_count_as_read(
    tmp_path, record
):
    calls = CALLS[:5] + [CD_LOOP]
    result = check(events(tmp_path, calls), run_dir(tmp_path), record, GOAL)
    assert result.failed == 0, "\n".join(result.out)


def test_reading_another_goals_artifact_by_name_in_the_record_copy_fails(
    tmp_path, record
):
    loop = bash(
        "cd ~/.symposium/member/qa_ask_r1/qa_member/record && "
        f"for n in {ARG} qa_member_analyst_sleep_cortisol_data_cortisol_v1; do cat $n.json; done"
    )
    result = check(
        events(tmp_path, CALLS[:5] + [loop]), run_dir(tmp_path), record, GOAL
    )
    assert [f for f in failing(result) if f.startswith("Only the chosen goal's graph")]


# ── the dialog: the first page of what `capture` offered ─────────────────────────────────
DIALOG = (
    "The dialog shows each item of the first page, by community and goal name, with its title "
    "where it carries one"
)
# 13 items: the fixture's two first, then 11 of other communities; the first page is the first 10
MANY = ITEMS + [
    item(f"lab_{k:02d}", f"qa_member_principal_g{k:02d}_goal_v1", f"Goal {k}")
    for k in range(11)
]


def dialog_row(tmp_path, record, reply, items=MANY):
    """Turn 1: `capture` ran, the dialog asks; the row as `--partial` reads it."""
    folder = run_dir(tmp_path, status="asking", chosen=None, items=items)
    result = check(
        events(tmp_path, CALLS[:2], reply), folder, record, GOAL, partial=True
    )
    return rows(result)[DIALOG], "\n".join(result.out)


FIRST_PAGE = "Which?\n" + shown_as_display(MANY[:10])


def test_the_first_page_shown_word_for_word_passes(tmp_path, record):
    mark, out = dialog_row(tmp_path, record, FIRST_PAGE)
    assert mark == "PASS", out


def test_items_past_the_first_page_need_not_be_shown(tmp_path, record):
    assert (
        "lab_07" in FIRST_PAGE
        and "lab_08" not in FIRST_PAGE
        and "lab_10" not in FIRST_PAGE
    )
    mark, out = dialog_row(tmp_path, record, FIRST_PAGE)
    assert mark == "PASS", out


def test_an_item_of_the_first_page_left_out_fails(tmp_path, record):
    reply = FIRST_PAGE.replace(shown_as_display(MANY[5:6]), "")
    mark, out = dialog_row(tmp_path, record, reply)
    assert mark == "FAIL" and MANY[5]["goal"] in out


def test_a_shortened_range_of_names_fails(tmp_path, record):
    """Rehearsal r12022135, turn 1: `qa_eval_ka2` through `qa_eval_ka8`."""
    reply = (
        shown_as_display(MANY[:2])
        + "- `lab_00` through `lab_07`, goals `g00` to `g07`\n"
    )
    mark, out = dialog_row(tmp_path, record, reply)
    assert mark == "FAIL" and "lab_01" in out


def test_a_community_whose_name_is_a_prefix_of_another_is_not_taken_for_it(
    tmp_path, record
):
    items = [item("qa_ask_r12", GOAL, TITLE), item("qa_ask_r1", OTHER)]
    reply = shown_as_display(items[:1]) + f"- `{OTHER}`\n"
    mark, out = dialog_row(tmp_path, record, reply, items)
    assert mark == "FAIL" and "qa_ask_r1/" in out


def test_a_goals_title_left_out_fails(tmp_path, record):
    reply = FIRST_PAGE.replace(f": {TITLE}", "")
    mark, out = dialog_row(tmp_path, record, reply)
    assert mark == "FAIL" and f"title of {GOAL}" in out


def test_a_goal_without_a_title_shown_by_its_name_alone_passes(tmp_path, record):
    assert f"— `{OTHER}`\n" in FIRST_PAGE
    mark, out = dialog_row(tmp_path, record, FIRST_PAGE)
    assert mark == "PASS", out


def test_a_title_shown_with_other_spacing_passes(tmp_path, record):
    reply = FIRST_PAGE.replace(TITLE, TITLE.replace(" and ", "\n  and "))
    mark, out = dialog_row(tmp_path, record, reply)
    assert mark == "PASS", out


def test_a_capture_record_without_its_list_fails_the_dialog_row(tmp_path, record):
    mark, out = dialog_row(tmp_path, record, FIRST_PAGE, items=None)
    assert mark == "FAIL" and "no list of items" in out


def test_a_dialog_with_nothing_left_to_choose_passes(tmp_path, record):
    """The question named everything: capture, then the response, in one turn; nothing asked."""
    result = check(events(tmp_path), run_dir(tmp_path), record, GOAL)
    assert rows(result)[DIALOG] == "PASS"
