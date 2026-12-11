#!/usr/bin/env python3
"""The relay standing in for the user: draft the user's answer to a rehearsal run's last reply.

    answer.py --part <part> --reply <turnNN.reply.md> --context <the run's facts>
              --fact <name>=<value> ... --out <next prompt file>

A separate headless agent, with no tools, no MCP server and no user settings, in an empty folder,
reads the conversation so far (each `turnNN.prompt.md` and `turnNN.reply.md` beside --reply),
the session's last reply, and the part's sections of answers.md with the run's facts written in
(`{{<fact>}}`, from --fact), and answers each question the reply asks, by the decision that
decides it. It returns one item per question: `{question, key, answer}`. The items are put
together here; a key that names no decision is dropped, and its question is unlisted. Each keyed
answer is held to its decision's words (canonical form): where words are left out the agent is
asked once more, and what is still left out is reported as `drift`. Prints one JSON object:
{"done", "keys", "answer", "unlisted", "drift", "cost_usd"}; writes the answer to --out unless
done. judge.py and verdict.py ask their agents through ask().
"""

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unicodedata

HERE = pathlib.Path(__file__).resolve().parent

FACT = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
STAGED = "[staged]"
#: the tools a headless harness agent may have: none. EndConversation may remain listed (the CLI
#: keeps it where `--tools ""` is given); anything else in the init event's list stops the call
ALLOWED_TOOLS = {"EndConversation"}
#: replies older than this many are cut to the part that asks the user something
FULL_REPLIES = 3


def yes(value):
    """A yes or no by its meaning: true, or the word true or yes, whatever its case; anything
    else, the word false included, is no."""
    return value is True or (
        isinstance(value, str) and value.strip().lower() in ("true", "yes")
    )


def strip_trailer(text):
    """A reply without drive.sh's closing `[turns: … ]` line."""
    return re.sub(r"\n*\[turns:[^\n]*\]\s*$", "", text).rstrip() + "\n"


def canon_words(text):
    """The words of a text in canonical form: Unicode normalised, lowercase, Markdown marks and
    punctuation aside, every dash a hyphen."""
    t = unicodedata.normalize("NFKC", str(text or "")).lower()
    t = re.sub(r"[‐-―−]", "-", t).replace("&", " and ")
    return re.findall(r"[a-z0-9]+(?:[.'/-][a-z0-9]+)*", t)


def contains(text, phrase):
    """Whether `text` holds `phrase`, word for word, in canonical form."""
    t, p = " ".join(canon_words(text)), " ".join(canon_words(phrase))
    return bool(p) and f" {p} " in f" {t} "


def sections(answers, names):
    """The `## ` sections of the answers file named in `names` (all where `names` is None), in
    the file's order, each with its heading."""
    parts = re.split(r"(?m)^(?=## )", answers)
    keep = [
        p for p in parts[1:] if names is None or p.splitlines()[0][3:].strip() in names
    ]
    if names is not None:
        missing = set(names) - {p.splitlines()[0][3:].strip() for p in keep}
        if missing:
            raise ValueError(f"answers.md has no section {sorted(missing)}")
    return "".join(keep)


def fill(text, facts):
    """The text with each `{{fact}}` written as the run's value; a fact the driver did not give
    is the driver's fault, so it stops the relay."""
    missing = sorted({m for m in FACT.findall(text) if m not in facts})
    if missing:
        raise ValueError(f"answers.md names facts the driver did not give: {missing}")
    return FACT.sub(lambda m: facts[m.group(1)], text)


def rows(text):
    """Each decision of the answers text: key -> (answer, staged). A table row keys by its `#`
    cell where the table has one, else by its first cell, where the table's last column is
    `Answer`; a bullet `- **<heading>:** <answer>` keys by its heading, its answer running on over
    the indented lines under it. An answer that starts with `[staged]` is staged."""
    out, header, bullet = {}, None, None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|"):
            bullet = None
            cells = [c.strip() for c in s.strip("|").split("|")]
            if header is None:
                header = cells
                continue
            if set(s) <= set("|-: "):
                continue
            if header[-1].lower() == "answer" and len(cells) == len(header):
                out[cells[0]] = cells[-1]
            continue
        header = None
        m = re.match(r"- \*\*(.+?):\*\*\s*(.*)$", s)
        if m:
            bullet = m.group(1).strip()
            out[bullet] = m.group(2).strip()
        elif bullet and line.startswith("  ") and s:
            out[bullet] += " " + s
        else:
            bullet = None
    return {
        k: (v[len(STAGED) :].strip(), True) if v.startswith(STAGED) else (v, False)
        for k, v in out.items()
    }


