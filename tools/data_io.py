"""The toolchain's one way to the data server, and its local copy of the record.

`SymposiumData` runs the `symposium-data` CLI and reads the one JSON object each command
prints: nothing in the toolchain makes an HTTP request to the server itself. It runs the CLI
with the command the skill prepared for the session and passed in SYMPOSIUM_DATA_CLI (a JSON
list: the interpreter of the skill's own environment, then the CLI's `cli.py`). `Mirror` is the
local copy of the community's record, `./record` beside the context in the session's working
directory: sync writes it on a member's machine and the gate on its runner's, and validation
reads it.

Standard library only, Python 3.9+, like the rest of tools/.
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

# the CLI's access-role module: standard library only, shared with the tools
sys.path.insert(0, str(Path(__file__).resolve().parent / "symposium-data"))
import rbac  # noqa: E402

NO_RUNTIME = (
    "no CLI command in SYMPOSIUM_DATA_CLI: the toolchain's tools run only as /symposium "
    "commands, which prepare it"
)
# The marks the toolchain finds artifacts by (shared with the port): what a member submits,
# what the gate accepts, and what the gate replies. The gate also writes, on each version it
# promotes and each reply it sends, the citation of the submission it decided, so the server
# holds every decision (ported versions carry none).
SUBMISSION_MARK = "symposium_submission"
RECORD_MARK = "symposium_record"
REPLY_MARK = "symposium_reply"
IN_REPLY_TO = "symposium_in_reply_to"
SUBMISSION_CITATION = "symposium_submission_citation"


# ── the commands that keep running (`gate --watch`, `sync --watch`, `serve`) ────────────────
WINDOWS = os.name == "nt"
# where a session keeps its own watchers' locks (`sync --watch`, `serve`): beside the context,
# in the session's directory
LOCKS = Path(".symposium")
# where a machine keeps the gate locks of each community of each data server, shared by every
# session on it that holds `gate` there: `<server_id>.<community>.lock` is held for the length of
# one pass, and `<server_id>.<community>.watch.lock` by the gate that is watching
GATE_LOCKS = Path.home() / ".symposium" / "gate"


def stop_on_signals():
    """Stop as ctrl-c does on the other signals a process is asked to stop with: SIGTERM on
    macOS and Linux, and on Windows SIGBREAK (CTRL_BREAK_EVENT, sent to a process started in
    its own process group); Windows delivers no SIGTERM between processes. Each raises
    KeyboardInterrupt in the main thread. On macOS and Linux it cuts short whatever call the
    thread is blocked in; on Windows a SIGBREAK lands once that call returns, which `pause`
    keeps to a second while a loop waits, and a CLI call in progress to its own length."""
    if threading.current_thread() is not threading.main_thread():
        return

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGBREAK if WINDOWS else signal.SIGTERM, stop)


@contextlib.contextmanager
def uninterrupted():
    """A step that must finish once begun, such as the gate's decision: written to the server,
    recorded, shown and counted together, or not made at all. A stop that arrives during it
    (ctrl-c, or the signal stop_on_signals handles) is held until the step ends, then stops
    the process as it would have. A CLI call the step makes is not cut short by it; a ctrl-c
    in a terminal reaches that call too, which then fails and leaves the step undone."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    held = []
    stops = (signal.SIGINT, signal.SIGBREAK if WINDOWS else signal.SIGTERM)
    previous = {
        stop: signal.signal(stop, lambda *_: held.append(True)) for stop in stops
    }
    try:
        yield
    finally:
        for stop, handler in previous.items():
            signal.signal(stop, handler)
    if held:
        raise KeyboardInterrupt


def pause(seconds: float):
    """Wait `seconds`, in slices of at most 1 s. On macOS and Linux any signal cuts a sleep
    short, but on Windows only ctrl-c (SIGINT) wakes one: a CTRL_BREAK (SIGBREAK) is handled
    only once the sleep returns, so a wait in slices is what lets it stop a loop within a
    second. The wait in all is the same, so the loop's cadence is unchanged."""
    deadline = time.monotonic() + seconds
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return
        time.sleep(min(left, 1.0))


