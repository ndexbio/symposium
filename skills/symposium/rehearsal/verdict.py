#!/usr/bin/env python3
"""The rehearsal's last line.

    verdict.py --checks <every check's rows> --steps <the steps file> [--hard-stop <reason>]

Mechanical, by tier (README.md, "The verdict"):

- **Validity** (G1): where it fails, the final result cannot be trusted, and the rehearsal fails:
  "final result not valid".
- **Final result** (P1, K3, W2): the rehearsal passes where each passes, and fails where any
  fails or is NOT FOUND. A final row the checks did not write (its part not reached, a hard stop)
  is NOT FOUND.
- **Interim**: every other row. Each is shown with its result and listed with the verdict; none
  decides it.

Where anything did not pass, a separate headless agent (answer.py's ask()) reads the rows and
their evidence and names, in one line, the root cause to fix first; it explains the status and
never sets it. Prints one line; exits 0 for a pass, 1 for a failure.
"""

import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from answer import ask  # noqa: E402

VALIDITY = ("G1",)
FINAL = ("P1", "K3", "W2")

PROMPT = """A rehearsal of the Symposium skill has run. It runs six parts of one community's life in
order (Found, Join, Publish, Revise, Message, Ask), each a live agent session, and then checks
each part's outcome. Below are its steps and its checks, each PASS, FAIL or NOT FOUND with its
evidence. {status}

Name the root cause to fix first, in one line: the one fault that, fixed, would most likely
clear the checks that did not pass. Where one fault fails several checks, name it at the
earliest failing check in the parts' order. Say whether it lies in the skill (its instructions or
code, as the session followed them) or in the rehearsal's own checking (a NOT FOUND usually means
the evidence could not be read). End with: fix that, then run the rehearsal again. One line, no
preamble.

=== Hard stop ===
{hard}

=== Steps ===
{steps}

=== Checks ===
{checks}
"""


def results(checks):
    """Each check row's id and result: `<RESULT> <id> ...`."""
    out = {}
    for m in re.finditer(r"^(PASS|FAIL|NOT FOUND)\s+([A-Z]\d+)\b", checks, re.M):
        out.setdefault(m.group(2), m.group(1))
    return out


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
    got = results(checks)
    invalid = [i for i in VALIDITY if got.get(i) == "FAIL"]
    final = {i: got.get(i, "NOT FOUND") for i in FINAL}
    interim = sorted(
        i for i, r in got.items() if r != "PASS" and i not in VALIDITY + FINAL
    )
    if invalid:
        status, passed = (
            f"FAILED: final result not valid ({', '.join(invalid)} failed)",
            False,
        )
    elif all(r == "PASS" for r in final.values()):
        status, passed = "passed", True
    else:
        bad = ", ".join(f"{i} {r}" for i, r in final.items() if r != "PASS")
        status, passed = f"FAILED: final result ({bad})", False
    if interim:
        status += f"; interim checks not passing: {', '.join(interim)}"
    if passed and not interim and not a.hard_stop:
        print("Rehearsal passed.")
        return 0
    try:
        text, _ = ask(
            PROMPT.format(
                status=f"The verdict: {status}.",
                hard=a.hard_stop or "none",
                steps=steps or "none",
                checks=checks[:80000] or "no check ran",
            )
        )
        line = " ".join(text.split())
    except (RuntimeError, ValueError) as e:
        line = f"(the agent naming the root cause could not run: {e})"
    if passed:
        print(
            f"Rehearsal passed ({status[len('passed; ') :]}). Interim analysis: {line}"
        )
        return 0
    print(f"Rehearsal {status}. {line}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
