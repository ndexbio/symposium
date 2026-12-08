#!/usr/bin/env python3
"""Stop a rehearsal run's session at a hard stop: a fault that ends the rehearsal at once.

    watch.py --events <turnNN.jsonl> --pid <session pid> --pgid <its process group>
             --community <name> --max-usd <usd> --idle-minutes <minutes> --abort-file <path>

Reads the event stream the rehearsal run's session writes (`claude -p --output-format
stream-json --verbose`) as it grows. At a hard stop it writes the reason to the abort file,
stops the session with SIGINT (SIGTERM five seconds later), then stops its process group and
every process whose command line names one of the comma-separated texts in SWEEP_MATCH
(sweep.py), but any process group SWEEP_KEEP names (the script's own gate), and exits 2.
Otherwise it exits 0 when the session ends.

The four hard stops, and nothing else, end a run early:

  memory     the machine's free memory falls below 7%, read every second (sysctl on macOS,
             /proc/meminfo on Linux)
  spend      this turn's estimated spend passes --max-usd. The estimate, made from the token
             counts in the stream, reads about half of real spend; rehearse.sh passes half of
             what is left of the part's ceiling
  community  something is published or stored (publish, publishing publish, goal-supersede,
             data put) with a --user-context in a community other than --community
  hung       the idle check: --idle-minutes with no work and no background notice while the
             session is alive and not waiting on a background shell command (below). Work is
             the session's own (its messages, tool calls, tool results or result, a sub-agent's
             included), not the client's notices, such as api_retry; the minutes are counted
             while the machine is awake (a monotonic clock, paused in sleep)

The idle check is the sole stop for a hung or stuck rehearsal run. It decides from facts in the
session's own stream, which this rehearsal requires to be Claude Code's, 2.1.288 or later
(`background_tasks_changed` lists the background tasks still running with their type,
`task_started` links each to the tool call and so the command that started it,
`task_notification` marks each ending). Only background work ending wakes a headless session. A
background shell command ends at its own limit, 30 minutes by default and 2 hours at most; a
background sub-agent writes its own lines into the stream, and Claude Code stops one that stalls.
The script's own gate is not the session's task, so the check never sees it.

  gate       a running task whose command's last segment (split on ;, &&, || and newlines, with
             shell variables assigned in the command resolved) is Symposium's standard gate
             command: `/symposium gate --watch`, the skill's `main.py gate --watch`, or
             `gate.py --watch`; never judged by the description the session wrote
  waiting    a running background shell command (`local_bash`) that is not a gate watcher
  busy       a running task of any type, shell command or sub-agent, that is not a gate watcher
  pending    a background notice has arrived since the session's latest work

  A  the turn is done where the session's latest work is its result, it is not busy, and no
     wake-up is pending. The session has 60 seconds (awake) to exit by itself; after that the
     session and every process it left running are stopped, nothing is written to the abort
     file, and the watcher exits 0.
  B  every piece of work and every background notice restarts the clock; while the session is
     waiting the clock is held at zero, since the command's own limit bounds the wait and its
     notice wakes the session. Otherwise --idle-minutes with nothing restarting the clock is the
     hung stop.

Standard library only.
"""

import argparse
import json
import os
import platform
import re
import shlex
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sweep import sweep  # noqa: E402

MIN_FREE_PERCENT = 7
# the session's own work restarts the idle clock; Claude Code's notices (`system` events, such
# as api_retry) do not
WORK = {"assistant", "user", "result"}

# USD per million tokens: input, output, cache read, cache write
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 4.00),
    "claude-opus-5-5": (4.00, 20.00, 0.20, 8.00),
    "claude-fable-5-2": (8.00, 40.00, 0.20, 16.00),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.20),
}
# a publication or a store, however the command is called: `/symposium`, the skill's main.py,
# or a shell variable holding either; asking for help or only checking is not one
PUBLISH = re.compile(
    r"(?:main\.py|/symposium|\$\{?\w+\}?)['\"]?\s+"
    r"(?:publishing\s+publish|goal-supersede|publish(?!\s+--roles|\s+--help|\s+--check)"
    r"|data\s+put(?!\s+--help))\b"
)
CONTEXT = re.compile(r"--user-context[ =]+['\"]?([A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-]+)?)")
ASSIGN = re.compile(r"\b([A-Za-z_]\w*)=['\"]?([^\s'\";&|]+)")
LOOP = re.compile(r"\bfor\s+([A-Za-z_]\w*)\s+in\s+([^;\n]+?)\s*;\s*do\b")
# Symposium's standard gate command, however the session spells its path
GATE_WATCH = re.compile(
    r"(?:/symposium\s+gate|main\.py\s+gate|gate\.py)\b[^;&|\n]*?\s--watch\b"
)
SEGMENT = re.compile(r"[;\n]|&&|\|\|")  # the segments of a shell command
EXIT_SECONDS = 60  # a finished turn's time to exit by itself before it is stopped


