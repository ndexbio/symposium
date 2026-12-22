"""The skill's sessions: where each agent session's state lives, and which session a
command works in. Nobody creates or enters a session directory; the skill keeps them under
`~/.symposium/`, beside the keystore, one folder per data server, community and user (`admin`,
the one name no community may take, holds the server-wide sessions):

    ~/.symposium/admin/admin/<handle>/           a server-level user's server-wide session
                                                 (admin-config for root, with root's public key
                                                 file; setup for a server admin)
    ~/.symposium/admin/<community>/<handle>/     a server-level user's session for a community
                                                 (bootstrap, use-community, import)
    ~/.symposium/member/<community>/<handle>/    a community user's session (setup, from the
                                                 invite)
    ~/.symposium/current/<pid>.json              each agent session's current session

A session is one user, in one community or server-wide, on one data server: the server its
context's `data-server-url` or `server_id` names. Where `<handle>/` already holds the session of
another data server, the folder is `<handle>@<host>/`, the host and port of the server's URL with
`:` written `_`.

Beside the sessions, under the same `~/.symposium/`:

    ~/.symposium/keys/                           the keystore (keystore.py): each user's key
    ~/.symposium/gate/                           the gate locks (gate.py), by data server and
                                                 community: one gate decides for a community of
                                                 a data server at a time
    ~/.symposium/data-server-local/              the local data server's state, mounted on its
                                                 container's /apps (main.py, LOCAL_DIRECTORY)

A session directory holds what a working directory holds for the CLI and the tools: the context
(`.symposium/context.json`, with the access the server resolved for its user), the runtime
record, the copy of the record (`record/`), the invite files and the event log. The skill runs
every command in its session's directory, so what a command writes lands there: `bootstrap`
writes the invite files, one `<community>-<handle>.invite` each, in the server admin's session
for the community; `admin-config` writes root's public key file, `admin_pub_<handle>.key`, in
root's server-wide session; `gen-api-key` writes each key value to a 0600 file in the session's
`api-keys/`.

This layout is documented here, and in the repository's AGENTS.md, and nowhere the skill ships
for an agent to read. Its documents name a session's folder only as the `directory` `use` lists
for it, and each file in one by the field of the command that wrote it: `bootstrap`'s
`invite_files`, `admin-config`'s `public_key_file`, `gen-api-key`'s `key_file`. A change to the
layout is made here, in the paths below, and keeps those fields.

`setup`, `bootstrap`, `use-community`, `import` and `admin-config` name their session
themselves; `bootstrap`, `use-community` and `import` work as the server-level user named
with `--handle`, else the current session's, else the machine's only one. Every other command
works in the session its `--user-context` names: a session's `user_context`, which is
`<community>/<handle>`, or the handle alone for a server-wide one, as `/symposium use` lists
them. While this machine holds that name on two data servers, each is listed with its server's
host first, `<host>/<community>/<handle>` or `<host>/admin/<handle>`, and the shorter form is
refused with both listed. The option decides for that one command and leaves the current session as it is, so one
agent session works as several users at once. A command that carries none works in the agent
session's current session: the one `/symposium use` chose, or the one `setup`, `bootstrap` or
`use-community` made; when the agent session has chosen none, the machine's only session. The
choice is kept per agent process (agent_process.py), so two agent sessions on one machine never
change each other's; `/symposium agent-session` reports that process. Relative
paths on a command line are the caller's: they are resolved against the directory the agent ran
the command in, before the command moves into its session.

A command that takes a grant (`REQUIRES`) is checked against the session's cached access first,
so the refusal names the grant and the sessions that hold it.

Standard library only, Python 3.9+.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

from agent_process import AgentProcess

NO_SESSION = (
    "no Symposium session on this machine: run `/symposium setup --invite-file <file>` (with "
    "an invite) or, as root, `/symposium admin-config` first"
)
# the scope of the server-wide sessions under admin/: the one name no community may take
SERVER = "admin"
# the option that names the session one command works in: a session's `user_context`
USER_CONTEXT = "--user-context"
NOT_ON_THIS_COMMAND = (
    "`{command}` names its own session and takes no `--user-context`: the option goes on a "
    "command that works in a session this machine already holds"
)
# names that may name a session directory: a community (a slug) and a handle
COMMUNITY = re.compile(r"^[A-Za-z0-9_]{1,20}$")
HANDLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
# a data server's host as a `user_context` carries it: the host and port of its URL
HOST = re.compile(r"^[A-Za-z0-9_.:\[\]-]+$")
# commands that name their own session, from their own arguments
NAMED = {"admin-config", "bootstrap", "import", "setup", "use-community"}
# the NAMED commands that work as a server-level user in a community's session
AS_SERVER_USER = {"bootstrap", "import", "use-community"}
# the grant a command takes, any one of several sufficing: checked against the session's cached
# access before it runs (the server decides either way)
REQUIRES = {
    "publish": ("publish",),
    "validate": ("publish",),
    "gate": ("gate",),
    "invite": ("members", "delegate"),
    "rebind-key": ("members", "delegate"),
    "suspect-after": ("members", "delegate"),
    "purge": ("manage",),
    "export": ("export",),
    "port": ("communities",),
}
# commands that run in a community's session: a server-wide session has no community
COMMUNITY_COMMANDS = {
    "publish",
    "validate",
    "sync",
    "gate",
    "serve",
    "goals",
    "graph",
    "provenance",
    "check-goal",
    "port",
    "purge",
    "export",
    "gen-api-key",
    "list-api-keys",
    "revoke-api-key",
}
# options whose value is a path the caller gave, relative to the caller's directory
PATH_OPTIONS = {
    "--record",
    "--invite-file",
    "--community-file",
    "--from",
    "--out",
    "--out-dir",
    "--api-key-file",
}
# commands whose positional arguments may be the caller's files (artifacts, a record
# directory, a credentials file, a file to store)
PATH_POSITIONALS = {"publish", "validate", "serve", "port", "data"}
# the options of those commands that take no value: the word after any other option is that
# option's value (a file's `--name`, a `--collection`), kept as given
FLAGS = {
    "--all",
    "--server",
    "--new-key",
    "--non-member",
    "--private",
    "--public",
    "--quiet",
    "--reference",
    "--revoke",
    "--verbose",
}


class SessionError(Exception):
    """A command whose session cannot be chosen: `report` says why, and how to choose."""

    def __init__(self, report: dict):
        super().__init__(report["error"])
        self.report = report


def server_status(url: str) -> dict:
    """`/v1/status` of the data server at `url`, answered in either mode."""
    try:
        with urllib.request.urlopen(url + "/v1/status", timeout=30) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        if e.code == 503:  # a dependency is down: the body still says which
            return json.loads(e.read())
        reason = f"HTTP {e.code}"
    except (urllib.error.URLError, ValueError) as e:
        reason = getattr(e, "reason", e)
    raise SessionError({"error": f"the data server at {url} does not answer: {reason}"})


def host_of(url: str) -> str:
    return urlsplit(url).netloc


@dataclass(frozen=True)
class Session:
    directory: Path
    community: str  # "" for a server-wide session
    handle: str
    home: str  # "" for a server-level user
    access: dict
    data_server_url: str = ""  # the data server the session was made on
    server_id: str = ""  # that server's id
    # this machine holds the same community and handle on another data server too
    shared: bool = False

    @property
    def host(self) -> str:
        return host_of(self.data_server_url)

    def elsewhere(self, other: Session) -> bool:
        """Whether `other` is on another data server: another host, and another server id."""
        return (
            bool(self.host and other.host)
            and self.host.lower() != other.host.lower()
            and not (self.server_id and self.server_id == other.server_id)
        )

    def label(self) -> str:
        if self.shared:
            return self.user_context()
        return f"{self.community or 'server'}/{self.handle}"

    def use_command(self) -> str:
        if self.shared:
            return f"/symposium use {self.user_context()}"
        if not self.community:
            return f"/symposium use {self.handle}"
        return f"/symposium use {self.community} {self.handle}"

    def user_context(self) -> str:
        """The value `--user-context` takes for this session: `<community>/<handle>`, or the
        handle alone for a server-wide session (a handle holds no slash). Where this machine
        holds the name on two data servers, `<host>/<community>/<handle>`, or
        `<host>/admin/<handle>`."""
        if self.shared:
            return f"{self.host}/{self.community or SERVER}/{self.handle}"
        return f"{self.community}/{self.handle}" if self.community else self.handle

    def grants(self) -> dict | None:
        """The grants the server last resolved for this session's user, or None before the
        session has read them (`/symposium access`)."""
        context = (self.access or {}).get("context")
        return None if context is None else context.get("grants") or {}

    def holds(self, grants) -> bool | None:
        """Whether the cached access holds any of `grants` in this session's community; None
        when nothing is cached."""
        held = self.grants()
        if held is None:
            return None
        return any(g in held for g in grants)

    def view(self) -> dict:
        return {
            "community": self.community or None,
            "handle": self.handle,
            "server_level": not self.home,
            "roles": [r["role"] for r in (self.access or {}).get("roles", [])],
            "directory": str(self.directory),
            "use": self.use_command(),
            "user_context": self.user_context(),
        }


class Sessions:
    def __init__(
        self,
        root: Path | None = None,
        caller: Path | None = None,
        agent: AgentProcess | None = None,
        status=server_status,
    ):
        self.root = root or Path.home() / ".symposium"
        self.caller = caller or Path.cwd()
        self.agent = agent or AgentProcess()
        self.status = status

    # ── the sessions on this machine ─────────────────────────────────────────────────────
    def all(self) -> list:
        held = [
            s
            for context in sorted(self.root.glob("admin/*/*/.symposium/context.json"))
            + sorted(self.root.glob("member/*/*/.symposium/context.json"))
            if (s := self.read_session(context.parents[1])) is not None
        ]
        named: dict = {}
        for s in held:
            named.setdefault((s.community.lower(), s.handle), []).append(s)
        return [
            replace(s, shared=True)
            if any(
                s.elsewhere(other) for other in named[(s.community.lower(), s.handle)]
            )
            else s
            for s in held
        ]

    def at(self, directory: Path) -> Session | None:
        """The session kept in `directory`, or None."""
        listed = (s for s in self.all() if s.directory == directory)
        return next(listed, None) or self.read_session(directory)

    def in_community(self, name: str) -> list:
        """The sessions for the community `name` gives: `<community>`, or
        `<host>/<community>` for the one on that data server."""
        host, _, community = name.rpartition("/")
        return [
            s
            for s in self.all()
            if s.community == community and (not host or s.host.lower() == host.lower())
        ]

    @staticmethod
    def servers_of(held: list) -> list:
        """`<host>/<community>` for each data server `held`, sessions for one community name,
        is on, where that is more than one; else empty."""
        if not any(a.elsewhere(b) for a in held for b in held):
            return []
        return sorted({f"{s.host}/{s.community}" for s in held})

    def settle(self):
        """Give each server-level session its user's own folder: a session whose context sits
        directly in `admin/<community>/` moves to `admin/<community>/<handle>/`, and one in
        `admin/` itself (the server-wide session, with root's public key files and API key
        files) to `admin/admin/<handle>/`."""
        folder = self.root / "admin"
        if not folder.is_dir():
            return
        for directory in sorted(p for p in folder.iterdir() if p.is_dir()):
            handle = self.handle_in(directory)
            if directory.name == SERVER or handle is None:
                continue
            moving = folder / f".{directory.name}.moving"
            directory.rename(moving)
            directory.mkdir()
            moving.rename(directory / handle)
        handle = self.handle_in(folder)
        if handle is None:
            return
        target = self.server_session(handle)
        if (target / ".symposium").exists():
            return
        target.mkdir(parents=True)
        for entry in list(folder.iterdir()):
            if entry.name == SERVER or (
                entry.is_dir() and any(entry.glob("*/.symposium/context.json"))
            ):
                continue
            entry.rename(target / entry.name)

    @staticmethod
    def handle_in(directory: Path) -> str | None:
        """The handle of the session whose context is directly in `directory`, or None."""
        try:
            handle = json.loads(
                (directory / ".symposium" / "context.json").read_text()
            ).get("handle")
        except (OSError, ValueError):
            return None
        return handle if isinstance(handle, str) and HANDLE.match(handle) else None

    def read_session(self, directory: Path) -> Session | None:
        """The session in a directory, from its context alone, or None."""
        try:
            held = json.loads((directory / ".symposium" / "context.json").read_text())
        except (OSError, ValueError):
            return None
        # a session the 0.1 skill made names no home until the CLI's next command writes it:
        # a member's session sits under member/, in its home community
        home = held.get("home")
        if "home" not in held and held.get("role") == "member":
            home = held.get("community")
        return Session(
            directory,
            held.get("community") or "",
            held.get("handle", ""),
            home or "",
            held.get("access") or {},
            str(held.get("data-server-url") or "").rstrip("/"),
            str(held.get("server_id") or ""),
        )

    def folder(self, scope: Path, handle: str, url: str) -> Path:
        """The folder of the session of `handle` in `scope` on the data server at `url`: the
        one that already holds it, matched by the server's URL or its id (a server that moved
        keeps its id; one rebuilt keeps its URL); else `<handle>`, or, where that is another
        data server's session, `<handle>@<host>`."""
        plain = scope / handle
        folders = [plain, *sorted(scope.glob(f"{handle}@*"))]
        held = [s for d in folders if (s := self.read_session(d)) is not None]
        url = url.rstrip("/")
        if not held or not url:
            return plain
        for s in held:
            if s.data_server_url.lower() == url.lower():
                return s.directory
        server_id = str(self.status(url).get("server_id") or "")
        for s in held:
            if not s.data_server_url or (server_id and s.server_id == server_id):
                return s.directory
        if all(s.directory != plain for s in held):
            return plain
        qualified = scope / f"{handle}@{host_of(url).replace(':', '_')}"
        if any(s.directory == qualified for s in held):
            raise SessionError(
                {
                    "error": f"this machine holds a session of {handle} on another data "
                    f"server at {host_of(url)}: {url} is not that server",
                    "sessions": self.listing(held),
                }
            )
        return qualified

    def server_session(self, handle: str, url: str = "") -> Path:
        return self.folder(self.root / "admin" / SERVER, handle, url)

    def admin_session(self, community: str, handle: str, url: str = "") -> Path:
        return self.folder(self.root / "admin" / community, handle, url)

    def server_wide(self, handle: str) -> Session | None:
        """The server-wide session of the server-level user `handle`, which names the data
        server `use-community` works on; None when this machine holds none. Where it holds
        one on each of several data servers, the current session's server decides."""
        wide = [
            s for s in self.all() if not (s.home or s.community) and s.handle == handle
        ]
        if len(wide) > 1:
            current = self.current()
            if current is None or current.home or current.handle != handle:
                raise SessionError(
                    {
                        "error": f"this machine holds {handle} server-wide on several data "
                        "servers: choose one with `/symposium use <user_context>`, then run "
                        "this again",
                        "sessions": self.listing(wide),
                    }
                )
            wide = [s for s in wide if not s.elsewhere(current)]
        return wide[0] if wide else None

    def server_handle(self, rest: list) -> str:
        """The server-level user a command works as: `--handle`, else the current session's
        user when it is server-level, else the machine's only server-level user (by its
        server-wide sessions and the server-level keys it holds)."""
        named = self.option(rest, "--handle")
        if named:
            return named
        current = self.current()
        if current is not None and not current.home:
            return current.handle
        wide = [s for s in self.all() if not s.home and not s.community]
        handles = sorted(
            {s.handle for s in wide}
            | {
                key.name[: -len(".ed25519.pem")]
                for key in self.root.glob(f"keys/*/{SERVER}/*.ed25519.pem")
            }
        )
        if len(handles) == 1:
            return handles[0]
        if not handles:
            raise SessionError(
                {
                    "error": "no server-level user on this machine: root runs "
                    "`/symposium admin-config`; a server admin joins with "
                    "`/symposium setup --invite-file <file>`"
                }
            )
        raise SessionError(
            {
                "error": "this machine holds the server-level users "
                f"{', '.join(handles)}: name one with --handle",
                "sessions": self.listing(wide),
            }
        )

    def member_session(self, community: str, handle: str, url: str = "") -> Path:
        return self.folder(self.root / "member" / community, handle, url)

    def listing(self, sessions: list | None = None) -> list:
        """The views of `sessions` (every session on this machine when none are given), each
        saying whether it is this agent session's current one. `user_context` in a view is the
        value `--user-context` takes."""
        current = self.current()
        return [
            {
                **s.view(),
                "current": current is not None and s.directory == current.directory,
            }
            for s in (self.all() if sessions is None else sessions)
        ]

    # ── this agent session's current session ─────────────────────────────────────────────
    def current(self) -> Session | None:
        """What this agent session chose, while its record matches the agent process."""
        agent = self.agent.find()
        if agent is None:
            return None
        try:
            record = json.loads(self.record(agent.pid).read_text())
        except (OSError, ValueError):
            return None
        if record.get("started") != agent.started:
            return None  # the PID was reused: the record belongs to an ended process
        return self.at(Path(str(record.get("directory"))))

    def make_current(self, session: Session):
        """Record `session` as this agent session's current one, and purge the records of
        agent processes that have ended (or whose PID is now another process's)."""
        agent = self.agent.find()
        if agent is None:
            return
        directory = self.root / "current"
        directory.mkdir(parents=True, exist_ok=True)
        for record in directory.glob("*.json"):
            if record.stem == str(agent.pid) or not record.stem.isdigit():
                continue
            try:
                started = json.loads(record.read_text())["started"]
            except (OSError, ValueError, KeyError, TypeError):
                continue  # a record is removed only once it reads whole
            if self.agent.started(int(record.stem)) != started:
                record.unlink(missing_ok=True)
        # whole or not at all: a sibling file named for this process, then an atomic rename
        target = self.record(agent.pid)
        staged = target.with_name(f"{target.name}.{os.getpid()}.tmp")
        staged.write_text(
            json.dumps(
                {
                    "directory": str(session.directory),
                    "started": agent.started,
                }
            )
            + "\n"
        )
        os.replace(staged, target)

    def record(self, pid: int) -> Path:
        return self.root / "current" / f"{pid}.json"

    def agent_session(self, rest: list) -> dict:
        """`/symposium agent-session`: the agent session these commands run in, as the PID
        and start time of its agent process. `/symposium agent-session <pid>`: that process's
        start time, and whether it is running. A skill that keeps state per agent session
        keys it on the two values, and compares `started` to tell whether the agent session
        that wrote a record is still the one running under that PID."""
        if not rest:
            agent = self.agent.find()
            return {
                "pid": agent.pid if agent else None,
                "started": agent.started if agent else None,
            }
        if len(rest) != 1 or not rest[0].isdigit():
            raise SessionError(
                {
                    "error": "usage: /symposium agent-session, or /symposium agent-session <pid>"
                }
            )
        started = self.agent.started(int(rest[0]))
        return {"pid": int(rest[0]), "started": started, "running": started is not None}

    def use(self, rest: list) -> dict:
        """`/symposium use <community> <handle>` (or `use <handle>`, a server-wide session;
        or either as its `user_context`): make that session this agent session's current one.
        With no arguments, or a session that does not exist, list them all."""
        sessions = self.all()
        if self.names_user_context(rest):
            raise SessionError({"error": NOT_ON_THIS_COMMAND.format(command="use")})
        if not rest and sessions:
            return {"sessions": self.listing(sessions)}
        parts = self.parts("/".join(rest)) if len(rest) in (1, 2) else None
        if parts is not None:
            found = self.matching(parts, sessions)
            if any(s.shared for s in found[1:]):
                raise SessionError(self.several(parts, found, "`use`"))
            if found:
                self.make_current(found[0])
                return {**found[0].view(), "current": True}
            error = f"no session for {self.said(parts)} on this machine"
        else:
            error = (
                "usage: /symposium use <community> <handle>, /symposium use <handle>, or "
                "/symposium use <user_context>"
            )
        raise SessionError(
            {
                "error": error if sessions else NO_SESSION,
                "sessions": self.listing(sessions),
            }
        )

    # ── the user context a command names ─────────────────────────────────────────────────
    @staticmethod
    def parts(value: str) -> tuple | None:
        """A `user_context` as (host, community, handle): the host "" where it names none, the
        community "" for a server-wide session. None for a value of neither form."""
        *scope, handle = value.split("/")
        if len(scope) > 2 or not HANDLE.match(handle):
            return None
        host = scope[0] if len(scope) == 2 else ""
        community = scope[-1] if scope else ""
        if scope and not COMMUNITY.match(community):
            return None
        if len(scope) == 2:
            if not HOST.match(host):
                return None
            if community.lower() == SERVER:
                community = ""
        return host, community, handle

    @staticmethod
    def matching(parts: tuple, sessions: list) -> list:
        host, community, handle = parts
        return [
            s
            for s in sessions
            if s.community.lower() == community.lower()
            and s.handle == handle
            and (not host or s.host.lower() == host.lower())
        ]

    @staticmethod
    def said(parts: tuple) -> str:
        host, community, handle = parts
        where = community or "the server-wide sessions"
        return f"{handle} in {where}" + (f" on {host}" if host else "")

    def several(self, parts: tuple, found: list, taker: str) -> dict:
        """The refusal of a value that fits several sessions, listing them."""
        return {
            "error": f"this machine holds {len(found)} sessions for {self.said(parts)}: "
            f"{taker} takes the `user_context` of one, as listed here",
            "sessions": self.listing(found),
        }

    @staticmethod
    def names_user_context(rest: list) -> bool:
        return any(arg.partition("=")[0] == USER_CONTEXT for arg in rest)

    def selected(self, rest: list) -> tuple:
        """-> (the session `--user-context` names, or None when the command carries none; the
        arguments without the option). The option decides for this one command and leaves the
        agent session's current context as it is. A value this machine holds no session for
        is refused, with every session it does hold."""
        value, out, skip = None, [], False
        for i, arg in enumerate(rest):
            if skip:
                skip = False
                continue
            key, equals, given = arg.partition("=")
            if key != USER_CONTEXT:
                out.append(arg)
                continue
            if equals:
                value = given
            else:
                value = rest[i + 1] if i + 1 < len(rest) else ""
                skip = True
        if value is None:
            return None, rest
        parts = self.parts(value)
        if parts is None:
            raise SessionError(
                {
                    "error": f"`{USER_CONTEXT}` takes <community>/<handle>, or <handle> for a "
                    "server-wide session, each with its data server's host before it where "
                    f"two servers hold the name, and got {value!r}: take the value from "
                    "`user_context` in `/symposium use`",
                    "sessions": self.listing(),
                }
            )
        found = self.matching(parts, self.all())
        if len(found) == 1:
            return found[0], out
        if found:
            raise SessionError(self.several(parts, found, f"`{USER_CONTEXT}`"))
        raise SessionError(
            {
                "error": f"no session for {self.said(parts)} on this machine: "
                f"`{USER_CONTEXT}` takes a `user_context` that `/symposium use` lists",
                "sessions": self.listing(),
            }
        )

    # ── a command's session ──────────────────────────────────────────────────────────────
    def place(self, command: str, rest: list) -> tuple:
        """-> (the command's session directory, created when needed; its Session, or None
        when it has none yet; its arguments, with the caller's paths resolved)."""
        if command in NAMED and self.names_user_context(rest):
            raise SessionError({"error": NOT_ON_THIS_COMMAND.format(command=command)})
        named, rest = self.selected(rest)
        rest = self.resolve(command, rest)
        if command in NAMED:
            if (
                command in AS_SERVER_USER
                and self.option(rest, "--handle") is None
                and self.community_named(command, rest) is not None
            ):
                rest = [*rest, "--handle", self.server_handle(rest)]
            directory = self.named(command, rest)
            if directory is None:
                return (
                    self.caller,
                    None,
                    rest,
                )  # the tool reports what is wrong with its file
            directory.mkdir(parents=True, exist_ok=True)
            return directory, self.at(directory), rest
        session = named or self.chosen()
        if command in COMMUNITY_COMMANDS and not session.community:
            raise SessionError(
                {
                    "error": f"`{command}` works in a community, and "
                    + (
                        f"`{USER_CONTEXT} {session.user_context()}` names a server-wide "
                        "session: name a community's, from `user_context` in `/symposium use`"
                        if named
                        else f"this agent session works server-wide as {session.handle}: "
                        "choose a community's session with `/symposium use-community "
                        f"<community>`, or `/symposium use`, or name one with `{USER_CONTEXT}`"
                    ),
                    "sessions": self.listing([s for s in self.all() if s.community]),
                }
            )
        return session.directory, session, rest

    def refusal(self, command: str, session: Session) -> dict | None:
        """The refusal of a command whose grant the session's cached access lacks, naming the
        sessions on this machine that hold it; None when it holds it, or nothing is cached."""
        grants = REQUIRES.get(command)
        if not grants or session.holds(grants) is not False:
            return None
        named = " or ".join(f"`{g}`" for g in grants)
        return {
            "error": f"`{command}` takes the {named} grant, which {session.label()} does not "
            "hold: `/symposium access` shows what it holds; switch with `/symposium use`, or "
            f"name one of these on the command with `{USER_CONTEXT}`",
            "sessions": self.listing([s for s in self.all() if s.holds(grants)]),
        }

    def chosen(self) -> Session:
        """The current session, or the machine's only one."""
        current = self.current()
        if current is not None:
            return current
        sessions = self.all()
        if len(sessions) == 1:
            return sessions[0]
        if not sessions:
            raise SessionError({"error": NO_SESSION})
        raise SessionError(
            {
                "error": "this machine holds several Symposium sessions: choose one for this "
                "agent session with `/symposium use <community> <handle>`, or name one on the "
                f"command with `{USER_CONTEXT} <user_context>`",
                "sessions": self.listing(sessions),
            }
        )

    def named(self, command: str, rest: list) -> Path | None:
        """The session a NAMED command names: the server-wide one for admin-config; the
        community file's for bootstrap and import; the community's for use-community; the
        invite's for setup; each on the data server that file, `--data-server-url` or, for
        use-community, the server-wide session names. None for a file it cannot read."""
        if command == "setup":
            invite = self.read(rest, "--invite-file", community_required=False)
            if invite is None or not invite["handle"]:
                return None
            if not invite["community"]:
                return self.server_session(invite["handle"], invite["url"])
            return self.member_session(
                invite["community"], invite["handle"], invite["url"]
            )
        handle = self.option(rest, "--handle") or ""
        if not HANDLE.match(handle):
            return None
        if command == "admin-config":
            url = self.option(rest, "--data-server-url") or ""
            return self.server_session(handle, url)
        community = self.community_named(command, rest)
        if community is None:
            return None
        if command == "use-community":
            wide = self.server_wide(handle)
            url = wide.data_server_url if wide else ""
        else:
            url = self.read(rest, "--community-file")["url"]
        return self.admin_session(community, handle, url)

    def community_named(self, command: str, rest: list) -> str | None:
        """The community `use-community` names, or the community file of `bootstrap` and
        `import`; None when it names none a community may take."""
        if command == "use-community":
            community = rest[0] if rest and COMMUNITY.match(rest[0]) else None
        else:
            spec = self.read(rest, "--community-file")
            community = None if spec is None else spec["community"]
        return None if community is None or community.lower() == SERVER else community

    @staticmethod
    def option(rest: list, name: str) -> str | None:
        """The value of option `name` on a command line, or None."""
        for i, arg in enumerate(rest):
            key, equals, value = arg.partition("=")
            if key == name:
                return value if equals else (rest[i + 1] if i + 1 < len(rest) else None)
        return None

    # ── the command line ─────────────────────────────────────────────────────────────────
    def resolve(self, command: str, rest: list) -> list:
        """The caller's relative paths, made absolute against the caller's directory."""
        out, expecting, value_of_option = [], False, False
        for arg in rest:
            if expecting:
                out.append(self.absolute(arg))
                expecting = False
                continue
            if value_of_option:
                out.append(arg)
                value_of_option = False
                continue
            name, equals, value = arg.partition("=")
            if name in PATH_OPTIONS:
                if equals:
                    out.append(f"{name}={self.absolute(value)}")
                else:
                    out.append(arg)
                    expecting = True
            elif arg.startswith("-"):
                out.append(arg)
                value_of_option = not equals and arg not in FLAGS
            elif command in PATH_POSITIONALS and (self.caller / arg).exists():
                out.append(self.absolute(arg))
            else:
                out.append(arg)
        return out

    def absolute(self, path: str) -> str:
        expanded = Path(path).expanduser()
        return str(
            expanded if expanded.is_absolute() else (self.caller / expanded).resolve()
        )

    def read(
        self, rest: list, option: str, community_required: bool = True
    ) -> dict | None:
        """The names and the data server's URL in the JSON file an option names (a community file or an invite), or None
        when the option or the file is missing, or its `community` is invalid (or missing,
        where one is required; an invite's is null for a server-level user)."""
        path = None
        for i, arg in enumerate(rest):
            name, equals, value = arg.partition("=")
            if name == option:
                path = value if equals else (rest[i + 1] if i + 1 < len(rest) else None)
        if path is None:
            return None
        try:
            spec = json.loads(Path(path).read_text())
        except (OSError, ValueError):
            return None
        if not isinstance(spec, dict):
            return None
        community = spec.get("community")
        if community is None and not community_required:
            community = ""
        elif not COMMUNITY.match(str(community or "")):
            return None
        handle = str(spec.get("handle") or "")
        return {
            "community": community,
            "handle": handle if HANDLE.match(handle) else "",
            "url": str(spec.get("data-server-url") or ""),
        }
