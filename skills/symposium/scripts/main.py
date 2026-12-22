#!/usr/bin/env python3
"""The `symposium` skill's entry point: every person works through `/symposium <command>`, and
this dispatches it. It never contacts a data server itself: every data interaction runs
the `symposium-data` CLI. What a person may run follows from their access roles
(`access` lists them); "who" below names the role that holds what a command takes.

    setup --invite-file <file>             anyone invited: join a community, or as a server admin
    admin-config --handle <h> --data-server-url <url>
                                           root: make root's key and its server-wide session
    bootstrap --community-file <file> [--handle <h>]
                                           server admins: create a community and its community admin's invite
    use-community <community> [--handle <h>]
                                           server admins: a session for an existing community
                                           (--handle: which server-level user, when this machine
                                           holds several)
    use [<community>] <handle>             choose this agent session's current session; alone,
                                           list every session on this machine, each with the
                                           `user_context` that names it
    agent-session [<pid>]                  this agent session: its agent process's PID and start
                                           time; with a PID, that process's, and whether it runs
    run <start|current|list|resume|finish|remove|prune> --skill <skill> …
                                           a skill's runs on this machine (reference/RUNS.md)
    goal-chooser <capture|page|response|graph> --skill <skill> --call-site <call site>
                                           the goal chooser's request, pages and response for one
                                           call site of a run, and the input set its read call
                                           sites give (reference/GOAL_CHOOSER.md)
    publishing <start|publish|status|finish> --skill <skill> …
                                           a skill run's publishing: its community, its goal,
                                           the gate, each submission (reference/PUBLISHING_RUNS.md)
    clone [--check-links|--plan] (--run <run folder> | --from <server>:<community>:<goal> --destination <server>:<community>)
                                           copy a goal, its graph and its files to another
                                           community, on this server or another; again, to
                                           bring the copy up to date (reference/CLONE.md)
    access                                 your access roles and grants, and the six roles
    publish [--role <role>] <artifact.json>
                                           community-member: submit an artifact to the gate
                                           (`--check`: validate only)
    validate <artifact.json>               community-member: validate only, `publish --check`
    sync [--watch [--take-over]|--messages|--replies]
                                           bring ./record, this session's copy of the record, up to
                                           date; list the gate's replies and the Messages addressed
                                           to you (`--messages`, `--replies`: all of them, newest
                                           first)
    gate [--dry-run|--verify|--rebuild|--watch [--take-over]]
                                           community-admin, gate-keeper: decide the submissions
                                           waiting in inbox
    serve [<record dir>] [--port N]        browse ./record (or a record dir), rebuilt as it changes
                                           `--watch` and `serve` run until stopped, with no time
                                           limit of their own: start them in the background, and
                                           again if the agent's limit stops them; a restart
                                           resumes. A `gate --watch` or `sync --watch` started
                                           beside one already watching stands by until it ends;
                                           `--take-over` stops it. SIGINT or SIGTERM stops one
                                           within a second.
    invite | assign | unassign | users | rebind-key | suspect-after
                                           community-admin (in its community), server admins: users
                                           and their access roles; anyone in the community lists its users, and
                                           an owner shares its collections with `assign`; from a
                                           server-wide session, name the community with --community
    purge | export | import | port <ndex_credentials_file> <url>
                                           community-admin (purge, export), server admins
    gen-api-key | list-api-keys | revoke-api-key
                                           API keys, as 0600 files in the session's api-keys/,
                                           each carrying access roles (`--access`)
    data <symposium-data command …>        direct data work: put, get, collection, find, …
    data status --data-server-url <url>    a server's status, in either mode: it takes no session
    data eligible --data-server-url <url> --server-id <id> --sessions <file> …
                                           the communities a server answers for the sessions
                                           a file names, in one call: it takes no session

`publish`, `validate`, `sync`, `gate` and `serve` print a free-text report, and their exit
code is the result (0 = done); every other command prints one JSON object. Any command that
works in a session this machine holds takes `--user-context <user_context>` and works in the
one it names (a `user_context` from `use`). Every command names
the session it worked in: a `session` key in its JSON object, or a first line
`session: <community>/<handle>` before its free text, which then streams through as it comes.

Every command runs in its session's directory, which the skill keeps under ~/.symposium/
(sessions.py): `setup`, `bootstrap`, `use-community`, `import` and `admin-config` name theirs,
and make theirs this agent session's current one; any other command works in the session its
`--user-context <user_context>` names, else the current session (`use` chooses it), else the
machine's only one. The first command of a session prepares
the CLI's Python runtime (runtime.py) before anything else; later commands in the session reuse
it. Every tool started here gets the CLI command in SYMPOSIUM_DATA_CLI.

Standard library only, Python 3.9+.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import goal_chooser
import goal_supersede
import publishing
import runs
from long_running import LongRunning
from runtime import Runtime, RuntimeUnavailable
from sessions import SessionError, Sessions

SKILL = Path(__file__).resolve().parents[1]
# Installed from the bundle, the toolchain sits inside the skill; in a checkout (the test
# suite) it is the repository itself.
TOOLCHAIN = SKILL / "toolchain" if (SKILL / "toolchain").is_dir() else SKILL.parents[1]
CLI = TOOLCHAIN / "tools" / "symposium-data" / "cli.py"
# the CLI's own commands, run as they are
CLI_COMMANDS = (
    "admin-config",
    "access",
    "invite",
    "assign",
    "unassign",
    "users",
    "rebind-key",
    "suspect-after",
    "purge",
    "export",
    "import",
    "gen-api-key",
    "list-api-keys",
    "revoke-api-key",
)
# the commands that print free text: their session goes on a first line of its own
FREE_TEXT = {"publish", "validate", "sync", "gate", "serve"}
# the workflow commands: each runs its tool from the toolchain
WORKFLOW = {
    "publish": "publish.py",
    "sync": "sync.py",
    "gate": "gate.py",
    "serve": "serve.py",
}
# the goal commands: one tool, the command its first argument (reference/GOAL_GRAPH.md)
GOAL_COMMANDS = ("goals", "graph", "provenance", "check-goal")
USAGE = (
    "/symposium <setup|admin-config|bootstrap|use-community|use|agent-session|run|goal-chooser|"
    "publishing|clone|access|publish|"
    "validate|sync|gate|serve|goals|graph|provenance|check-goal|goal-supersede|invite|assign|unassign|users|"
    "rebind-key|suspect-after|purge|"
    "export|import|port|gen-api-key|list-api-keys|revoke-api-key|data> [options] "
    "[--user-context <user_context>]    "
    "e.g. /symposium setup --invite-file <file>    "
    "--help [--check-min-version <version>]: with the flag, `version_check` says whether this "
    "skill meets a skill's minimum, and what to do"
)
#: a version that can be compared: plain MAJOR.MINOR.PATCH
PLAIN_VERSION = re.compile(r"^\d+\.\d+\.\d+$")
RELEASES = "https://github.com/ndexbio/symposium/releases"


def installed_version(skill_md: Path) -> str | None:
    """The Symposium skill's own version: `metadata.version` in its SKILL.md frontmatter, as the
    build stamps it; None where the file or the value is missing."""
    try:
        text = skill_md.read_text()
    except OSError:
        return None
    if not text.startswith("---\n"):
        return None
    front = text[4 : text.find("\n---", 4)]
    inside = False
    for line in front.splitlines():
        if re.match(r"^metadata:\s*$", line):
            inside = True
        elif line and not line[0].isspace():
            inside = False
        elif inside and (m := re.match(r'^\s+version:\s*"?([^"\s]+)"?\s*$', line)):
            return m.group(1)
    return None


def version_check(installed: str | None, required: str | None) -> dict:
    """The Symposium skill's version against a skill's minimum, as SKILL.md, "Get Help", sets
    out: compared only where both are plain MAJOR.MINOR.PATCH; a mismatch only where the
    installed one is lower; every other case a success."""
    compared = bool(
        installed
        and required
        and PLAIN_VERSION.match(installed)
        and PLAIN_VERSION.match(required)
    )
    if not compared:
        statement = (
            f"Version success: the installed Symposium skill reports version {installed} and "
            f"this skill asks for {required}; one of them is not a plain MAJOR.MINOR.PATCH "
            "version, so they are not compared. Go on."
        )
        result = "version success"
    elif tuple(map(int, installed.split("."))) < tuple(map(int, required.split("."))):
        statement = (
            f"Version mismatch: this skill requires the Symposium skill version {required} or "
            f"later, but the installed Symposium skill reports version {installed}. Tell the "
            f"user this as a warning, with where to update it: {RELEASES}. Then go on."
        )
        result = "version mismatch"
    else:
        statement = (
            f"Version success: the installed Symposium skill is version {installed}, which "
            f"meets the minimum version {required} this skill requires. Go on."
        )
        result = "version success"
    return {
        "result": result,
        "installed": installed,
        "required": required,
        "compared": compared,
        "statement": statement,
    }


def data_server_image() -> str:
    """The data-server image this skill was built for: the bundle's compat.json, or in a
    checkout the data server's own version."""
    compat = CLI.parent / "compat.json"
    if compat.is_file():
        version = json.loads(compat.read_text())["data_server_version"]
    else:
        pyproject = (
            TOOLCHAIN / "data-server" / "service" / "pyproject.toml"
        ).read_text()
        version = re.search(r'^version = "([^"]+)"', pyproject, re.MULTILINE).group(1)
    return f"ndexbio/symposium-data:{version}"


