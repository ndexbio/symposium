"""`/symposium goal-supersede`: revise or withdraw a research goal by publishing its next version.

    goal-supersede --goal <g> --reason <text> --publisher-handle <h> [--community <c>]
                   (--goal-file <new.json> | --withdraw)

reference/GOAL_GRAPH.md, "Superseding a goal", sets it out. The goal's latest version is found in
the record copy of the publisher's session that holds the goal; where several of the publisher's
communities hold it, `--community` names one, `<community>` or `<host>/<community>`. The next
version carries every property of it unchanged but `text`, `title` and `description` (from
`--goal-file`, revising), `authors` (the publisher), `supersedes` (the latest version) and
`supersedes_rationale` (the reason, or for a withdrawal `Withdrawn by @<h>: <reason>`), named
`<h>_principal_<short name>_goal_v<N+1>`. It is submitted with Symposium's `publish` in that
session, publishing role `principal`, and the gate decides it as any submission. Nothing
is removed from the record. Prints one JSON object; exit 0 when submitted, 1 on a refusal.

Standard library only, Python 3.9+.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

from goal_chooser import run_symposium
from runs import RunError, option

SKILL = Path(__file__).resolve().parents[1]
TOOLCHAIN = SKILL / "toolchain" if (SKILL / "toolchain").is_dir() else SKILL.parents[1]
USAGE = (
    "/symposium goal-supersede --goal <g> --reason <text> --publisher-handle <h> "
    "[--community <c>] (--goal-file <new.json> | --withdraw)"
)
FLAGS = (
    "--goal",
    "--reason",
    "--publisher-handle",
    "--community",
    "--goal-file",
    "--withdraw",
)
#: what a revision may change; every other property is carried from the latest version
REVISABLE = ("text", "title", "description")
#: what the next version sets itself, never carried
OWN = (
    "name",
    "created",
    "published_by",
    "authors",
    "supersedes",
    "supersedes_rationale",
)
VERSION = re.compile(r"_v(\d+)$")


def goals_module():
    sys.path.insert(0, str(TOOLCHAIN / "tools"))
    import goals

    return goals


def refuse(error: str, **more):
    raise RunError({"error": error, **more})


class GoalSupersede:
    def __init__(self, sessions, symposium=run_symposium):
        self.sessions = sessions
        self.symposium = symposium

    def session_holding(self, handle: str, goal: str, community: str | None):
        """The publisher's session, in `community` where one is named, whose record copy,
        synced, holds the goal."""
        held = (
            self.sessions.in_community(community) if community else self.sessions.all()
        )
        mine = [s for s in held if s.handle == handle and s.community]
        if not mine:
            refuse(
                f"this machine holds no session of {handle}"
                + (f" in {community}" if community else "")
                + "; `/symposium use` lists the sessions"
            )
        found = []
        for s in mine:
            self.symposium(["sync", "--user-context", s.user_context()])
            if (Path(s.directory) / "record" / f"{goal}.json").is_file():
                found.append(s)
        if not found:
            refuse(
                f"no goal named {goal} in the record of any community {handle} belongs to "
                "on this machine: check the name with `goals`"
            )
        if len(found) > 1:
            refuse(
                f"{goal} is in the record of several communities {handle} belongs to: ask "
                "the user which, and pass it as --community",
                communities=sorted(
                    f"{s.host}/{s.community}" if s.shared else s.community
                    for s in found
                ),
                user_contexts=sorted(s.user_context() for s in found),
            )
        session = found[0]
        self.symposium(["access", "--user-context", session.user_context()])
        session = self.sessions.at(session.directory) or session
        if session.holds(("publish",)) is not True:
            refuse(f"{session.user_context()} does not hold the `publish` grant")
        return session

    def revision(self, path: str) -> dict:
        try:
            given = json.loads(Path(path).expanduser().read_text())
        except (OSError, ValueError) as e:
            refuse(f"--goal-file {path} is not readable as JSON ({e})")
        if not isinstance(given, dict) or not given:
            refuse(
                "--goal-file holds a JSON object with at least one of `text`, `title`, `description`"
            )
        other = sorted(set(given) - set(REVISABLE))
        if other:
            refuse(
                f"--goal-file holds only `text`, `title` and `description`, not {other}"
            )
        return given

    def run(self, args: list) -> dict:
        goal = option(args, "--goal")
        reason = option(args, "--reason")
        handle = option(args, "--publisher-handle")
        goal_file = option(args, "--goal-file")
        withdraw = "--withdraw" in args
        if not goal or not reason or not handle:
            refuse(
                "goal-supersede takes --goal, --reason and --publisher-handle",
                usage=USAGE,
            )
        if withdraw == bool(goal_file):
            refuse(
                "goal-supersede takes exactly one of --goal-file and --withdraw",
                usage=USAGE,
            )
        changes = self.revision(goal_file) if goal_file else {}
        session = self.session_holding(handle, goal, option(args, "--community"))
        goals = goals_module()
        record = goals.Record(Path(session.directory) / "record")
        if (problem := goals.require_goal(record, goal)) is not None:
            refuse(problem)
        versions = record.versions(goal)
        tips = [
            v
            for v in versions
            if not any(s in versions for s in record.superseded_by.get(v, []))
        ]
        if len(tips) > 1:
            refuse(
                f"{goal} has several latest versions: supersede one by name",
                latest=tips,
            )
        if (w := record.withdrawal(goal)) is not None:
            refuse(
                f"{goal} is withdrawn ({w['version']}, by @{w['by']}): a withdrawal is final"
            )
        head = tips[0]
        doc = record.index[head]["art"]
        h = doc["artifact"]
        prior = str(h.get("published_by", "")).lstrip("@")
        m = re.fullmatch(rf"{re.escape(prior)}_principal_(.+)_goal_v\d+", head)
        if not m:
            refuse(f"{head} is not named <handle>_principal_<short name>_goal_v<N>")
        number = max(
            int(VERSION.search(v).group(1)) for v in versions if VERSION.search(v)
        )
        name = f"{handle}_principal_{m.group(1)}_goal_v{number + 1}"
        header = {k: v for k, v in h.items() if k not in OWN}
        header.update(changes)
        header.update(
            name=name,
            created=None,
            published_by=f"@{handle}",
            authors=[handle],
            supersedes=[f"@{head}"],
            supersedes_rationale=f"Withdrawn by @{handle}: {reason}"
            if withdraw
            else reason,
        )
        new = {**doc, "artifact": header}
        folder = Path(tempfile.mkdtemp(prefix="goal-supersede-"))
        file = folder / f"{name}.json"
        file.write_text(json.dumps(new, indent=2))
        code, output = self.symposium(
            [
                "publish",
                "--user-context",
                session.user_context(),
                "--role",
                "principal",
                str(file),
            ]
        )
        if code != 0:
            refuse("Symposium's publish refused it", publish_output=output)
        return {
            "goal": head,
            "superseding": name,
            "withdrawn": withdraw,
            "decision": "submitted",
            "publish_output": output if isinstance(output, str) else json.dumps(output),
        }


def command(rest: list, sessions=None, symposium=None):
    """`/symposium goal-supersede …` -> (exit code, the JSON object to print)."""
    if not rest or rest[0] in ("-h", "--help"):
        return 0, {"usage": USAGE}
    unknown = [
        a.split("=", 1)[0]
        for a in rest
        if a.startswith("--") and a.split("=", 1)[0] not in FLAGS
    ]
    if unknown:
        return 1, {
            "error": f"goal-supersede takes no {', '.join(unknown)}",
            "usage": USAGE,
        }
    if sessions is None:
        from sessions import Sessions

        sessions = Sessions()
    try:
        return 0, GoalSupersede(sessions, symposium or run_symposium).run(rest)
    except RunError as e:
        return e.exit_code, e.report
