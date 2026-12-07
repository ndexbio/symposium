#!/usr/bin/env python3
"""The relay standing in for the user: draft the user's answer to a rehearsal run's last reply.

    answer.py --part <part> --request <the part's first prompt> --reply <turnNN.reply.md>
              --context <the run's facts> --out <next prompt file>

A separate headless agent, with no tools, in an empty folder, reads the session's last reply
and answers.md and writes what the user replies: only what was asked, each question matched by
meaning. A question answers.md does not list is answered with the session's own recommendation
and marked unlisted. It decides when the part is done. Prints one JSON object: {"done", "keys",
"answer", "unlisted", "cost_usd"}; writes the answer to --out unless done. judge.py and
verdict.py ask their agents through ask().
"""

import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
TOOLS = "Bash Read Write Edit Glob Grep WebSearch WebFetch Skill ToolSearch Agent NotebookEdit"

PROMPT = """You are standing in for the user of the Symposium skill. The user made the request
below; the session working on it has stopped, and is waiting for the user. Write what the user
replies.

Rules:
- Answer every question the session's last message asks, each from the answers file below,
  matched by what the question decides, not by its wording or number. Use the section for this
  part ("{part}") and the section for every part.
- Answer only what the last message asks. Never volunteer an answer to a question it has not
  asked.
- Where a question is not in the answers file, take the session's own recommendation and say
  so; put the question, in a few words, in "unlisted".
- Write as the user, plainly. Give the facts the answers file and the run's facts give; never
  mention the answers file or a script.
- "done" is true only when the session has finished the request and asks nothing more; then
  "answer" is empty. A session that reports it is waiting on something the user need not act
  on (a gate decision another person makes, say) and asks nothing is done when the request's
  work is in, or answered with "Please wait for it and finish." when it is not.

Facts of this run:
{context}

Reply with one JSON object and nothing else:
{{"done": false, "keys": ["<the answers-file headings used>"], "answer": "<the user's reply>", "unlisted": ["<each question not in the answers file, in a few words>"]}}

=== The user's request ===
{request}

=== The answers file ===
{answers}

=== The session's last message ===
{reply}
"""


def parse(text):
    """The first JSON object in an agent's text."""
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
    """A headless agent's text and cost, with every tool disallowed, in an empty folder, with
    project settings only: there are none, so no user settings, CLAUDE.md, skills or MCP servers."""
    cmd = [
        "claude",
        "-p",
        "--setting-sources",
        "project",
        "--model",
        os.environ.get("MODEL", "claude-sonnet-5-5"),
        "--output-format",
        "json",
        "--disallowedTools",
        *TOOLS.split(),
    ]
    with tempfile.TemporaryDirectory() as empty:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=empty)
    if r.returncode != 0:
        raise RuntimeError(f"the agent failed: {(r.stderr or r.stdout).strip()[-300:]}")
    out = json.loads(r.stdout)
    return out.get("result") or "", out.get("total_cost_usd") or 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--part", required=True)
    ap.add_argument("--request", required=True)
    ap.add_argument("--reply", required=True)
    ap.add_argument("--context", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    prompt = PROMPT.format(
        part=a.part,
        context=a.context,
        request=pathlib.Path(a.request).read_text(encoding="utf-8").strip(),
        answers=(HERE / "answers.md").read_text(encoding="utf-8"),
        reply=pathlib.Path(a.reply).read_text(encoding="utf-8").strip(),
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
                "the relay gave no answer and did not say the part is done"
            )
        pathlib.Path(a.out).write_text(result["answer"] + "\n", encoding="utf-8")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
