"""`/symposium run …`: runs, as reference/RUNS.md sets out, for a skill built on Symposium or for
Symposium itself (`--skill symposium`, asking the record).

A run is one piece of a skill's work on this machine, kept in its own folder,
`<user home>/.symposium-<skill>/runs/<short_name>_<created>/`, with its working file `run.json`.
Which agent process holds a run is kept in `<user home>/.symposium-<skill>/current/<pid>.json`,
holding the run's folder name and the process's `started`; a pointer is live while
`/symposium agent-session <pid>` reports that process running with the same `started`.

Pooled runs (`run start --pool`) are scratch runs: ad-hoc, transient work whose run holds nothing
worth resuming, such as a question's chooser files, where any free run of the short name serves as
well as another. `--pool` takes over the most recently active free run of the short name, or
creates one where every run of it is held; it never stops to ask. Use it with a fixed short name
naming the kind of scratch work (`ask`) and a short retention (`--retain-unfinished 1`). A run
that holds a piece of work the user returns to across sittings never uses it.

    run start  --skill <s> --short-name <n> [--pool] [--retain-unfinished <days>] [--retain-finished <days>]
    run current --skill <s>
    run list   --skill <s>
    run resume --skill <s> --run <folder>
    run finish --skill <s>
    run remove --skill <s> --run <folder>
    run prune  --skill <s>

Each prints one JSON object; the exit code is 0 when the command did what it says.

Standard library only, Python 3.9+.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import re
import shutil
from pathlib import Path

from agent_process import AgentProcess

if os.name == "nt":
    import msvcrt

    def lock_exclusive(handle):
        """Wait for the lock on the file's first byte; `LK_LOCK` gives up after 10 seconds."""
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                return
            except OSError:
                continue

else:
    import fcntl

    def lock_exclusive(handle):
        fcntl.flock(handle, fcntl.LOCK_EX)


DEFAULT_RETAIN_UNFINISHED = 7
DEFAULT_RETAIN_FINISHED = 7
SHORT_NAME = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")
STAMP = "%Y%m%dT%H%M%SZ"
USAGE = (
    "/symposium run <start|current|list|resume|finish|remove|prune> --skill <skill> "
    "[--short-name <n>] [--pool] [--run <folder>] [--retain-unfinished <days>] "
    "[--retain-finished <days>]"
)


#: the exit code of a command whose session's key is on this machine and cannot be opened, as
#: the CLI's (tools/symposium-data/main.py)
KEY_UNUSABLE = 4


class RunError(Exception):
    """A run command that cannot do what it says: `report` says why."""

    def __init__(self, report: dict):
        super().__init__(report["error"])
        self.report = report

    @property
    def exit_code(self) -> int:
        return KEY_UNUSABLE if self.report.get("key_error") else 1


def utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def stamp(moment: datetime.datetime) -> str:
    return moment.strftime(STAMP)


def parse_stamp(text: str) -> datetime.datetime | None:
    try:
        return datetime.datetime.strptime(text, STAMP).replace(
            tzinfo=datetime.timezone.utc
        )
    except (TypeError, ValueError):
        return None


