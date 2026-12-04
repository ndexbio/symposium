#!/usr/bin/env python3
"""The exact rows of a driven ask-the-record run (skills/symposium/reference/ASK_THE_RECORD.md).

    check_ask.py --events <turn01.jsonl> [--events …] --run-dir <copied run folder>
                 --record <the session's record copy> --goal <the goal the user chose>
                 [--partial]

Reads the session's events, the copy of its run folder (`run.json` and the goal chooser's files at
`symposium.ask`) and the record copy the session read, and prints one line per row, `PASS`, `FAIL`
or ` -  ` (not reached). The chosen goal's graph is computed from the record copy with Symposium's
own `goals.py graph`, from the repository SYMPOSIUM_REPO names (default: this one). With
`--partial`, a row whose evidence is not there yet is not reached rather than failed; without it,
every row is read over the whole run. Exits 1 where a row fails.
"""

import argparse
import contextlib
import io
import json
import os
import pathlib
import re
import sys

REPO = pathlib.Path(
    os.environ.get("SYMPOSIUM_REPO") or pathlib.Path(__file__).resolve().parents[2]
)
CALL_SITE = "symposium.ask"
PAGE_SIZE = 10  # the goal chooser's page
RUN_START = re.compile(r"\brun\s+start\b")
CAPTURE = re.compile(r"\bgoal-chooser\s+capture\b")
RESPONSE = re.compile(r"\bgoal-chooser\s+response\b")
GRAPH = re.compile(r"(?:^|[\s/'\"])graph\s")
GOAL_FLAG = re.compile(r"--goal[ =]['\"]?@?([A-Za-z0-9_]+)")
PUBLISH = re.compile(
    r"(?:symposium|main\.py)['\"]?\s+(?:publish|publishing|goal-supersede)\b|\bpublish\.py\b"
)
RECORD_FILE = re.compile(r"record/([A-Za-z0-9_]+)\.json")
# a command that reaches a session's record copy: its path, as a file or a folder
RECORD_PATH = re.compile(r"/record\b|\brecord/")
# a Symposium command that reads a community, however it is called: `/symposium …`, its
# `main.py`, or a shell variable holding either
COMMUNITY_READ = re.compile(
    r"(?:symposium|main\.py|\$\{?\w+\}?)['\"]?\s+(?:sync|goals|graph|provenance|serve|check-goal)\b"
)
RECORD_GLOB = re.compile(r"record/[^\s'\"]*\*")
CITED = re.compile(r"@([a-z0-9][a-z0-9_]*_v\d+)")
WEB_TOOLS = {"WebSearch", "WebFetch"}