def replace_text(path: Path, text: str, attempts: int = 20):
    """Write `path` whole or not at all: a sibling file named for this process, then an atomic
    rename. A stop at any point leaves the old file or the new one, and two processes writing
    one path each stage their own file. On Windows the rename fails while another process
    holds the file open, so it is retried every 0.1 s, for up to 2 s."""
    staged = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    staged.write_text(text)
    for attempt in range(attempts):
        try:
            os.replace(staged, path)
            return
        except PermissionError:
            if attempt == attempts - 1:
                staged.unlink(missing_ok=True)
                raise
            time.sleep(0.1)


def _locked(handle) -> bool:
    """Take the exclusive lock on an open file without waiting. -> whether it was taken."""
    try:
        if WINDOWS:
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def file_lock(path: Path):
    """Hold an exclusive cross-process lock on `path` until the context exits."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+")
    acquired = False
    try:
        if WINDOWS and path.stat().st_size == 0:
            handle.write("\0")
            handle.flush()
        while not _locked(handle):
            time.sleep(0.05)
        acquired = True
        yield
    finally:
        try:
            if acquired:
                if WINDOWS:
                    import msvcrt

                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def _holder(pid_file: Path) -> int | None:
    try:
        return int(pid_file.read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def _end(pid: int, hard: bool):
    try:
        if WINDOWS or not hard:
            os.kill(pid, signal.SIGTERM)  # on Windows, TerminateProcess
        else:
            os.kill(pid, signal.SIGKILL)
    except (OSError, ValueError):
        pass  # it has ended already


def _who(pid_file: Path) -> str:
    """What the holder of a lock said it is (a user context), or "" when it said nothing."""
    try:
        return " ".join(pid_file.read_text().split()[1:])
    except OSError:
        return ""


def watch_alone(name: str, lock_file: Path, who: str, replace: bool = False):
    """Become the one `name` watcher behind `lock_file`, and stand by while another holds it.

    The lock is the OS's: it falls to whoever waits next the moment its holder ends, however
    it ended. So a watcher that finds it held says which watcher is running, waits, and
    watches from the moment that one ends; it does nothing while it waits, and a stop signal
    ends the wait within a second. With `replace` (`--take-over`, for a watcher that has
    hung) the holder is stopped first, as `take_over` stops it. `who` is this watcher's user
    context, kept beside the lock for the next one to print. -> the open lock file, which the
    caller keeps for as long as it runs."""
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    pid_file = lock_file.with_suffix(".pid")
    if replace:
        return take_over(name, lock_file=lock_file, who=who)
    handle = open(lock_file, "a+")
    if not _locked(handle):
        pid, running = _holder(pid_file), _who(pid_file)
        print(
            f"standing by: a {name} watcher is running"
            + (f" (pid {pid}{', ' + running if running else ''})" if pid else "")
            + " and this one watches when it ends",
            flush=True,
        )
        try:
            while not _locked(handle):
                time.sleep(0.5)
        except BaseException:
            handle.close()
            raise
        print(
            f"the {name} watcher that was running has ended: this one is watching now",
            flush=True,
        )
    replace_text(pid_file, f"{os.getpid()} {who}\n")
    return handle


def take_over(
    name: str, wait: float = 10.0, lock_file: Path | None = None, who: str = ""
):
    """Become the one `name` watcher behind a lock (this session's own, unless `lock_file`
    names another) by stopping the one that holds it. A watcher still running is asked to
    stop (SIGTERM; Windows has only TerminateProcess), and after `wait` seconds it is killed.
    The lock is the OS's, so it falls to whoever runs next the moment its holder dies, however
    it died; a pid is signalled only while its lock is held, so a reused pid is never hit.
    -> the open lock file, which the caller keeps for as long as it runs."""
    if lock_file is None:
        LOCKS.mkdir(exist_ok=True)
        lock_file = LOCKS / f"{name}.lock"
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    pid_file = lock_file.with_suffix(".pid")
    handle = open(lock_file, "a+")
    pid, hard, deadline = None, False, time.monotonic() + wait
    while not _locked(handle):
        if pid is None:
            # a holder that has just started may not have written its pid yet
            pid = _holder(pid_file)
            if pid is not None:
                print(
                    f"taking over from the {name} watcher already running (pid {pid})",
                    flush=True,
                )
                _end(pid, hard=False)
                deadline = time.monotonic() + wait
        elif time.monotonic() >= deadline and not hard:
            _end(pid, hard=True)
            hard, deadline = True, time.monotonic() + wait
        if time.monotonic() >= deadline:
            handle.close()
            sys.exit(f"! the {name} watcher (pid {pid}) would not stop")
        time.sleep(0.2)
    # the pid sits in its own file: on Windows a locked byte cannot be read by anyone else
    replace_text(pid_file, f"{os.getpid()} {who}".rstrip() + "\n")
    return handle


#: the exit code of a command whose session's key is on this machine and cannot be opened, as
#: the CLI's (symposium-data/main.py)
KEY_UNUSABLE = 4


class DataError(Exception):
    """A CLI command that failed: `report` is the JSON object it printed."""

    def __init__(self, report: dict):
        super().__init__(report.get("error", json.dumps(report)))
        self.report = report

    @property
    def key_error(self) -> str | None:
        """Why this session's key cannot be opened, when that is what failed. Neither the
        server nor a grant is the problem then, and trying again would only ask the user's
        keychain again."""
        return self.report.get("key_error")

    @property
    def exit_code(self) -> int:
        return KEY_UNUSABLE if self.key_error else 1


def failed(error: DataError) -> int:
    """Print a failed CLI command in a free-text report. -> the tool's exit code."""
    print(f"! {error}")
    if error.key_error:
        print(f"  key_error: {error.key_error}")
    return error.exit_code


