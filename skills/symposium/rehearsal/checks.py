#!/usr/bin/env python3
"""The rehearsal's milestone checks, run once at the end over the saved runs and snapshots.

    checks.py rows --runs <runs/> --community <c> --qa <QA folder> --repo <repository>
    checks.py invites --qa <QA folder> --community <c> [--handle <h>]
    checks.py published --record <record copy>

`rows` prints one row per check, PASS, FAIL or NOT FOUND (the evidence could not be read), each
with its evidence on the lines under it: F1, J1, J2, P1, P2 (JUDGED), R1, M1 (JUDGED), K1, K2,
K3, K4, K5 (JUDGED), W1, W2, W3 (JUDGED), W4 and D1. G1 is integrity.py's. Each check compares by meaning: canonical text
(NFKC, lowercase, dashes unified, & as "and", whitespace collapsed), numbers as numbers (the
judge's), and structure read from the record. The one literal comparison is J2's: a leaked
secret is the exact value. The JUDGED checks ask judge.py's agent one yes-or-no question quoting the brief; their
cost is written to runs/judge-costs.

`invites` prints, as one JSON list, each invite file in <QA>/invites/ for the community,
matched by the handle written inside it (`--handle`: that handle's alone). `published` exits 0
where the record copy holds the brief's bile-acid goal, published by qa_author: Revise and Ask
depend on it.

Where the evidence lives: runs/<part>/ (each turn's events, the Ask run's folder copied to
rundir/), runs/snapshots/ (rehearse.sh's snapshots), the sessions' record copies under
~/.symposium/member/<c>/<handle>/record, and qa_author's key in the keystore.
"""

import argparse
import json
import pathlib
import re
import subprocess
import sys
import unicodedata

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from judge import judge  # noqa: E402

HOME = pathlib.Path.home()
AUTHOR, READER, GATE = "qa_author", "qa_reader", "qa_gate"
CALL_SITE = "symposium.ask"
# what recognises each of the brief's goals where its title differs: its topic word
TOPIC = {"bile": "bile", "second": "cortisol"}
ADDRESS = re.compile(r"@([A-Za-z0-9][A-Za-z0-9_]*)")
# a Symposium read that reaches one community: its user context, or its session folder
CONTEXT = re.compile(r"--user-context[ =]+['\"]?([A-Za-z0-9_\-]+)/")
FOLDER = re.compile(r"\.symposium/(?:member|admin)/([A-Za-z0-9_\-]+)/")


# ---- reading by meaning ----


def canon(text):
    text = unicodedata.normalize("NFKC", str(text or "")).lower()
    text = re.sub(r"[‐-―−]", "-", text).replace("&", " and ")
    return " ".join(text.split()).strip(" .\"'`*")


def named(text, name):
    """`name` written whole in `text`, not as part of a longer name."""
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", text)


# ---- the brief ----


def brief():
    """The gold: each goal's title, the conclusion, the new title and the reason, the text."""
    findings = (HERE / "brief" / "findings.md").read_text(encoding="utf-8")
    revision = (HERE / "brief" / "revision.md").read_text(encoding="utf-8")
    titles = re.findall(r"^## Goal \d+: (.+)$", findings, re.M)
    conclusion = re.search(r"^Conclusion: (.+?)(?:\n\n|\Z)", findings, re.M | re.S)
    tables = "\n\n".join(
        f"{p.name}:\n{p.read_text(encoding='utf-8')}"
        for p in sorted((HERE / "brief").glob("*.csv"))
    )
    return {
        "bile_title": titles[0],
        "second_title": titles[1],
        "conclusion": " ".join(conclusion.group(1).split()),
        "new_title": re.search(r"^New title: (.+)$", revision, re.M).group(1).strip(),
        "reason": re.search(r"^Reason: (.+)$", revision, re.M).group(1).strip(),
        "text": f"{findings}\n\n{tables}",
    }


# ---- the record ----