def history(reply_path):
    """The conversation before the session's last message, oldest first: each message the user
    sent (`turnNN.prompt.md`) and the session's reply to it (`turnNN.reply.md`), in the run's
    folder. Older replies are cut to the part that asks the user something."""
    folder, last = reply_path.parent, reply_path.name
    turns = sorted(p for p in folder.glob("turn*.reply.md") if p.name < last)
    out = []
    for i, rp in enumerate(turns):
        pp = rp.with_name(rp.name.replace(".reply.md", ".prompt.md"))
        if pp.is_file():
            out.append(("The user", pp.read_text(encoding="utf-8").strip()))
        text = strip_trailer(rp.read_text(encoding="utf-8")).strip()
        if len(turns) - i > FULL_REPLIES:
            text = asks_part(text)
        out.append(("The session", text))
    last_prompt = reply_path.with_name(last.replace(".reply.md", ".prompt.md"))
    if last_prompt.is_file():
        out.append(("The user", last_prompt.read_text(encoding="utf-8").strip()))
    return out


def asks_part(text):
    """The part of a reply that asks the user something: from its last heading or bold lead-in
    that says so, else its last 1,500 characters."""
    heads = [
        m.start()
        for m in re.finditer(
            r"(?im)^(#+ .*|\*\*.*)(need|question|decide|from you|answer|confirm).*$",
            text,
        )
    ]
    if heads:
        return "[…]\n" + text[heads[-1] :]
    return text if len(text) <= 1500 else "[…]\n" + text[-1500:]


def parse(text):
    """The first JSON object in an agent's text, read as JSON reads it (a brace inside a string
    is not a brace of the object)."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    raise ValueError(f"no JSON object in the agent's reply: {text[:300]}")


def ask(prompt, timeout=900):
    """A headless agent's text and cost. It runs with no tools, no MCP server, project settings
    only (there are none: it runs in an empty folder), so no user setting, CLAUDE.md, memory or
    skill reaches it; the init event's tool list is read, and a call that has any tool stops."""
    model = os.environ.get("MODEL", "claude-sonnet-5-5")
    cmd = [
        "claude",
        "-p",
        "--model",
        model,
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--tools",
        "",
        "--disallowedTools",
        "mcp__*",
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    with tempfile.TemporaryDirectory() as empty:
        r = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            cwd=empty,
            timeout=timeout,
        )
    if r.returncode != 0:
        raise RuntimeError(f"the agent failed: {(r.stderr or r.stdout).strip()[-300:]}")
    tools, result = None, None
    for line in r.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            tools = ev.get("tools") or []
        elif ev.get("type") == "result":
            result = ev
    if tools is None or result is None:
        raise RuntimeError("the agent's event stream had no init or no result event")
    extra = sorted(set(tools) - ALLOWED_TOOLS)
    if extra:
        raise RuntimeError(f"the agent had tools it must not have: {extra[:10]}")
    return result.get("result") or "", result.get("total_cost_usd") or 0


def drift(items, decisions):
    """Each keyed item that leaves out words of its decision: (key, the missing words). A staged
    decision is followed step by step and is not held to its words."""
    out = []
    for it in items:
        key = it.get("key")
        if key is None or key not in decisions or decisions[key][1]:
            continue
        have = set(canon_words(it.get("answer")))
        miss = [
            w for w in dict.fromkeys(canon_words(decisions[key][0])) if w not in have
        ]
        if miss:
            out.append((key, miss))
    return out


def relay(prompt, decisions):
    """Ask the relay; hold each keyed answer to its decision's words, asking once more with what
    was left out. Returns (the parsed reply with its items checked, cost, drift left)."""
    text, cost = ask(prompt)
    got = parse(text)
    items = checked_items(got, decisions)
    left = drift(items, decisions)
    if left and not yes(got.get("done")):
        note = "\n".join(f"- {k}: {', '.join(m)}" for k, m in left)
        retry = (
            prompt
            + "\n\n=== Your previous reply ===\n"
            + text
            + "\n\n=== Correct it ===\nYour reply left out words of these decisions, each of which is "
            "given whole, in its own words:\n"
            + note
            + "\nReply again, with the whole JSON object."
        )
        text2, cost2 = ask(retry)
        cost += cost2
        got = parse(text2)
        items = checked_items(got, decisions)
        left = drift(items, decisions)
    got["items"] = items
    return got, cost, left