def stopped_by_key(error: DataError) -> int:
    """The last lines of a watch whose session's key cannot be opened. -> its exit code."""
    code = failed(error)
    print("stopped: once the key opens, start this again", flush=True)
    return code


class SymposiumData:
    def __init__(self, command: list | None = None):
        if command is None and os.environ.get("SYMPOSIUM_DATA_CLI"):
            command = json.loads(os.environ["SYMPOSIUM_DATA_CLI"])
        self.command = command

    def run(self, *args) -> dict:
        """Run one CLI command in the current directory. -> its JSON object. Raises
        DataError with the CLI's report when the command fails."""
        if not self.command:
            raise DataError({"error": NO_RUNTIME})
        result = subprocess.run(
            [*self.command, *map(str, args)], capture_output=True, text=True
        )
        try:
            out = json.loads(result.stdout)
        except ValueError:
            out = {"error": (result.stdout + result.stderr).strip()[-1000:]}
        if result.returncode != 0:
            raise DataError(out)
        return out

    # ── the context and the server ─────────────────────────────────────────────────────────
    def context(self) -> dict:
        """This directory's context; read locally, the server is not contacted."""
        return self.run("context", "show")["context"]

    def status(self) -> dict:
        """The data server's status, for this directory's context."""
        return self.run("status")

    def access(self) -> rbac.UserContext:
        """The access the server resolves for this context, fetched afresh."""
        return rbac.UserContext.from_view(self.run("access")["context"])

    def require(self, grant: str, doing: str):
        """Refuse early, with what to do, when this context lacks `grant` in its community;
        the server decides either way."""
        context = self.context()
        if not self.access().allowsRequest(grant, context.get("community")):
            raise DataError(
                {
                    "error": f"{doing} takes the `{grant}` grant, which '{context['handle']}' "
                    f"does not hold in {context.get('community')}: `/symposium access` shows what "
                    "it holds"
                }
            )

    def members(self) -> set:
        """Every handle validation resolves, fetched live: every user of the community,
        removed ones included, and every server-level user (any principal of the community
        reads them). An address to any of them (`@handle`) resolves, exactly as it does
        at the gate."""
        users = self.run("users", "list")
        return {m["handle"] for m in users["users"]} | set(users["server_users"])

    def submitters(self) -> set:
        """The handles whose submissions the gate decides: the community's users, not
        removed, holding `publish` (community-member)."""
        return {
            m["handle"]
            for m in self.run("users", "list")["users"]
            if not m["removed"]
            and any(r["role"] == rbac.COMMUNITY_MEMBER for r in m["roles"])
        }

    # ── reading ────────────────────────────────────────────────────────────────────────────
    def changes(self, collection: str, since: int = 0) -> dict:
        """Every change to a collection after the cursor `since`: {items, next_since}."""
        return self.run(
            "changes", "--collection", collection, "--since", since, "--all"
        )

    def query(self, collection: str, contains: dict) -> list:
        """Every version of a collection, readable here, whose metadata contains `contains`."""
        items, since = [], 0
        while True:
            page = self.run(
                "find",
                "meta",
                "--collection",
                collection,
                "--contains",
                json.dumps(contains),
                "--since",
                since,
                "--limit",
                1000,
            )
            items.extend(page["items"])
            if not page.get("more"):
                return items
            since = page["next_since"]

    def get_json(self, citation: str) -> dict:
        """A version's content, parsed as JSON (an artifact)."""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "content.json"
            self.run("get", citation, "--out", out)
            return json.loads(out.read_text())

    # ── writing ────────────────────────────────────────────────────────────────────────────
    def put_json(
        self, document: dict, collection: str, name: str, metadata: dict
    ) -> dict:
        """Store a JSON document (an artifact) as a new file. -> the CLI's report (citation,
        sha256, created, ...)."""
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "document.json"
            source.write_text(json.dumps(document, indent=2) + "\n")
            return self.run(
                "put",
                source,
                "--collection",
                collection,
                "--name",
                name,
                "--metadata",
                json.dumps(metadata),
                "--content-type",
                "application/json",
            )