# The local data server: one Docker container of the image above, by this name, with its state
# in this directory of the skill's own, answering at this URL. SKILL.md, "Running a local data
# server", is the one place that says how it is started.
LOCAL_CONTAINER = "symposium-data-local"
LOCAL_DIRECTORY = "data-server-local"
LOCAL_URL = "http://127.0.0.1:8790"


def data_server_local() -> dict:
    """The local data server's container, the directory of this machine it keeps its state in,
    and its URL. Nothing is created."""
    return {
        "container": LOCAL_CONTAINER,
        "directory": str(Sessions().root / LOCAL_DIRECTORY),
        "url": LOCAL_URL,
    }


def server_status(rest: list) -> tuple | None:
    """`data status --data-server-url <url>`, which asks a server rather than a session: ->
    (exit code, the JSON object to print), from `/v1/status`, answered in either mode. None for
    any other command, which works in its session."""
    if rest[:1] != ["status"]:
        return None
    url = Sessions.option(rest[1:], "--data-server-url")
    if url is None:
        return None
    url = url.rstrip("/")
    try:
        with urllib.request.urlopen(url + "/v1/status", timeout=30) as response:
            return 0, json.loads(response.read())
    except urllib.error.HTTPError as e:
        if e.code == 503:  # a dependency is down: the body still says which
            return 0, json.loads(e.read())
        reason = f"HTTP {e.code}"
    except (urllib.error.URLError, ValueError) as e:
        reason = getattr(e, "reason", e)
    return 1, {"error": f"the data server at {url} does not answer: {reason}"}


