#!/usr/bin/env python3
"""G1 Integrity: every session ran on the expected model.

    integrity.py --runs <runs/> --model <model id>

Reads every turn's event stream (`runs/<part>/turnNN.jsonl`). The model is each session's own,
from its system init event; a subagent's events (those carrying a parent tool use) are left
out. Prints one row, PASS, FAIL or NOT FOUND, with its evidence.
"""

import argparse
import json
import pathlib
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", required=True)
    ap.add_argument("--model", required=True)
    a = ap.parse_args(argv)
    models, turns = {}, 0
    for path in sorted(pathlib.Path(a.runs).glob("*/turn*.jsonl")):
        turns += 1
        part = path.parent.name
        for line in open(path, encoding="utf-8"):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("parent_tool_use_id"):
                continue
            if o.get("type") == "system" and o.get("subtype") == "init":
                models.setdefault(o.get("model"), set()).add(part)
    other = {str(m): sorted(p) for m, p in models.items() if m != a.model}
    label = "G1 Integrity: every session on the expected model"
    if turns == 0 or not models:
        print(f"NOT FOUND  {label}")
        print(f"           no session's init event under {a.runs}")
        return 1
    if other:
        print(f"FAIL       {label}")
        print(f"           sessions on another model than {a.model}: {other}")
        return 1
    print(f"PASS       {label}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