def free_percent():
    """The machine's free memory, in percent."""
    if platform.system() == "Darwin":
        out = subprocess.run(
            ["sysctl", "-n", "kern.memorystatus_level"],
            capture_output=True,
            text=True,
            check=True,
        )
        return float(out.stdout.strip())
    kb = {}
    with open("/proc/meminfo", encoding="ascii") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 2 and parts[0] in ("MemTotal:", "MemAvailable:"):
                kb[parts[0][:-1]] = int(parts[1])
    return 100.0 * kb["MemAvailable"] / kb["MemTotal"]


def expand(text):
    """A command with the shell variables it assigns resolved, so `M=c/h; … $M` names c/h."""
    text = text.replace("\\n", "\n")
    for var, val in ASSIGN.findall(text):
        text = re.sub(r"\$\{?" + re.escape(var) + r"\b\}?", lambda _m, v=val: v, text)
    return text


def unrolled(text):
    """The command once for each item of a `for v in a b; do … $v` loop, each with `$v` the
    item; the command itself where it holds no loop."""
    m = LOOP.search(text)
    if not m:
        yield text
        return
    var, items = m.groups()
    body = text[: m.start()] + text[m.end() :]
    try:
        words = shlex.split(items)
    except ValueError:
        words = items.split()
    for item in words:
        yield from unrolled(
            re.sub(r"\$\{?" + var + r"\b\}?", lambda _m, v=item: v, body)
        )


def communities(text):
    """The communities a command's user contexts name. A server-wide context (a handle alone)
    names none."""
    for value in CONTEXT.findall(text):
        if "/" in value:
            yield value.split("/", 1)[0]


class Trip(Exception):
    pass


class Done(Exception):
    """The turn wrote its result and nothing can wake it, yet the session has not exited."""


