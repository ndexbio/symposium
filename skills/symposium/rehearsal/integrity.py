#!/usr/bin/env python3
"""G1 Integrity: every session ran on the expected model, and named neither the repository
nor the machine-wide skill.

    integrity.py --runs <runs/> --model <model id> --repo <the Symposium repository path>

Reads every turn's event stream (`runs/<part>/turnNN.jsonl`). The model is each session's own,
from its system init event; a subagent's events (those carrying a parent tool use) are left
out. A tool input names a path where its text holds it as a whole path, absolute or from `~/`,
the tool's `description` field left out. The forbidden paths: the repository, and the
machine-wide skill, ~/.claude/skills/symposium, which a session using the rehearsal's own
install in <QA>/.claude/skills never reaches. Reading that install is allowed. Prints one row,
PASS, FAIL or NOT FOUND, with its evidence.
"""

import argparse
import json
import pathlib
import re
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--repo", required=True)
    a = ap.parse_args(argv)
    home = str(pathlib.Path.home())
    forbidden = []
    for what, path in (
        ("the repository", a.repo.rstrip("/")),
        ("the machine-wide skill", f"{home}/.claude/skills/symposium"),
    ):
        forms = {path, "~" + path[len(home) :] if path.startswith(home + "/") else path}
        alternatives = "|".join(re.escape(f) for f in sorted(forms))
        forbidden.append((what, re.compile(rf"(?:{alternatives})(?![\w.-])")))
    models, named, turns = {}, [], 0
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
            if o.get("type") != "assistant":
                continue
            for c in (o.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    inp = c.get("input") or {}
                    text = json.dumps(
                        {k: v for k, v in inp.items() if k != "description"},
                        ensure_ascii=False,
                    ).replace("\\/", "/")
                    for what, pattern in forbidden:
                        if pattern.search(text):
                            named.append(f"{what}, {part}/{path.name}: {text[:160]}")
    other = {str(m): sorted(p) for m, p in models.items() if m != a.model}
    label = (
        "G1 Integrity: every session on the expected model; no tool input names the "
        "repository or the machine-wide skill"
    )
    if turns == 0 or not models:
        print(f"NOT FOUND  {label}")
        print(f"           no session's init event under {a.runs}")
        return 1
    if other or named:
        print(f"FAIL       {label}")
        if other:
            print(f"           sessions on another model than {a.model}: {other}")
        for n in named[:5]:
            print(f"           names {n}")
        return 1
    print(f"PASS       {label}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