def server_eligible(rest: list) -> int | None:
    """`data eligible …`, which reads a data server for the sessions a file names rather than as
    one session: runs the CLI with no session and returns its exit code, its output printed as
    it is. None for any other command."""
    if rest[:1] != ["eligible"]:
        return None
    with tempfile.TemporaryDirectory() as folder:
        try:
            cli = Runtime(SKILL, CLI, session=Path(folder)).command()
        except RuntimeUnavailable as e:
            print(json.dumps(e.report))
            return 1
        return subprocess.run([*cli, *rest], cwd=folder).returncode


def command_line(command: str, rest: list, cli: list) -> list | None:
    """The process a /symposium command runs, or None for an unknown command."""
    if command == "setup":
        return [sys.executable, str(TOOLCHAIN / "tools" / "setup.py"), *rest]
    if command == "bootstrap":
        return [sys.executable, str(TOOLCHAIN / "server" / "bootstrap.py"), *rest]
    if command in WORKFLOW:
        return [sys.executable, str(TOOLCHAIN / "tools" / WORKFLOW[command]), *rest]
    if command in GOAL_COMMANDS:
        return [sys.executable, str(TOOLCHAIN / "tools" / "goals.py"), command, *rest]
    if command == "validate":
        return [
            sys.executable,
            str(TOOLCHAIN / "tools" / "publish.py"),
            "--check",
            *rest,
        ]
    if command == "port":  # port-ndex
        return [sys.executable, str(SKILL / "scripts" / "port_ndex.py"), *rest]
    if command == "use-community":
        return [*cli, "context", "set", "--community", *rest[:1], *rest[1:]]
    if command in CLI_COMMANDS:
        return [*cli, command, *rest]
    if command == "data":
        return [*cli, *rest]
    return None


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        answer = {
            "usage": USAGE,
            "instructions": str(SKILL / "README.md"),
            "data_server_image": data_server_image(),
            "data_server_local": data_server_local(),
        }
        flag = "--check-min-version"
        given = [
            i
            for i, a in enumerate(argv[1:], 1)
            if a == flag or a.startswith(flag + "=")
        ]
        if given:
            # `--check-min-version <v>` or `--check-min-version=<v>`, read alike; first in the
            # output, so a reader that keeps only its start still has it
            at = given[0]
            if argv[at] == flag:
                required = argv[at + 1] if at + 1 < len(argv) else None
            else:
                required = argv[at].split("=", 1)[1]
            check = version_check(installed_version(SKILL / "SKILL.md"), required)
            answer = {"version_check": check, **answer}
        print(json.dumps(answer))
        return 0
    if argv[0] == "data" and (answer := server_status(argv[1:])) is not None:
        print(json.dumps(answer[1]))
        return answer[0]
    if argv[0] == "data" and (code := server_eligible(argv[1:])) is not None:
        return code
    if argv[0] == "clone":
        # machine-local: it works as several sessions at once, each named in every command it
        # runs, and prints its own report (reference/CLONE.md)
        return subprocess.run(
            [sys.executable, str(SKILL / "scripts" / "clone_goal.py"), *argv[1:]]
        ).returncode
    command, sessions = argv[0], Sessions()
    sessions.settle()
    if command in ("run", "goal-chooser", "goal-supersede", "publishing"):
        # machine-local: a skill's runs, its goal chooser, goal supersession and its publishing
        # need no current community session; each names the session of every command it runs
        if command == "run":
            code, answer = runs.command(argv[1:])
        elif command == "goal-chooser":
            code, answer = goal_chooser.command(argv[1:], sessions=sessions)
        elif command == "goal-supersede":
            code, answer = goal_supersede.command(argv[1:], sessions=sessions)
        else:
            code, answer = publishing.command(argv[1:], sessions=sessions)
        print(json.dumps(answer))
        return code
    if command in ("use", "agent-session"):
        answer = sessions.use if command == "use" else sessions.agent_session
        try:
            print(json.dumps(answer(argv[1:])))
        except SessionError as e:
            print(json.dumps(e.report))
            return 1
        return 0
    if command_line(command, argv[1:], []) is None:
        print(json.dumps({"error": f"unknown command '{command}'", "usage": USAGE}))
        return 1
    try:
        directory, session, rest = sessions.place(command, argv[1:])
        # the session's runtime, before anything else
        cli = Runtime(SKILL, CLI, session=directory).command()
    except (SessionError, RuntimeUnavailable) as e:
        print(json.dumps(e.report))
        return 1
    environment = {**os.environ, "SYMPOSIUM_DATA_CLI": json.dumps(cli)}
    if session is not None and sessions.refusal(command, session) is not None:
        # the cached access may predate a change: read it afresh before refusing
        read = subprocess.run(
            [*cli, "access"],
            env=environment,
            cwd=directory,
            capture_output=True,
            text=True,
        )
        if read.returncode == runs.KEY_UNUSABLE:
            # the key is what failed, not the grant
            print(named(read.stdout, session), end="")
            return read.returncode
        session = sessions.at(directory)
        refused = sessions.refusal(command, session)
        if refused is not None:
            print(json.dumps(refused))
            return 1
    if command == "use-community":
        url = server_url(sessions, Sessions.option(rest, "--handle"))
        if url is None:
            print(
                json.dumps(
                    {
                        "error": "no server-wide session for "
                        f"{Sessions.option(rest, '--handle')} on this machine: "
                        "`/symposium use` lists the sessions"
                    }
                )
            )
            return 1
        rest = [*rest, "--data-server-url", url]
    process = command_line(command, rest, cli)
    if command in FREE_TEXT:
        # the session first; the report then streams through, each line as it is printed
        print(f"session: {session.label()}", flush=True)
        environment["PYTHONUNBUFFERED"] = "1"
        if keeps_running(command, rest):
            return LongRunning().run(process, environment, directory)
        return subprocess.run(process, env=environment, cwd=directory).returncode
    result = subprocess.run(
        process, env=environment, cwd=directory, stdout=subprocess.PIPE, text=True
    )
    if command == "use-community" and result.returncode == 0:
        # the session knows what it may do
        subprocess.run(
            [*cli, "access"], env=environment, cwd=directory, capture_output=True
        )
    if command in ("setup", "bootstrap", "use-community") and result.returncode == 0:
        made = sessions.at(directory)
        if made is not None:
            sessions.make_current(
                made
            )  # the session it made is this agent session's now
            session = made
    print(named(result.stdout, session), end="")
    return result.returncode


def server_url(sessions: Sessions, handle: str | None) -> str | None:
    """The data server of the server-level user's server-wide session, for `use-community`;
    None when this machine holds no such session."""
    if not handle:
        return None
    context = sessions.server_session(handle) / ".symposium" / "context.json"
    try:
        return json.loads(context.read_text())["data-server-url"]
    except (OSError, ValueError, KeyError):
        return None


def keeps_running(command: str, rest: list) -> bool:
    """`serve`, `gate --watch` and `sync --watch` run until stopped."""
    return command == "serve" or (command in ("gate", "sync") and "--watch" in rest)


def named(output: str, session) -> str:
    """A command's one JSON object with the session it worked in added; anything else (a
    command's --help, or no session yet) as it was."""
    if session is None:
        return output
    try:
        report = json.loads(output)
    except ValueError:
        return output
    if not isinstance(report, dict):
        return output
    return json.dumps({**report, "session": session.label()}) + "\n"


if __name__ == "__main__":
    sys.exit(main())