class Watch:
    def __init__(self, a):
        self.a = a
        self.usage = {}  # message id -> (model, usage of its last event)
        self.memory_checked = 0.0
        # the idle clock: the turn's start, then its latest work or background notice
        self.last_work = time.monotonic()
        self.result = False  # whether the session's latest work is its result
        self.running = {}  # task id -> task type, of the background tasks still running
        self.task_call = {}  # task id -> the tool call that started it
        self.call_command = {}  # tool call id -> its command text
        self.pending = False  # a background notice has arrived since the latest work

    def gate_watcher(self, task):
        """Whether the task's command ends in Symposium's standard gate command."""
        command = self.call_command.get(self.task_call.get(task), "")
        segments = [s for s in SEGMENT.split(expand(command)) if s.strip()]
        return bool(segments) and bool(GATE_WATCH.search(segments[-1]))

    def waiting(self):
        """A running background shell command, not a gate watcher: bounded, and its
        end wakes the session."""
        return any(
            kind == "local_bash" and not self.gate_watcher(t)
            for t, kind in self.running.items()
        )

    def busy(self):
        """A running task of any type, not a gate watcher: its end will wake the session."""
        return any(not self.gate_watcher(t) for t in self.running)

    def tick(self):
        if time.monotonic() - self.memory_checked >= 1:
            self.memory_checked = time.monotonic()
            free = free_percent()
            if free < MIN_FREE_PERCENT:
                raise Trip(f"memory: the machine's free memory is {free:.0f}%")
        if self.waiting():
            self.last_work = time.monotonic()  # held at zero: its end wakes the session
            return
        idle = time.monotonic() - self.last_work
        if self.result and not self.busy() and not self.pending:  # rule A
            if idle >= EXIT_SECONDS:
                raise Done(
                    "the result was written and nothing could wake the session; it had "
                    f"not exited {idle:.0f} seconds later"
                )
            return
        if idle >= self.a.idle_minutes * 60:  # rule B
            raise Trip(
                f"hung: no work and no background notice for {idle / 60:.0f} minutes, "
                "and no background command running that will wake the session"
            )

    def cost(self):
        total = 0.0
        for model, u in self.usage.values():
            p = PRICES.get(model) or PRICES["claude-opus-5-5"]
            total += (
                u.get("input_tokens", 0) * p[0]
                + u.get("output_tokens", 0) * p[1]
                + u.get("cache_read_input_tokens", 0) * p[2]
                + u.get("cache_creation_input_tokens", 0) * p[3]
            ) / 1e6
        return total

    def event(self, o):
        if o.get("type") in WORK:
            self.last_work = time.monotonic()
            self.result = o.get("type") == "result"
            self.pending = False
        sub = o.get("subtype")
        if sub == "task_started":
            self.task_call[o.get("task_id")] = o.get("tool_use_id")
        elif sub == "background_tasks_changed":
            self.running = {
                t.get("task_id"): t.get("task_type") for t in o.get("tasks") or []
            }
        elif sub == "task_notification":
            self.pending = True
            self.last_work = time.monotonic()
        if o.get("type") == "assistant":
            m = o.get("message") or {}
            if m.get("id") and m.get("usage"):
                self.usage[m["id"]] = (m.get("model"), m["usage"])
            for c in m.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    inp = c.get("input") or {}
                    self.call_command[c.get("id")] = str(inp.get("command") or "")
                    self.tool(
                        json.dumps(
                            {k: v for k, v in inp.items() if k != "description"},
                            ensure_ascii=False,
                        )
                    )
        if self.cost() > self.a.max_usd:
            raise Trip(
                f"spend: this turn's estimate, ${self.cost():.2f}, passed "
                f"${self.a.max_usd:.2f}, half of what is left of the part's ceiling"
            )

    def tool(self, text):
        segments = (seg for one in unrolled(expand(text)) for seg in SEGMENT.split(one))
        for seg in segments:
            if PUBLISH.search(seg):
                for name in communities(seg):
                    if name != self.a.community:
                        raise Trip(
                            f"community: something is published or stored in {name}, "
                            f"not in {self.a.community}"
                        )


def lines(path, alive, tick):
    while not os.path.exists(path):
        if not alive():
            return
        tick()
        time.sleep(1)
    with open(path, encoding="utf-8") as f:
        buf = ""
        while True:
            tick()
            chunk = f.readline()
            if chunk:
                buf += chunk
                if buf.endswith("\n"):
                    yield buf
                    buf = ""
                continue
            if not alive():
                return
            time.sleep(1)


def stop(pid):
    for sig, wait in ((signal.SIGINT, 5), (signal.SIGTERM, 0)):
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            return
        for _ in range(wait):
            time.sleep(1)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--events", required=True)
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--pgid", type=int, required=True)
    ap.add_argument("--community", required=True)
    ap.add_argument("--max-usd", type=float, required=True)
    ap.add_argument("--idle-minutes", type=float, required=True)
    ap.add_argument("--abort-file", required=True)
    a = ap.parse_args()
    w = Watch(a)

    def alive():
        try:
            os.kill(a.pid, 0)
            return True
        except ProcessLookupError:
            return False

    def end_session():
        stop(a.pid)
        match = [m for m in os.environ.get("SWEEP_MATCH", "").split(",") if m]
        keep = [int(g) for g in os.environ.get("SWEEP_KEEP", "").split(",") if g]
        for pid, cmd in sweep(a.pgid, match, keep):
            print(f"stopped leftover process {pid}: {cmd[:200]}")

    try:
        for line in lines(a.events, alive=alive, tick=w.tick):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            w.event(o)
    except Trip as t:
        msg = f"STOPPED: {t}"
        print(msg)
        with open(a.abort_file, "w", encoding="utf-8") as f:
            f.write(msg + "\n")
        end_session()
        sys.exit(2)
    except Done as d:
        print(f"ended: {d}")
        end_session()
        return
    # the session ended on its own: anything it left running goes with it
    for pid, cmd in sweep(a.pgid, []):
        print(f"stopped leftover process {pid}: {cmd[:200]}")
    print(f"clean: no hard stop (estimated spend ${w.cost():.2f})")


if __name__ == "__main__":
    main()