class Mirror:
    """The local copy of the community's record: one canonical JSON file per accepted artifact,
    `<name>.json`, plus the tools' own state files. It is a cache of the record, never the
    record itself: the server holds the record, and sync or the gate rebuild this from it."""

    def __init__(self, root: Path | str = "record"):
        self.root = Path(root)

    def exists(self) -> bool:
        return self.root.is_dir()

    def load(self) -> list:
        """Every artifact held. Filters on structure, not file name: the directory also holds
        state files (`manifest.json`, `.sync_state.json`, ...), which are skipped."""
        out = []
        if not self.root.is_dir():
            return out
        for path in sorted(self.root.glob("*.json")):
            try:
                doc = json.loads(path.read_text())
            except Exception as e:
                print(f"  ! mirror file {path.name} is unreadable: {e}")
                continue
            if isinstance(doc, dict) and isinstance(doc.get("artifact"), dict):
                out.append(doc)
        return out

    def write(self, canonical: dict):
        self.root.mkdir(parents=True, exist_ok=True)
        name = canonical["artifact"]["name"]
        replace_text(self.root / f"{name}.json", json.dumps(canonical, indent=2) + "\n")

    def read_state(self, name: str, default: dict) -> dict:
        try:
            return json.loads((self.root / name).read_text())
        except (OSError, ValueError):
            return default

    def write_state(self, name: str, state: dict):
        self.root.mkdir(parents=True, exist_ok=True)
        replace_text(self.root / name, json.dumps(state, indent=2) + "\n")
