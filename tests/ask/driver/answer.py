#!/usr/bin/env python3
"""Draft the user's answer to a stop of the session asking the record, from answers.md.

    answer.py --reply <turnNN.reply.md> --context <text> --out <next prompt file>
              [--answers answers.md]

The relay: a separate headless agent session, with no tools, reads the session's last reply and
`answers.md` and writes what the user would say: the stop asked, and only that stop, answered by
what it decides, matched by meaning. A question `answers.md` does not list is answered with the
session's own recommendation and listed as unlisted. It never sees the skill, the record or the
QA folder. Prints one JSON object: {"done": bool, "keys": [...], "answer": "...", "unlisted":
[...], "cost_usd": n}; writes the answer to --out unless done.

ANSWER_CMD names the agent command; it reads the prompt on stdin and prints one JSON object
whose `result` is the agent's text and `total_cost_usd` its cost (default: `claude -p` on
MODEL, default claude-sonnet-5-5, with every tool disallowed).
"""

import argparse
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
TOOLS = "Bash Read Write Edit Glob Grep WebSearch WebFetch Skill ToolSearch Agent NotebookEdit"

PROMPT = """You are standing in for the user of the Symposium skill during a scripted rehearsal.
The user asked a question of their Symposium record; the session has stopped and is waiting for
the user. Write what the user replies.

Rules:
- Answer every question the session asks in its last message, each from the answers file below,
  matched by what the question decides, not by its number.
- Answer only what the last message asks. Never give an answer to a question it has not asked.
- Where a question is not in the answers file, take the session's own recommendation and say
  that you do; put the question, in a few words, in "unlisted".
- Write as the user, plainly. Give the facts the answers file gives; never mention the answers
  file, a rehearsal or a script.
- "done" is true only when the session has finished and asks nothing: it has given its answer
  and the sources table. Then "answer" is empty.

Facts of this run:
{context}

Reply with one JSON object and nothing else:
{{"done": false, "keys": ["<the answers-file row ids used, e.g. "The sources">"], "answer": "<the user's reply>", "unlisted": ["<each question not in the answers file, in a few words>"]}}

=== The answers file ===
{answers}

=== The session's last message ===
{reply}
"""


def strip_trailer(text):
    """The reply without drive.sh's closing `[turns: … ]` line."""
    return re.sub(r"\n*\[turns:[^\n]*\]\s*$", "", text).rstrip() + "\n"


def parse(text):
    """The first JSON object in the agent's text."""
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            if depth == 0:
                try:
                    return json.loads(text[start : i + 1])
                except ValueError:
                    break
        start = text.find("{", start + 1)
    raise ValueError(f"no JSON object in the agent's reply: {text[:300]}")


def ask(prompt):
    default = (
        f"claude -p --model {os.environ.get('MODEL', 'claude-sonnet-5-5')} "
        f"--output-format json --disallowedTools {TOOLS}"
    )
    cmd = shlex.split(os.environ.get("ANSWER_CMD") or default)
    # an empty folder: the agent has nothing of the skill's, the record's or the QA folder's
    with tempfile.TemporaryDirectory() as empty:
        r = subprocess.run(
            cmd, input=prompt, capture_output=True, text=True, cwd=empty, timeout=600
        )
    if r.returncode != 0:
        raise RuntimeError(
            f"the answering agent failed: {(r.stderr or r.stdout).strip()[-300:]}"
        )
    out = json.loads(r.stdout)
    return out.get("result") or "", out.get("total_cost_usd") or 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reply", required=True)
    ap.add_argument("--context", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--answers", default=str(HERE / "answers.md"))
    a = ap.parse_args(argv)
    prompt = PROMPT.format(
        context=a.context,
        answers=pathlib.Path(a.answers).read_text(encoding="utf-8"),
        reply=strip_trailer(pathlib.Path(a.reply).read_text(encoding="utf-8")),
    )
    text, cost = ask(prompt)
    got = parse(text)
    result = {
        "done": bool(got.get("done")),
        "keys": got.get("keys") or [],
        "answer": (got.get("answer") or "").strip(),
        "unlisted": [str(u) for u in got.get("unlisted") or []],
        "cost_usd": cost,
    }
    if not result["done"]:
        if not result["answer"]:
            raise ValueError(
                "the answering agent gave no answer and did not say the run is done"
            )
        pathlib.Path(a.out).write_text(result["answer"] + "\n", encoding="utf-8")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
