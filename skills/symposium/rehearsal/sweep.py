#!/usr/bin/env python3
"""Stop a rehearsal run's leftover processes.

    sweep.py [--pgid <id>] --match <text>[,<text>...]

Stops every process in process group --pgid, and every process whose command line contains one
of the --match texts (the skill's run folder, the QA folder): SIGTERM, then SIGKILL five seconds
later for any still running. It never stops itself, the processes it runs under, or a process
group sweep()'s caller keeps (the script's own gate). Prints
`stopped leftover process <pid>: <command>` for each. watch.py imports sweep().
"""

import argparse
import contextlib
import os
import signal
import subprocess
import time

TERM_GRACE_SECONDS = 5


def _table():
    out = subprocess.run(
        ["ps", "-A", "-o", "pid=,ppid=,pgid=,command="],
        capture_output=True,
        text=True,
    ).stdout
    rows = []
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) >= 3 and all(p.isdigit() for p in parts[:3]):
            cmd = parts[3] if len(parts) > 3 else ""
            rows.append((int(parts[0]), int(parts[1]), int(parts[2]), cmd))
    return rows


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def targets(pgid=None, matches=(), keep=()):
    rows = _table()
    parent = {pid: ppid for pid, ppid, _, _ in rows}
    mine, p = set(), os.getpid()
    while p and p not in mine:  # this process and every process it runs under
        mine.add(p)
        p = parent.get(p, 0)
    return [
        (pid, cmd)
        for pid, _, group, cmd in rows
        if pid not in mine
        and group not in keep
        and ((pgid and group == pgid) or any(m and m in cmd for m in matches))
    ]


def sweep(pgid=None, matches=(), keep=()):
    """Stop them, but any process in a group `keep` names; return [(pid, command)] of what was
    stopped."""
    found = targets(pgid, matches, keep)
    for pid, _ in found:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGTERM)
    deadline = time.time() + TERM_GRACE_SECONDS
    while time.time() < deadline and any(_alive(pid) for pid, _ in found):
        time.sleep(0.2)
    for pid, _ in found:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pgid", type=int)
    ap.add_argument("--match", default="")
    a = ap.parse_args()
    for pid, cmd in sweep(a.pgid, [m for m in a.match.split(",") if m]):
        print(f"stopped leftover process {pid}: {cmd[:200]}")


if __name__ == "__main__":
    main()
