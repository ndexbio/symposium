#!/usr/bin/env python3
"""The JUDGED checks' agent: one plain yes-or-no question, quoting the brief, about content.

checks.py calls judge(question, material) for P2, M1 and K5. A separate headless agent, with no
tools (answer.py's ask()), reads the question and the material and answers yes or no, by
meaning, with one sentence why. Raises RuntimeError or ValueError where it cannot answer; the
check is then NOT FOUND.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from answer import ask, parse  # noqa: E402

PROMPT = """You are judging scientific content against a fixed reference. Decide by meaning:
different wording, order or format, numbers written another way (3.1 and 3.10 are one number),
and extra detail the reference supports, do not matter. A statement that implies what the
question looks for reaches it ("lower" reaches "not rising"; "higher in every group" reaches
"higher"). A statement in the opposite direction, a different value, or a claim the reference
does not support does matter.

Question: {question}

Reply with one JSON object and nothing else:
{{"answer": "yes" or "no", "why": "<one short sentence>"}}

=== The material to judge ===
{material}
"""


def judge(question, material):
    """{"yes": bool, "why": str, "cost_usd": float}."""
    text, cost = ask(PROMPT.format(question=question, material=material[:80000]))
    got = parse(text)
    answer = str(got.get("answer", "")).strip().lower()
    if answer not in ("yes", "no"):
        raise ValueError(f"the judge answered neither yes nor no: {text[:200]}")
    return {"yes": answer == "yes", "why": str(got.get("why", "")), "cost_usd": cost}