def size_of(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def write_json(path: Path, data: dict):
    """Whole or not at all: a sibling file named for this process, then an atomic rename."""
    staged = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    staged.write_text(json.dumps(data, indent=1) + "\n")
    os.replace(staged, path)


class Runs:
    """One skill's runs on this machine."""

    def __init__(
        self,
        skill: str,
        home: Path | None = None,
        agent: AgentProcess | None = None,
        clock=utcnow,
    ):
        if not skill:
            raise RunError({"error": "--skill names the skill whose runs these are"})
        name = skill[len("symposium-") :] if skill.startswith("symposium-") else skill
        self.skill = skill
        self.base = (home or Path.home()) / f".symposium-{name}"
        self.runs = self.base / "runs"
        self.current = self.base / "current"
        self.agent = agent or AgentProcess()
        self.clock = clock

    # ── this process, and the pointers ──────────────────────────────────────────────────
    def me(self):
        """This agent process: (pid, started), or None where none is reported."""
        found = self.agent.find()
        return (found.pid, found.started) if found else None

    def pointers(self) -> dict:
        """Every pointer as {pid: {"run": folder, "started": …}}; unreadable ones are skipped."""
        out = {}
        for path in (
            sorted(self.current.glob("*.json")) if self.current.is_dir() else []
        ):
            if not path.stem.isdigit():
                continue
            try:
                record = json.loads(path.read_text())
                out[int(path.stem)] = {
                    "run": record["run"],
                    "started": record["started"],
                }
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return out

    def live(self, pid: int, record: dict) -> bool:
        return self.agent.started(pid) == record["started"]

    def clean_pointers(self) -> dict:
        """Step 2: delete every stale pointer; -> the live ones."""
        live = {}
        for pid, record in self.pointers().items():
            if self.live(pid, record):
                live[pid] = record
            else:
                (self.current / f"{pid}.json").unlink(missing_ok=True)
        return live

    def holders(self, live: dict) -> dict:
        """{folder: pid} for every run a live pointer names."""
        return {record["run"]: pid for pid, record in live.items()}

    def point(self, folder: str):
        me = self.me()
        if me is None:
            return None
        self.current.mkdir(parents=True, exist_ok=True)
        write_json(self.current / f"{me[0]}.json", {"run": folder, "started": me[1]})
        return me[0]

    # ── run folders ──────────────────────────────────────────────────────────────────────
    def folders(self) -> list:
        if not self.runs.is_dir():
            return []
        return sorted(p for p in self.runs.iterdir() if (p / "run.json").is_file())

    def read(self, folder: Path) -> dict:
        try:
            return json.loads((folder / "run.json").read_text())
        except (OSError, ValueError):
            return {}

    def touch(self, folder: Path, **fields) -> dict:
        """Update `last_active` (and any base fields given), keeping every other field."""
        data = self.read(folder)
        data.update(fields)
        data["last_active"] = stamp(self.clock())
        write_json(folder / "run.json", data)
        return data

    def folder(self, name: str) -> Path:
        path = self.runs / name
        if not name or "/" in name or "\\" in name or not (path / "run.json").is_file():
            raise RunError(
                {
                    "error": f"no run '{name}' of {self.skill} on this machine",
                    "runs": [p.name for p in self.folders()],
                }
            )
        return path

    def view(self, folder: Path, holders: dict) -> dict:
        data = self.read(folder)
        return {
            "run": folder.name,
            "path": str(folder),
            "short_name": data.get("short_name"),
            "created": data.get("created"),
            "status": data.get("status", ""),
            "finished": bool(data.get("finished")),
            "last_active": data.get("last_active"),
            "in_use_by": holders.get(folder.name),
            "bytes": size_of(folder),
        }

    def expired(self, folder: Path, holders: dict) -> bool:
        if folder.name in holders:
            return False
        data = self.read(folder)
        last = parse_stamp(data.get("last_active"))
        if last is None:
            return False
        days = data.get(
            "retain_finished_days" if data.get("finished") else "retain_unfinished_days"
        )
        if not isinstance(days, int):
            days = (
                DEFAULT_RETAIN_FINISHED
                if data.get("finished")
                else DEFAULT_RETAIN_UNFINISHED
            )
        return self.clock() - last > datetime.timedelta(days=days)

    def prune_expired(self, holders: dict) -> dict:
        """Step 3: delete every expired run; -> what was removed and the space freed."""
        removed = []
        for folder in self.folders():
            if self.expired(folder, holders):
                size = size_of(folder)
                shutil.rmtree(folder)
                removed.append({"run": folder.name, "bytes": size})
        return {"removed": removed, "freed_bytes": sum(r["bytes"] for r in removed)}

    def report(self, folder: Path, action: str, holders: dict, pruned: dict) -> dict:
        return {
            "action": action,
            **self.view(folder, holders),
            "run_json": self.read(folder),
            "pruned": pruned,
        }

    @contextlib.contextmanager
    def turn(self):
        """One `run start` at a time on this machine: an exclusive lock on `start.lock`, released
        when the command ends or its process dies."""
        self.base.mkdir(parents=True, exist_ok=True)
        with open(self.base / "start.lock", "w") as lock:
            lock_exclusive(lock)
            yield

    # ── the commands ─────────────────────────────────────────────────────────────────────
    def start(
        self,
        short_name: str,
        retain_unfinished: int | None = None,
        retain_finished: int | None = None,
        pool: bool = False,
    ) -> dict:
        """Steps 1 to 6 of RUNS.md, under the lock. With `pool`, step 5 takes over the free run of
        the short name with the latest `last_active`, or goes on to step 6 where there is none."""
        if not short_name or not SHORT_NAME.fullmatch(short_name):
            raise RunError(
                {
                    "error": "--short-name is a few key words, lowercase letters and digits "
                    f"joined by underscores, not {short_name!r}"
                }
            )
        with self.turn():
            return self.steps(short_name, retain_unfinished, retain_finished, pool)

    def steps(self, short_name, retain_unfinished, retain_finished, pool) -> dict:
        me = self.me()  # step 1
        live = self.clean_pointers()  # step 2
        holders = self.holders(live)
        pruned = self.prune_expired(holders)  # step 3
        # step 4: this process's own pointer
        if me is not None and me[0] in live:
            folder = self.runs / live[me[0]]["run"]
            if (folder / "run.json").is_file() and self.read(folder).get(
                "short_name"
            ) == short_name:
                self.touch(folder)
                return self.report(folder, "continued", holders, pruned)
        # step 5: a run of that short name from an earlier process
        same = [
            f
            for f in self.folders()
            if self.read(f).get("short_name") == short_name
            and not self.read(f).get("finished")
        ]
        free = [f for f in same if f.name not in holders]
        held = [
            f
            for f in same
            if f.name in holders and holders[f.name] != (me or [None])[0]
        ]
        if pool and free:
            latest = max(free, key=lambda f: self.read(f).get("last_active") or "")
            holders = {**holders, latest.name: self.point(latest.name)}
            self.touch(latest)
            return self.report(latest, "taken_over", holders, pruned)
        if len(free) == 1:
            holders = {**holders, free[0].name: self.point(free[0].name)}
            self.touch(free[0])
            return self.report(free[0], "taken_over", holders, pruned)
        if len(free) > 1:
            raise RunError(
                {
                    "error": f"several free runs are named {short_name}: ask the user which, "
                    "then `/symposium run resume --run <run>`",
                    "candidates": [self.view(f, holders) for f in free],
                    "pruned": pruned,
                }
            )
        if held and not pool:
            raise RunError(
                {
                    "error": f"the run named {short_name} is held by agent process "
                    f"{holders[held[0].name]}; a run is held by one process at a time",
                    "run": self.view(held[0], holders),
                    "pruned": pruned,
                }
            )
        # step 6: a new run
        moment = self.clock()
        folder = self.runs / f"{short_name}_{stamp(moment)}"
        while folder.exists():  # two starts in one second: the next second's name
            moment += datetime.timedelta(seconds=1)
            folder = self.runs / f"{short_name}_{stamp(moment)}"
        folder.mkdir(parents=True)
        write_json(
            folder / "run.json",
            {
                "short_name": short_name,
                "created": stamp(moment),
                "status": "",
                "finished": False,
                "last_active": stamp(self.clock()),
                "retain_unfinished_days": DEFAULT_RETAIN_UNFINISHED
                if retain_unfinished is None
                else retain_unfinished,
                "retain_finished_days": DEFAULT_RETAIN_FINISHED
                if retain_finished is None
                else retain_finished,
            },
        )
        holders = {**holders, folder.name: self.point(folder.name)}
        return self.report(folder, "created", holders, pruned)

    def held(self) -> Path | None:
        """The run this process holds, or None."""
        me = self.me()
        if me is None:
            return None
        record = self.pointers().get(me[0])
        if record is None or not self.live(me[0], record):
            return None
        folder = self.runs / record["run"]
        return folder if (folder / "run.json").is_file() else None

    def current_run(self) -> dict:
        folder = self.held()
        if folder is None:
            return {"run": None}
        holders = self.holders(self.clean_pointers())
        return {**self.view(folder, holders), "run_json": self.read(folder)}

    def listing(self) -> dict:
        holders = self.holders(self.clean_pointers())
        return {"runs": [self.view(f, holders) for f in self.folders()]}

    def resume(self, name: str) -> dict:
        folder = self.folder(name)
        me = self.me()
        holders = self.holders(self.clean_pointers())
        holder = holders.get(folder.name)
        if holder is not None and (me is None or holder != me[0]):
            raise RunError(
                {
                    "error": f"run {folder.name} is held by agent process {holder}",
                    "run": self.view(folder, holders),
                }
            )
        holders = {**holders, folder.name: self.point(folder.name)}
        self.touch(folder)
        return {**self.view(folder, holders), "run_json": self.read(folder)}

    def finish(self) -> dict:
        folder = self.held()
        if folder is None:
            raise RunError(
                {
                    "error": "this agent process holds no run: `/symposium run start` first"
                }
            )
        self.touch(folder, finished=True)
        holders = self.holders(self.clean_pointers())
        return {**self.view(folder, holders), "run_json": self.read(folder)}

    def remove(self, name: str) -> dict:
        folder = self.folder(name)
        holders = self.holders(self.clean_pointers())
        if folder.name in holders:
            raise RunError(
                {
                    "error": f"run {folder.name} is held by agent process "
                    f"{holders[folder.name]}",
                    "run": self.view(folder, holders),
                }
            )
        size = size_of(folder)
        shutil.rmtree(folder)
        return {"removed": [{"run": folder.name, "bytes": size}], "freed_bytes": size}

    def prune(self) -> dict:
        holders = self.holders(self.clean_pointers())
        return self.prune_expired(holders)


def option(rest: list, name: str) -> str | None:
    for i, arg in enumerate(rest):
        if arg == name and i + 1 < len(rest):
            return rest[i + 1]
        if arg.startswith(name + "="):
            return arg.split("=", 1)[1]
    return None


def days(rest: list, name: str) -> int | None:
    value = option(rest, name)
    if value is None:
        return None
    if not value.isdigit():
        raise RunError({"error": f"{name} takes a whole number of days, not {value!r}"})
    return int(value)


def command(
    rest: list,
    home: Path | None = None,
    agent: AgentProcess | None = None,
    clock=utcnow,
):
    """`/symposium run <subcommand> …` -> (exit code, the JSON object to print). `clock` is the
    time the run's activity and expiry are read against."""
    if not rest or rest[0] in ("-h", "--help"):
        return 0, {"usage": USAGE}
    sub, args = rest[0], rest[1:]
    try:
        runs = Runs(option(args, "--skill") or "", home, agent, clock)
        if sub == "start":
            answer = runs.start(
                option(args, "--short-name") or "",
                days(args, "--retain-unfinished"),
                days(args, "--retain-finished"),
                pool="--pool" in args,
            )
        elif sub == "current":
            answer = runs.current_run()
        elif sub == "list":
            answer = runs.listing()
        elif sub == "resume":
            answer = runs.resume(option(args, "--run") or "")
        elif sub == "finish":
            answer = runs.finish()
        elif sub == "remove":
            answer = runs.remove(option(args, "--run") or "")
        elif sub == "prune":
            answer = runs.prune()
        else:
            return 1, {"error": f"unknown run command '{sub}'", "usage": USAGE}
    except RunError as e:
        return 1, e.report
    return 0, answer