def checked_items(got, decisions):
    """The reply's items, each with a key that names a decision of the answers file, or none."""
    items = []
    for it in got.get("items") or []:
        if not isinstance(it, dict):
            continue
        key = it.get("key")
        key = str(key).strip() if key not in (None, "", "null") else None
        items.append(
            {
                "question": str(it.get("question") or "").strip(),
                "key": key if key in decisions else None,
                "answer": str(it.get("answer") or "").strip(),
            }
        )
    return items


RULES = """Rules:
- The answers file below holds the user's decisions: each row of a table, or each bulleted
  heading with its answer, is one decision. The facts of this run are already written into it.
- Answer every question the session's last message asks, each by the decision that decides it,
  matched by what the question decides, not by its wording or number: the session numbers its
  questions its own way.
- A decision is given whole, in its own words: never shorten, summarise, reword or narrow it, and
  add no condition it does not state. Add only the question's number and the few words that join
  it to the question. Where one question takes several decisions, give each whole.
- A decision whose answer starts with "[staged]" is followed step by step, as it says, from the
  conversation so far; never write the marker.
- Answer only what the last message asks. Never answer a question it has not asked, and never
  repeat an answer you gave earlier in the conversation unless the session asks it again.
- Where no decision answers a question: take the session's own recommendation for it and say
  that you do; where it gives none, say you have no preference and it should go with what it
  thinks best. Its key is null. Never state a fact or a decision that no decision, no fact of the
  run and no recommendation of the session gives.
- Write as the user, plainly. Never mention the answers file, a rehearsal or a script."""


PROMPT = (
    """You are standing in for the user of the Symposium skill. The session working on the
user's request has stopped, and is waiting for the user. Write what the user replies.

"""
    + RULES
    + """
- "done" is true only when the session has finished the request and asks nothing more; then
  there are no items. A session that reports it is waiting on something the user need not act on
  (a gate decision another person makes, say) and asks nothing is done when the request's work is
  in; when it is not, answer it with the decision for that wait.

Facts of this run:
{context}

Reply with one JSON object and nothing else:
{{"done": false, "items": [{{"question": "<the session's question, in a few words>", "key": "<the decision's heading, or null>", "answer": "<the user's answer to it>"}}]}}

=== The answers file ===
{answers}

=== The conversation so far, oldest first ===
{history}

=== The session's last message ===
{reply}
"""
)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--part", required=True)
    ap.add_argument("--reply", required=True)
    ap.add_argument("--context", required=True)
    ap.add_argument(
        "--fact",
        action="append",
        default=[],
        help="<name>=<value>, each fact answers.md names",
    )
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    facts = dict(f.split("=", 1) for f in a.fact)
    answers = fill(
        sections(
            (HERE / "answers.md").read_text(encoding="utf-8"), ["Every part", a.part]
        ),
        facts,
    )
    decisions = rows(answers)
    reply = pathlib.Path(a.reply)
    talk = "\n\n".join(f"[{who}]\n{text}" for who, text in history(reply)) or "(none)"
    prompt = PROMPT.format(
        context=a.context,
        answers=answers,
        history=talk,
        reply=strip_trailer(reply.read_text(encoding="utf-8")).strip(),
    )
    got, cost, left = relay(prompt, decisions)
    items = got["items"]
    result = {
        "done": yes(got.get("done")),
        "keys": [it["key"] for it in items if it["key"]],
        "answer": "\n\n".join(it["answer"] for it in items if it["answer"]).strip(),
        "unlisted": [
            it["question"] or it["answer"][:80] for it in items if not it["key"]
        ],
        "drift": [f"{k}: {', '.join(m)}" for k, m in left],
        "cost_usd": cost,
    }
    if not result["done"]:
        if not result["answer"]:
            raise ValueError(
                "the relay gave no answer and did not say the part is done"
            )
        pathlib.Path(a.out).write_text(result["answer"] + "\n", encoding="utf-8")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