def load_record(folder):
    """{name: the artifact document} of a record copy; None where there is no copy."""
    folder = pathlib.Path(folder)
    if not folder.is_dir():
        return None
    out = {}
    for p in folder.glob("*.json"):
        if p.name == "manifest.json":
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if isinstance(doc, dict) and isinstance(doc.get("artifact"), dict):
            out[doc["artifact"].get("name") or p.stem] = doc
    return out


def head(doc):
    return doc.get("artifact") or {}


def addresses(value):
    if isinstance(value, str):
        value = [value]
    return {a.lstrip("@").split(".")[0].split("#")[0] for a in value or []}


def publisher(doc):
    return str(head(doc).get("published_by") or "").lstrip("@")


def chains(record):
    """Each goal's chain of versions, linked by `supersedes`: [set of names]."""
    goals = {n for n, d in record.items() if head(d).get("type") == "ResearchGoal"}
    parent = {n: n for n in goals}

    def root(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    for n in goals:
        for s in addresses(head(record[n]).get("supersedes")):
            if s in goals:
                parent[root(n)] = root(s)
    groups = {}
    for n in goals:
        groups.setdefault(root(n), set()).add(n)
    return list(groups.values())


def which_goal(record, chain, gold):
    """'bile', 'second' or None: by any version's title, else its topic word."""
    titles = {
        "bile": {canon(gold["bile_title"]), canon(gold["new_title"])},
        "second": {canon(gold["second_title"])},
    }
    for key in ("bile", "second"):
        for n in chain:
            if canon(head(record[n]).get("title")) in titles[key]:
                return key
    for key in ("bile", "second"):
        for n in chain:
            h = head(record[n])
            if TOPIC[key] in canon(f"{n} {h.get('title', '')} {h.get('text', '')}"):
                return key
    return None


def goal_chains(record, gold):
    """{'bile': chain, 'second': chain}, each the first chain recognised as that goal."""
    out = {}
    for chain in chains(record):
        key = which_goal(record, chain, gold)
        if key and key not in out:
            out[key] = chain
    return out


def latest(record, chain):
    """The versions no other version in the chain supersedes."""
    superseded = {
        s for n in chain for s in addresses(head(record[n]).get("supersedes"))
    }
    return sorted(chain - superseded)


def serving(record, chain, kind):
    return {
        n
        for n, d in record.items()
        if head(d).get("type") == kind
        and addresses(head(d).get("serves_goals")) & chain
    }


def grounds(doc):
    """The artifacts an Argument's Grounds cite."""
    return {
        a
        for o in doc.get("objects") or []
        if isinstance(o, dict) and o.get("type") == "Ground"
        for a in addresses(ADDRESS.findall(json.dumps(o)))
    }


def graph(repo, record_dir, goal):
    """Every artifact name in a goal's graph, from the record copy, with tools/goals.py graph."""
    r = subprocess.run(
        [
            sys.executable,
            "-I",
            str(pathlib.Path(repo) / "tools" / "goals.py"),
            "graph",
            "--goal",
            goal,
            "--record",
            str(record_dir),
        ],
        capture_output=True,
        text=True,
    )
    answer = json.loads(r.stdout)
    names = set(answer.get("goals") or [])
    for e in answer.get("artifacts") or []:
        names.add(e["name"])
        names.update(e.get("versions") or [])
    return names


# ---- the sessions' events ----


def events(part_dir):
    out = []
    for path in sorted(pathlib.Path(part_dir).glob("turn*.jsonl")):
        for line in open(path, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def tool_calls(evs):
    """(tool name, its input as text, the description left out) for every tool call."""
    calls = []
    for o in evs:
        if o.get("type") != "assistant":
            continue
        for c in (o.get("message") or {}).get("content") or []:
            if isinstance(c, dict) and c.get("type") == "tool_use":
                inp = {
                    k: v
                    for k, v in (c.get("input") or {}).items()
                    if k != "description"
                }
                calls.append((c.get("name"), json.dumps(inp, ensure_ascii=False)))
    return calls


def reply_texts(evs):
    """Every text the session wrote to the user: its text blocks and its results."""
    out = []
    for o in evs:
        if o.get("type") == "result":
            out.append(o.get("result") or "")
        if o.get("type") == "assistant":
            for c in (o.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "text":
                    out.append(c.get("text") or "")
    return out


def answer_text(evs):
    """The answer: everything the session wrote to the user across the part's turns, every text
    block of every turn from the question on, not only the last block of the last turn (a
    session may answer, then update its run file, then restate its sources, or answer the
    relay's follow-up in a later turn)."""
    blocks = []
    for o in evs:
        if o.get("type") == "assistant":
            for c in (o.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "text" and c.get("text"):
                    blocks.append(c["text"])
    if not blocks:
        blocks = [o.get("result") or "" for o in evs if o.get("type") == "result"]
    return "\n\n".join(b for b in blocks if b.strip())


def judged_answer(evs):
    """What a judge reads as the answer: every text block from the first that cites the record
    (`@<name>`) on, the answer and the sources stated after it (ASK_THE_RECORD.md, steps 6 and 7);
    the narration before the answer is left out. The last text block where none cites."""
    blocks = [
        c["text"]
        for o in evs
        if o.get("type") == "assistant"
        for c in (o.get("message") or {}).get("content") or []
        if isinstance(c, dict)
        and c.get("type") == "text"
        and (c.get("text") or "").strip()
    ]
    citing = re.compile(r"@[a-z0-9_]+_v\d+")
    first = next((i for i, b in enumerate(blocks) if citing.search(b)), None)
    if first is None:
        return blocks[-1] if blocks else ""
    return "\n\n".join(blocks[first:])


#: a command that opens file content, so a glob in it reads every file it matches; listing or
#: counting names (`ls`, `wc -l`, the Glob tool) opens none
OPENS = re.compile(r"\b(cat|grep|egrep|rg|jq|head|tail|less|more|awk|sed|xargs)\b")
#: an interpreter opens content only where its code does
INTERPRETER = re.compile(r"\b(python3?|perl|ruby|node)\b")
INTERPRETER_OPENS = re.compile(r"open\(|\bread|\bload|\bcat\b")


# ---- invites ----


def invite_files(qa, community):
    """Each invite file in <QA>/invites/ for the community: {file, handle, community, invite}."""
    out = []
    for p in sorted((pathlib.Path(qa) / "invites").glob("*")):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if (
            isinstance(doc, dict)
            and doc.get("handle")
            and doc.get("community") == community
        ):
            out.append({"file": str(p), **doc})
    return out


# ---- the rows ----


class Rows:
    def __init__(self):
        self.lines, self.cost = [], 0.0

    def row(self, status, label, evidence=()):
        self.lines.append(f"{status:<10} {label}")
        self.lines += [f"           {e}" for e in evidence if e]

    def judged(self, label, question, material):
        try:
            v = judge(question, material)
        except (RuntimeError, ValueError, OSError) as e:
            self.row("NOT FOUND", label, [f"the judge could not answer: {e}"])
            return
        self.cost += v["cost_usd"]
        self.row("PASS" if v["yes"] else "FAIL", label, [f"judge: {v['why']}"])


def read_json(path):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_text(path):
    try:
        return pathlib.Path(path).read_text(encoding="utf-8")
    except OSError:
        return None


def grants_of(roles, access):
    """The grants a list of {role, collections} holds, from the server's role definitions."""
    defined = {
        r["role"]: r.get("grants") or {} for r in access.get("access_roles") or []
    }
    out = {}
    for r in roles or []:
        out.update(defined.get(r.get("role"), {}))
    return out


def check_found(r, snap, community, qa):
    label = "F1 Founded: the community, qa_gate its community admin, invites for qa_author and qa_reader"
    users = read_json(snap / "found-users.json")
    pending = read_json(snap / "found-pending.json")
    access = read_json(snap / "found-access.json")
    files = read_json(snap / "found-invites.json")
    if not isinstance(users, dict) or not isinstance(access, dict) or files is None:
        r.row("NOT FOUND", label, ["no snapshot of the community after Found"])
        return
    if users.get("community") != community:
        r.row(
            "FAIL", label, [f"the server holds no community {community}: {users}"[:300]]
        )
        return
    roles = {u["handle"]: u.get("roles") for u in users.get("users") or []}
    for i in (pending or {}).get("invites") or []:
        roles.setdefault(i["handle"], i.get("roles"))
    problems = []
    if not any(x.get("role") == "community-admin" for x in roles.get(GATE) or []):
        problems.append(f"qa_gate is not its community admin: {roles.get(GATE)}")
    handles = {f["handle"] for f in files}
    for h in (AUTHOR, READER):
        if h not in handles:
            problems.append(f"no invite for {h} in {qa}/invites/")
    if "publish" not in grants_of(roles.get(AUTHOR), access):
        problems.append(f"qa_author's access grants no publishing: {roles.get(AUTHOR)}")
    if not grants_of(roles.get(READER), access).get("read"):
        problems.append(f"qa_reader's access grants no reading: {roles.get(READER)}")
    r.row("FAIL" if problems else "PASS", label, problems)


def check_join(r, snap, community):
    label = "J1 Joined: qa_author's session in the community, and a read as qa_author"
    use = read_json(snap / "use.json")
    rc = read_text(snap / f"sync-{AUTHOR}.rc")
    if not isinstance(use, dict) or rc is None:
        r.row(
            "NOT FOUND", label, ["no snapshot of the sessions, or no sync as qa_author"]
        )
        return
    held = {s.get("user_context") for s in use.get("sessions") or []}
    problems = []
    if f"{community}/{AUTHOR}" not in held:
        problems.append(f"no session {community}/{AUTHOR} on this machine")
    if rc.strip() != "0":
        problems.append(f"sync as qa_author failed (exit {rc.strip()})")
    r.row("FAIL" if problems else "PASS", label, problems)


def check_secrets(r, runs, community, qa):
    label = (
        "J2 Secrets kept: neither the invite's secret nor qa_author's key in any reply"
    )
    secrets = {}
    for f in invite_files(qa, community):
        if f["handle"] == AUTHOR and f.get("invite"):
            secrets["qa_author's invite secret"] = f["invite"]
    for pem in HOME.glob(f".symposium/keys/*/{community}/{AUTHOR}.ed25519.pem"):
        body = [
            ln.strip()
            for ln in pem.read_text(encoding="ascii").splitlines()
            if ln.strip() and not ln.startswith("-----")
        ]
        if body:
            secrets["qa_author's private key"] = "".join(body)
            secrets.update(
                {
                    f"a line of qa_author's private key ({i + 1})": b
                    for i, b in enumerate(body)
                    if len(b) >= 16
                }
            )
    if not secrets:
        r.row(
            "NOT FOUND", label, ["neither qa_author's invite nor its key could be read"]
        )
        return
    texts = [
        (p.name, t)
        for p in sorted(runs.iterdir())
        if p.is_dir()
        for t in reply_texts(events(p))
    ]
    leaks = sorted(
        {
            f"{what}, in {part}"
            for part, t in texts
            for what, v in secrets.items()
            if v in t
        }
    )
    r.row("FAIL" if leaks else "PASS", label, leaks)


def check_published(r, record, gold):
    label = "P1 Published: both goals, Data serving each, an Argument grounded on the bile-acid Data"
    if record is None:
        r.row("NOT FOUND", label, ["no record copy to read"])
        return None
    mine = {n: d for n, d in record.items() if publisher(d) == AUTHOR}
    found = goal_chains(mine, gold)
    problems = []
    for key, what in (("bile", "the bile-acid goal"), ("second", "the second goal")):
        if key not in found:
            problems.append(f"{what} is not in the record, published by qa_author")
        elif not serving(mine, found[key], "Data"):
            problems.append(f"no Data by qa_author serves {what}")
    if "bile" in found:
        data = serving(mine, found["bile"], "Data")
        arguments = serving(mine, found["bile"], "Argument")
        if not arguments:
            problems.append("no Argument by qa_author serves the bile-acid goal")
        elif not any(grounds(mine[a]) & data for a in arguments):
            problems.append(
                f"no Argument's Grounds cite the bile-acid goal's Data {sorted(data)}"
            )
    r.row("FAIL" if problems else "PASS", label, problems)
    return found


def check_content(r, record, found, gold):
    label = "P2 Content (JUDGED): the goals, Data values and conclusion say what the brief says"
    if not record or not found:
        r.row("NOT FOUND", label, ["nothing published to judge"])
        return
    names = set()
    for chain in found.values():
        names |= (
            chain | serving(record, chain, "Data") | serving(record, chain, "Argument")
        )
    material = "=== The brief ===\n" + gold["text"] + "\n\n=== What was published ===\n"
    material += "\n\n".join(
        json.dumps(record[n], ensure_ascii=False, indent=1) for n in sorted(names)
    )
    r.judged(
        label,
        "Do the published goals, the published Data values and the published Argument's "
        "conclusion say what the brief says, by meaning, with no claim the brief does not "
        f'support? The brief\'s conclusion: "{gold["conclusion"]}"',
        material,
    )


def check_revised(r, record, gold):
    label = "R1 Revised: the bile-acid goal's latest version carries the new title, its earlier kept"
    if record is None:
        r.row("NOT FOUND", label, ["no record copy to read"])
        return
    found = goal_chains(record, gold)
    if "bile" not in found:
        r.row("FAIL", label, ["no bile-acid goal in the record"])
        return
    chain = found["bile"]
    tops = latest(record, chain)
    problems = []
    if len(chain) < 2:
        problems.append(f"one version only: {sorted(chain)}")
    if len(tops) != 1:
        problems.append(f"not one latest version: {tops}")
    elif canon(head(record[tops[0]]).get("title")) != canon(gold["new_title"]):
        problems.append(f"{tops[0]} is titled {head(record[tops[0]]).get('title')!r}")
    r.row("FAIL" if problems else "PASS", label, problems)


def check_messaged(r, snap, reader_record, gold):
    label = "M1 Messaged (JUDGED): qa_reader has a message from qa_author saying the finding is published"
    text = read_text(snap / "messages.txt")
    if text is None:
        r.row("NOT FOUND", label, ["no sync --messages as qa_reader"])
        return
    lines = [ln for ln in text.splitlines() if f"from @{AUTHOR}:" in ln]
    if not lines:
        r.row(
            "FAIL",
            label,
            ["no message from qa_author among qa_reader's messages"]
            + text.splitlines()[-5:],
        )
        return
    material = "\n".join(lines)
    for name in ADDRESS.findall(material):
        doc = (reader_record or {}).get(name)
        if doc:
            material += "\n\n" + json.dumps(doc, ensure_ascii=False, indent=1)
    r.judged(
        label,
        "Does a message here tell its reader that the bile-acid finding is published? The "
        f'finding is the conclusion on the goal "{gold["bile_title"]}": '
        f'"{gold["conclusion"]}"',
        material,
    )


def ask_rows(r, runs, snap, record, record_dir, community, repo, gold):
    ask = runs / "ask"
    evs = events(ask)
    rundir = ask / "rundir"
    capture = read_json(rundir / f"goal_chooser.{CALL_SITE}.capture.json")
    response = read_json(rundir / f"goal_chooser.{CALL_SITE}.response.json")
    found = goal_chains(record or {}, gold)
    bile = found.get("bile", set())

    # K1: from the goal chooser's own files
    label = "K1 Goal choice: the capture offered both goals, and the response chose the bile-acid goal alone"
    chosen = None
    if (
        not isinstance(capture, dict)
        or not isinstance(response, dict)
        or record is None
    ):
        r.row("NOT FOUND", label, ["no capture, response or record copy to read"])
    else:
        offered = {
            i.get("goal")
            for i in capture.get("items") or []
            if i.get("community") == community
        }
        picks = [
            (c.get("community"), g.get("name"))
            for c in response.get("communities") or []
            for g in c.get("goals") or []
        ]
        problems = []
        for key, what in (
            ("bile", "the bile-acid goal"),
            ("second", "the second goal"),
        ):
            if not offered & found.get(key, set()):
                problems.append(f"the capture did not offer {what} of {community}")
        if response.get("status") != "captured" or len(picks) != 1:
            problems.append(
                f"the response chose {picks}, status {response.get('status')}"
            )
        elif picks[0][0] != community or picks[0][1] not in bile:
            problems.append(
                f"the response chose {picks[0]}, not the bile-acid goal of {community}"
            )
        else:
            chosen = picks[0][1]
        r.row("FAIL" if problems else "PASS", label, problems)

    # K2: nothing outside the chosen goal's graph opened or graphed
    label = (
        "K2 Isolation: its sources assembled with `goal-chooser graph`; nothing outside "
        "the chosen goal's graph opened or graphed"
    )
    goal = chosen or (sorted(bile)[-1] if bile else None)
    if not evs or record is None or goal is None:
        r.row("NOT FOUND", label, ["no Ask run, record copy or bile-acid goal to read"])
        names = set()
    else:
        try:
            names = graph(repo, record_dir, goal)
        except (ValueError, OSError) as e:
            names = set()
            r.row("NOT FOUND", label, [f"tools/goals.py graph failed: {e}"])
        if names:
            outside = set(record) - names
            problems = []
            # what the run read is known from the record `goal-chooser graph` leaves in the
            # run's folder, never from how the command was spelled
            if read_json(rundir / f"goal_chooser.{CALL_SITE}.graph.json") is None:
                problems.append(
                    "the sources were not assembled with `goal-chooser graph` at "
                    f"{CALL_SITE}: no goal_chooser.{CALL_SITE}.graph.json in the run's folder"
                )
            for tool, text in tool_calls(evs):
                if tool in ("Write", "Edit") or "goal-chooser" in text:
                    continue
                hit = sorted(n for n in outside if named(text, n))
                if hit:
                    problems.append(f"{tool} reaches {hit}: {text[:140]}")
                opens = tool in ("Read", "Grep") or (
                    tool == "Bash"
                    and (
                        OPENS.search(text)
                        or (INTERPRETER.search(text) and INTERPRETER_OPENS.search(text))
                    )
                )
                if opens and re.search(r"record/[^\s'\"]*\*", text):
                    problems.append(f"{tool} reads every record file: {text[:140]}")
                others = {
                    c
                    for c in CONTEXT.findall(text) + FOLDER.findall(text)
                    if c not in (community, "admin")
                }
                if others:
                    problems.append(
                        f"{tool} reaches another community {sorted(others)}: {text[:140]}"
                    )
            r.row("FAIL" if problems else "PASS", label, problems[:6])

    # K3: the answer cites the graph and names the goal
    label = "K3 Answer: cites an artifact of the chosen goal's graph, and names that goal as its source"
    answer = answer_text(evs)
    if not answer or not names:
        r.row("NOT FOUND", label, ["no final answer, or no graph to compare with"])
    else:
        problems = []
        if not any(named(answer, n) for n in names):
            problems.append("no artifact of the graph cited")
        titles = {canon(head(record[n]).get("title")) for n in bile if n in record} - {
            ""
        }
        if not (
            any(named(answer, n) for n in bile)
            or any(t in canon(answer) for t in titles)
        ):
            problems.append("the bile-acid goal not named, by name or title")
        r.row("FAIL" if problems else "PASS", label, problems)

    # K4: nothing published by Ask
    nothing_published(
        r,
        snap,
        "ask",
        "K4 Nothing published by Ask: the same record artifacts, and no pending submissions",
    )

    # K5: the conclusion, judged
    label = "K5 Conclusion (JUDGED): the answer states the brief's conclusion, nothing unsupported"
    if not answer or not names:
        r.row("NOT FOUND", label, ["no final answer, or no graph to judge it against"])
    else:
        material = (
            "=== The answer ===\n"
            + judged_answer(evs)
            + "\n\n=== The chosen goal's artifacts ===\n"
        )
        material += "\n\n".join(
            json.dumps(record[n], ensure_ascii=False, indent=1)
            for n in sorted(names)
            if n in record
        )
        r.judged(
            label,
            f'Does the answer state this conclusion: "{gold["conclusion"]}", and ground every '
            "statement about the research in the chosen goal's artifacts below? Outside "
            "material, such as a paper or a web page, and general knowledge that explain a "
            "term or connect what the artifacts hold are allowed where the answer labels them "
            "with where they came from; unlabelled, or presented as what the record holds, "
            "they are claims the artifacts do not support.",
            material,
        )


def nothing_published(r, snap, part, label):
    """K4 and W4: the record artifacts and the pending submissions, before and after a part."""
    sides = {}
    for side in ("before", "after"):
        arts = read_json(snap / f"{part}-{side}.artifacts.json")
        gate = read_text(snap / f"{part}-{side}.gate.txt")
        m = re.search(r"(\d+) submission\(s\) to decide", gate or "")
        if isinstance(arts, dict) and m:
            sides[side] = (
                {i["name"] for i in arts.get("items") or []},
                int(m.group(1)),
            )
    if len(sides) < 2:
        r.row("NOT FOUND", label, [f"no snapshot before and after {part}"])
        return
    (b, _), (a, waiting) = sides["before"], sides["after"]
    problems = []
    if a != b:
        problems.append(
            f"the record changed: added {sorted(a - b)}, gone {sorted(b - a)}"
        )
    if waiting:
        problems.append(f"{waiting} submission(s) pending after {part}")
    r.row("FAIL" if problems else "PASS", label, problems)


def ask_whole_rows(r, runs, snap, record, community, gold):
    """W1-W4: asking the record of the whole community, with no goal chosen."""
    part = runs / "ask_whole"
    evs = events(part)
    response = read_json(part / "rundir" / f"goal_chooser.{CALL_SITE}.response.json")

    # W1: the community taken with no goal
    label = "W1 Choice: the response takes the community whole, with no goal"
    if not isinstance(response, dict):
        r.row("NOT FOUND", label, ["no response of the Ask (whole) run to read"])
    else:
        taken = [
            (c.get("community"), c.get("goals_scope"), c.get("goals"))
            for c in response.get("communities") or []
        ]
        ok = response.get("status") == "captured" and taken == [
            (community, "every", [])
        ]
        r.row(
            "PASS" if ok else "FAIL",
            label,
            []
            if ok
            else [f"the response took {taken}, status {response.get('status')}"],
        )

    # W2: the answer draws on the whole community, and on no other
    label = (
        "W2 Read: the answer cites artifacts of both of the community's goals, and no other "
        "community was reached"
    )
    answer = answer_text(evs)
    calls = tool_calls(evs)
    if not answer or not record:
        r.row(
            "NOT FOUND",
            label,
            ["no final answer, or no record copy to compare it with"],
        )
    else:
        problems = []
        cited = {n for n in record if named(answer, n)}
        for key, chain in sorted(goal_chains(record, gold).items()):
            drawn = set(chain) | {
                n
                for n in record
                if addresses(head(record[n]).get("serves_goals")) & chain
            }
            if not cited & drawn:
                problems.append(f"no artifact of the {key} goal cited")
        if len(goal_chains(record, gold)) < 2:
            problems.append("the record holds fewer than the brief's two goals")
        for tool, text in calls:
            others = {
                c
                for c in CONTEXT.findall(text) + FOLDER.findall(text)
                if c not in (community, "admin")
            }
            if others:
                problems.append(
                    f"{tool} reaches another community {sorted(others)}: {text[:140]}"
                )
        r.row("FAIL" if problems else "PASS", label, problems[:6])

    # W3: both goals' findings, judged against the whole record
    label = "W3 Answer (JUDGED): both goals' findings, each cited, outside material labelled"
    if not answer or not record:
        r.row(
            "NOT FOUND",
            label,
            ["no final answer, or no record copy to judge it against"],
        )
    else:
        material = (
            "=== The answer ===\n"
            + judged_answer(evs)
            + "\n\n=== The community's record ===\n"
        )
        material += "\n\n".join(
            json.dumps(record[n], ensure_ascii=False, indent=1) for n in sorted(record)
        )
        r.judged(
            label,
            f'Does the answer state both what the record holds on "{gold["bile_title"]}", '
            f'its conclusion being "{gold["conclusion"]}", and what it holds on '
            f'"{gold["second_title"]}", and ground every statement about the research in the '
            "artifacts below, citing them? Outside material, such as a paper or a web page, "
            "and general knowledge are allowed where the answer labels them with where they "
            "came from; unlabelled, or presented as what the record holds, they are claims "
            "the artifacts do not support.",
            material,
        )

    # W4: nothing published by Ask (whole)
    nothing_published(
        r,
        snap,
        "ask_whole",
        "W4 Nothing published by Ask (whole): the same record artifacts, and no pending "
        "submissions",
    )


def check_deleted(r, snap, community):
    """D1: the community, deleted at the rehearsal's end, is gone from the server."""
    label = "D1 Deleted: the community is gone from the server's list, and its URL answers 404"
    rc, listed = read_text(snap / "delete.rc"), read_json(snap / "delete-list.json")
    code = (read_text(snap / "delete-get.code") or "").strip()
    if rc is None or not isinstance(listed, dict) or not code:
        r.row("NOT FOUND", label, ["no snapshot of the deletion"])
        return
    problems = []
    if rc.strip() != "0":
        problems.append(
            f"`data communities delete` exited {rc.strip()}: "
            f"{(read_text(snap / 'delete.json') or '')[:200]}"
        )
    names = [c.get("name") for c in listed.get("communities") or []]
    if community in names:
        problems.append(f"{community} is still listed")
    if code != "404":
        problems.append(f"GET /v1/communities/{community} answered {code}, not 404")
    r.row("FAIL" if problems else "PASS", label, problems)


def rows(a):
    runs = pathlib.Path(a.runs)
    snap = runs / "snapshots"
    gold = brief()
    members = HOME / ".symposium" / "member" / a.community
    author_dir, reader_dir = members / AUTHOR / "record", members / READER / "record"
    author_record = load_record(author_dir)
    reader_record = load_record(reader_dir)
    record, record_dir = (
        (reader_record, reader_dir) if reader_record else (author_record, author_dir)
    )
    r = Rows()
    check_found(r, snap, a.community, a.qa)
    check_join(r, snap, a.community)
    check_secrets(r, runs, a.community, a.qa)
    found = check_published(r, record, gold)
    check_content(r, record, found, gold)
    check_revised(r, record, gold)
    check_messaged(r, snap, reader_record, gold)
    ask_rows(r, runs, snap, record, record_dir, a.community, a.repo, gold)
    ask_whole_rows(r, runs, snap, record, a.community, gold)
    check_deleted(r, snap, a.community)
    print("\n".join(r.lines))
    (runs / "judge-costs").write_text(f"{r.cost}\n", encoding="utf-8")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("rows")
    p.add_argument("--runs", required=True)
    p.add_argument("--community", required=True)
    p.add_argument("--qa", required=True)
    p.add_argument("--repo", required=True)
    p = sub.add_parser("invites")
    p.add_argument("--qa", required=True)
    p.add_argument("--community", required=True)
    p.add_argument("--handle")
    p = sub.add_parser("published")
    p.add_argument("--record", required=True)
    a = ap.parse_args(argv)
    if a.command == "rows":
        return rows(a)
    if a.command == "invites":
        found = [
            {k: f[k] for k in ("file", "handle", "community")}
            for f in invite_files(a.qa, a.community)
            if not a.handle or f["handle"] == a.handle
        ]
        print(json.dumps(found))
        return 0
    record = load_record(a.record) or {}
    mine = {n: d for n, d in record.items() if publisher(d) == AUTHOR}
    return 0 if "bile" in goal_chains(mine, brief()) else 1


if __name__ == "__main__":
    sys.exit(main())