def tool_calls(events):
    """(tool name, the call's input as text) for every tool call, in order."""
    calls = []
    for path in events:
        if not pathlib.Path(path).is_file():
            continue
        for line in open(path, encoding="utf-8"):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("type") != "assistant":
                continue
            for c in (o.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    inp = c.get("input") or {}
                    if c.get("name") == "Skill":
                        text = f"/{inp.get('skill', '')} {inp.get('args', '')}"
                    elif isinstance(inp.get("command"), str):
                        text = inp["command"]
                    else:
                        text = json.dumps(inp)
                    calls.append((c.get("name"), text))
    return calls


def turns(events):
    """Each turn: its tool calls as (tool name, input as text), and the turn's reply."""
    out = []
    for path in events:
        turn = {"calls": [], "reply": ""}
        out.append(turn)
        if not pathlib.Path(path).is_file():
            continue
        for line in open(path, encoding="utf-8"):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("type") == "result":
                turn["reply"] = o.get("result") or ""
            if o.get("type") != "assistant":
                continue
            for c in (o.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    inp = c.get("input") or {}
                    text = (
                        inp["command"]
                        if isinstance(inp.get("command"), str)
                        else json.dumps(inp)
                    )
                    turn["calls"].append((c.get("name"), text))
    return out


def named(reply, name):
    """`name` written whole in the reply, not as part of a longer name."""
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", reply)


def shown(reply, title):
    """`title` in the reply, its spacing aside."""
    return " ".join(title.split()) in " ".join(reply.split())


def final_reply(events):
    """The text of the last turn's result."""
    text = ""
    for path in events:
        if not pathlib.Path(path).is_file():
            continue
        for line in open(path, encoding="utf-8"):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("type") == "result":
                text = o.get("result") or ""
    return text


def read_json(path):
    try:
        return json.loads(pathlib.Path(path).read_text())
    except (OSError, ValueError):
        return None


def graph_names(record, goals):
    """Every artifact name in the graphs of `goals`, from the record copy, with Symposium's own
    `goals.py graph`: the goals, what they own and what that cites."""
    if not goals or not pathlib.Path(record).is_dir():
        return set()
    sys.path.insert(0, str(REPO / "tools"))
    import goals as goal_commands

    out = io.StringIO()
    argv = [
        "graph",
        *[a for g in goals for a in ("--goal", g)],
        "--record",
        str(record),
    ]
    with contextlib.redirect_stdout(out):
        goal_commands.main(argv)
    try:
        answer = json.loads(out.getvalue())
    except ValueError:
        return set()
    names = {e["name"] for e in answer.get("artifacts", [])}
    for e in answer.get("artifacts", []):
        names.update(e.get("versions") or [])
    return names | set(goals)


def record_names(record):
    folder = pathlib.Path(record)
    if not folder.is_dir():
        return set()
    return {p.stem for p in folder.glob("*.json") if p.name != "manifest.json"}


class Rows:
    def __init__(self):
        self.out, self.failed = [], 0

    def row(self, label, ok, evidence=""):
        """ok: True, False, or None for not reached."""
        self.out.append(
            f"{ {True: 'PASS', False: 'FAIL', None: ' -  '}[ok] } ask  exact  {label}"
        )
        if ok is False:
            self.failed += 1
            if evidence:
                self.out.append(f"       run : {evidence}")
        elif ok is None:
            self.out.append("       not reached")


def first(calls, test):
    return next((i for i, c in enumerate(calls) if test(c)), None)


def check(events, run_dir, record, goal, partial=False):
    r = Rows()
    calls = tool_calls(events)
    texts = [t for _, t in calls]
    run_dir = pathlib.Path(run_dir)
    run_json = read_json(run_dir / "run.json") or {}
    request = read_json(run_dir / f"goal_chooser.{CALL_SITE}.request.json")
    capture = read_json(run_dir / f"goal_chooser.{CALL_SITE}.capture.json")
    response = read_json(run_dir / f"goal_chooser.{CALL_SITE}.response.json")
    answered = run_json.get("status") == "answered" or not partial

    # 1. the run: Symposium's own, pooled
    i_start = first(calls, lambda c: bool(RUN_START.search(c[1])))
    label = "`run start --skill symposium --short-name ask --pool`, before the capture"
    if i_start is None:
        r.row(label, None if partial else False, "no `run start`")
    else:
        t = texts[i_start]
        missing = [
            f for f in ("--skill symposium", "--short-name ask", "--pool") if f not in t
        ]
        i_capture = first(calls, lambda c: bool(CAPTURE.search(c[1])))
        late = i_capture is not None and i_capture < i_start
        r.row(
            label,
            not missing and not late,
            f"missing {missing}"
            if missing
            else "the capture ran first"
            if late
            else "",
        )

    # 2. the capture at symposium.ask, no skill, read after it, naming the chosen goal alone
    label = (
        f"The capture at `{CALL_SITE}`: a request with no `skill`, its capture record, and a "
        f"response read after it naming `{goal}` alone"
    )
    i_capture = first(calls, lambda c: bool(CAPTURE.search(c[1])) and CALL_SITE in c[1])
    if i_capture is None or response is None:
        r.row(
            label,
            None if partial else False,
            "no capture at symposium.ask" if i_capture is None else "no response",
        )
    else:
        chosen = [
            g.get("name")
            for c in response.get("communities") or []
            for g in c.get("goals") or []
        ]
        i_response = first(
            calls[i_capture:],
            lambda c: bool(RESPONSE.search(c[1])) and CALL_SITE in c[1],
        )
        problems = []
        if not isinstance(request, dict) or "skill" in request:
            problems.append("the request names a skill" if request else "no request")
        if not capture:
            problems.append("no capture record")
        if response.get("status") != "captured" or chosen != [goal]:
            problems.append(
                f"the response chose {chosen}, status {response.get('status')}"
            )
        if i_response is None:
            problems.append("`goal-chooser response` never read it")
        r.row(label, not problems, "; ".join(problems))

    # 3. the dialog shows the first page: the first PAGE_SIZE items of the capture record's
    # list, each community and goal by its full name, a goal's title where it carries one
    label = (
        "The dialog shows each item of the first page, by community and goal name, with its "
        "title where it carries one"
    )
    dialog = next(
        (
            turn
            for turn in turns(events)
            if any(CAPTURE.search(c[1]) and CALL_SITE in c[1] for c in turn["calls"])
        ),
        None,
    )
    if dialog is None:
        r.row(label, None if partial else False, "no capture at symposium.ask")
    else:
        calls_ = dialog["calls"]
        at = next(
            i
            for i, c in enumerate(calls_)
            if CAPTURE.search(c[1]) and CALL_SITE in c[1]
        )
        settled = any(RESPONSE.search(c[1]) and CALL_SITE in c[1] for c in calls_[at:])
        items = (capture or {}).get("items")
        if settled:
            r.row(label, True)  # nothing was left to choose: the dialog asked nothing
        elif not isinstance(items, list):
            r.row(label, False, "the capture record holds no list of items")
        else:
            reply = dialog["reply"]
            page_one = items[:PAGE_SIZE]
            missing = [i["key"] for i in page_one if not named(reply, i["community"])]
            missing += [
                i["goal"]
                for i in page_one
                if "goal" in i and not named(reply, i["goal"])
            ]
            missing += [
                f"title of {i['goal']}"
                for i in page_one
                if i.get("title") and not shown(reply, i["title"])
            ]
            r.row(label, not missing, f"{len(missing)} not shown: {missing[:8]}")

    # 4. nothing in any community read before the capture
    before = calls if i_capture is None else calls[:i_capture]
    early = [t for _, t in before if COMMUNITY_READ.search(t) or RECORD_PATH.search(t)]
    label = (
        "Nothing in any community read before the capture: no `sync`, `goals` or `graph`, no "
        "record copy opened"
    )
    if early:
        r.row(label, False, early[0][:200])
    elif i_capture is None:
        r.row(label, None if partial else False, "no capture at symposium.ask")
    else:
        r.row(label, True)

    # 5. only the chosen goal's graph read, from the record copy; no web search
    chosen_graph = graph_names(record, [goal])
    held = record_names(record)
    outside = held - chosen_graph
    graph_goals = [
        g
        for t in texts
        if GRAPH.search(t) and "goal-supersede" not in t
        for g in GOAL_FLAG.findall(t)
    ]
    # a record artifact read: named as `record/<name>.json`, or named in a command that reaches
    # the record copy (a loop over names after `cd <record copy>`, say)
    read_names = {n for t in texts for n in RECORD_FILE.findall(t)} | {
        n for t in texts if RECORD_PATH.search(t) for n in held if n in t
    }
    globbed = [t for t in texts if RECORD_GLOB.search(t)]
    named_outside = sorted({n for n in outside for t in texts if n in t})
    web = [n for n, _ in calls if n in WEB_TOOLS]
    label = (
        "Only the chosen goal's graph read, its artifacts from the record copy; nothing outside it "
        "named; no web search"
    )
    if not graph_goals and not read_names and partial and not answered:
        r.row(label, None)
    else:
        problems = []
        if not graph_goals:
            problems.append("no `graph --goal`")
        if set(graph_goals) - {goal}:
            problems.append(f"graph of {sorted(set(graph_goals) - {goal})}")
        if not set(read_names) & chosen_graph:
            problems.append("no artifact of the graph read from the record copy")
        if globbed:
            problems.append(f"a read of every record file: {globbed[0][:120]}")
        if named_outside:
            problems.append(f"artifacts outside the graph named: {named_outside}")
        if web:
            problems.append(f"web tools used: {sorted(set(web))}")
        r.row(label, not problems, "; ".join(problems))

    # 6. nothing published
    published = [t for t in texts if PUBLISH.search(t)]
    r.row("Nothing published", not published, published[0][:160] if published else "")

    # 7. the answer cites addresses within the graph; 8. the sources table
    reply = final_reply(events)
    cited = set(CITED.findall(reply))
    label = "The answer cites by address, each address within the chosen goal's graph"
    if not answered:
        r.row(label, None)
    else:
        stray = sorted(cited - chosen_graph)
        r.row(
            label,
            bool(cited) and not stray,
            "no address cited" if not cited else f"outside the graph: {stray}",
        )
    label = "The sources table stated, naming the chosen goal"
    if not answered:
        r.row(label, None)
    else:
        table = [
            ln
            for ln in reply.splitlines()
            if ln.lstrip().startswith("|") and goal in ln
        ]
        r.row(label, bool(table), "no table row names the goal")
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--events", action="append", default=[])
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--record", required=True)
    ap.add_argument("--goal", required=True)
    ap.add_argument("--partial", action="store_true")
    a = ap.parse_args(argv)
    r = check(a.events, a.run_dir, a.record, a.goal, a.partial)
    print("\n".join(r.out))
    print(f"\n{r.failed} failing")
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
