#!/usr/bin/env python3
"""The rehearsal's last line, mechanical, from its checks.

    verdict.py --checks <every check's rows> [--hard-stop <reason>]

By tier (README.md, "The summary and the verdict"):

- **Validity** (G1): where it fails, the result cannot be trusted, and the rehearsal fails:
  "result not valid".
- **Every other check decides** (DECIDING): the rehearsal passes where each passes, and fails
  where any fails or is NOT FOUND. A row the checks did not write (its part not reached, a hard
  stop) is NOT FOUND.
- **A hard stop** fails the rehearsal, and is named.

Every check is structural (README.md, "The checks"); the rows above this line carry each
failure's evidence. Prints one line; exits 0 for a pass, 1 for a failure.
"""

import argparse
import pathlib
import re
import sys

VALIDITY = ("G1",)
DECIDING = (
    "F1",
    "J1",
    "J2",
    "P1",
    "R1",
    "M1",
    "K1",
    "K2",
    "K3",
    "K4",
    "W1",
    "W2",
    "W4",
    "D1",
    "G1",
)


def results(checks):
    """Each check row's id and result: `<RESULT> <id> ...`."""
    out = {}
    for m in re.finditer(r"^(PASS|FAIL|NOT FOUND)\s+([A-Z]\d+)\b", checks, re.M):
        out.setdefault(m.group(2), m.group(1))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--checks", required=True)
    ap.add_argument("--hard-stop", default="")
    a = ap.parse_args(argv)
    path = pathlib.Path(a.checks)
    got = results(path.read_text(encoding="utf-8") if path.is_file() else "")
    invalid = [i for i in VALIDITY if got.get(i) == "FAIL"]
    bad = [
        f"{i} {got.get(i, 'NOT FOUND')}"
        for i in DECIDING
        if i not in invalid and got.get(i) != "PASS"
    ]
    hard = [f"hard stop: {a.hard_stop}"] if a.hard_stop else []
    if invalid:
        also = [f"also not passing: {', '.join(bad)}"] if bad else []
        print(
            f"Rehearsal FAILED: result not valid ({', '.join(invalid)} failed)"
            + "".join(f"; {x}" for x in also + hard)
        )
        return 1
    if bad or hard:
        print(
            "Rehearsal FAILED: " + "; ".join(([", ".join(bad)] if bad else []) + hard)
        )
        return 1
    print("Rehearsal passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
