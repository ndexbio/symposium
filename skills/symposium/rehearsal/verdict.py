#!/usr/bin/env python3
"""The rehearsal's last line.

    verdict.py --checks <every check's rows> --steps <the steps file> [--hard-stop <reason>]

Mechanical: where every check passed and no hard stop ended the rehearsal, it prints
`Rehearsal passed.` and exits 0. Otherwise it prints `Rehearsal failed: ` and the root cause to
fix first, named by a separate headless agent (answer.py's ask()) that reads the failing rows
and their evidence; it explains the status and never sets it. Exits 1.
"""

import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from answer import ask  # noqa: E402

PROMPT = """A rehearsal of the Symposium skill has failed. It runs six parts of one community's
life in order (Found, Join, Publish, Revise, Message, Ask), each a live agent session, and then
checks each part's outcome. Below are its steps and its checks, each PASS, FAIL or NOT FOUND
with its evidence.

Name the root cause to fix first, in one line: the one fault that, fixed, would most likely
clear the failures. Where one fault fails several checks, name it at the earliest failing check
in the parts' order. Say whether it lies in the skill (its instructions or code, as the session
followed them) or in the rehearsal's own checking (a NOT FOUND usually means the evidence could
not be read). End with: fix that, then run the rehearsal again. One line, no preamble.

=== Hard stop ===
{hard}

=== Steps ===
{steps}

=== Checks ===
{checks}
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--checks", required=True)
    ap.add_argument("--steps", required=True)
    ap.add_argument("--hard-stop", default="")
    a = ap.parse_args(argv)

    def read(p):
        p = pathlib.Path(p)
        return p.read_text(encoding="utf-8") if p.is_file() else ""

    checks, steps = read(a.checks), read(a.steps)
    rows = re.findall(r"^(PASS|FAIL|NOT FOUND)\s", checks, re.M)
    if rows and all(r == "PASS" for r in rows) and not a.hard_stop:
        print("Rehearsal passed.")
        return 0
    try:
        text, _ = ask(
            PROMPT.format(
                hard=a.hard_stop or "none",
                steps=steps or "none",
                checks=checks[:80000] or "no check ran",
            )
        )
        line = " ".join(text.split())
    except (RuntimeError, ValueError) as e:
        line = f"(the agent naming the root cause could not run: {e})"
    print(f"Rehearsal failed: {line}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
