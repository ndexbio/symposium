"""`/symposium publishing …`: a run that publishes, as reference/PUBLISHING_RUNS.md sets out.

    publishing start   --skill <s> --community <c> --goal-name-property <p>
                       (--gate-handle <h> | --no-gate) [--goal-short-name <n>]
                       [--role-types <file>] [--size-classes <file>]
    publishing publish --skill <s> --publisher-handle <h> [--role <role>] <artifact.json>
    publishing size    --skill <s> --publisher-handle <h> <artifact.json>
    publishing status  --skill <s>
    publishing finish  --skill <s> --publisher-handle <h>

The run is the one this agent process holds (runs.py); its publishing state is
`<run>/publishing.json`, written only here and checked against reference/publishing_schema.json.
`<c>` is a community, or `<host>/<community>` where this machine holds sessions for a community of
that name on two data servers. Every Symposium command run here names its session's
`user_context`. Each command prints one JSON object; the exit code is 0 when it did what it says, 1 on a refusal, 4 when
the session's key cannot be opened.

Standard library only, Python 3.9+.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import time
from pathlib import Path

import sizing
from goal_chooser import faults, load_schema, run_symposium
from runs import SHORT_NAME, RunError, Runs, option, write_json

SKILL = Path(__file__).resolve().parents[1]
REFERENCE = SKILL / "reference"
DOCUMENT = REFERENCE / "PUBLISHING_RUNS.md"
SCHEMA = "publishing_schema.json"
TOOLCHAIN = SKILL / "toolchain" if (SKILL / "toolchain").is_dir() else SKILL.parents[1]
USAGE = "/symposium publishing <start|publish|size|status|finish> --skill <skill> …"
#: the flags each command takes beside `--skill`, as PUBLISHING_RUNS.md's Flags table lists them
FLAGS = {
    "start": (
        "--community",
        "--goal-name-property",
        "--gate-handle",
        "--no-gate",
        "--goal-short-name",
        "--role-types",
        "--size-classes",
    ),
    "publish": ("--publisher-handle", "--role"),
    "size": ("--publisher-handle",),
    "status": (),
    "finish": ("--publisher-handle",),
}
#: how long `publish` waits on the gate's decision on the goal, and how often it looks
WAIT_SECONDS = 90
POLL_SECONDS = 5
#: the marks the gate and `publish` leave in `inbox` (tools/data_io.py)
SUBMISSION_MARK = "symposium_submission"
REPLY_MARK = "symposium_reply"
SUBMISSION_CITATION = "symposium_submission_citation"
GOAL_TYPE = "ResearchGoal"
STEP_ROW = re.compile(r"^\| `(open_goal|ready|finished)` \| \d \| (.*) \|$")


def step_descriptions(document: Path = DOCUMENT) -> dict:
    """Each step's description, from the Publishing Step Definitions in PUBLISHING_RUNS.md."""
    rows = (STEP_ROW.match(line) for line in document.read_text().splitlines())
    return {m.group(1): m.group(2) for m in rows if m}


def defined_types() -> set:
    """The types the specification and this profile define (tools/symposium_rules/validate.py);
    a skill registers only types of its own."""
    sys.path.insert(0, str(TOOLCHAIN / "tools"))
    from symposium_rules import validate

    return set(validate.ARTIFACT_TYPES) | set(validate.PROFILE_TYPES)


def chartered_roles() -> set:
    """The publishing roles with a charter in tools/roles/."""
    return {
        p.stem
        for p in (TOOLCHAIN / "tools" / "roles").glob("*.md")
        if p.stem != "README"
    }


def validator():
    """tools/symposium_rules/validate.py: the validator the gate runs, and EMBED_REVIEW."""
    sys.path.insert(0, str(TOOLCHAIN / "tools"))
    from symposium_rules import validate

    return validate


def one_goal_checker():
    """tools/goals.py, for the one-goal rule on one artifact against a record copy."""
    sys.path.insert(0, str(TOOLCHAIN / "tools"))
    import goals

    return goals


class Publishing:
    def __init__(
        self,
        skill: str,
        home: Path | None = None,
        agent=None,
        sessions=None,
        symposium=run_symposium,
        clock=time.monotonic,
        sleep=time.sleep,
    ):
        if not skill:
            raise RunError({"error": "--skill names the skill whose run this is"})
        self.skill = skill
        self.runs = Runs(skill, home, agent)
        self.sessions = sessions
        self.symposium = symposium
        self.clock = clock
        self.sleep = sleep
        self.schema = load_schema(REFERENCE, SCHEMA)
        self.steps = step_descriptions()
        self.folder = self.runs.held()
        if self.folder is None:
            raise RunError(
                {
                    "error": f"this agent process holds no run of {skill}: "
                    "`/symposium run start` first"
                }
            )
        self.path = self.folder / "publishing.json"

    # ── the state ───────────────────────────────────────────────────────────────────────
    def state(self) -> dict | None:
        return json.loads(self.path.read_text()) if self.path.is_file() else None

    def save(self, state: dict):
        found = faults(state, self.schema)
        if found:  # a fault here is this module's, never the caller's
            raise AssertionError(f"publishing.json would break its schema: {found}")
        write_json(self.path, state)

    def view(self, state: dict) -> dict:
        return {
            "publishing": state,
            "active_step_description": self.steps[state["active_step"]],
        }

    def refuse(self, error: str, **more):
        state = self.state()
        report = {"error": error}
        if state is not None:
            report["active_step"] = state["active_step"]
            report["active_step_description"] = self.steps[state["active_step"]]
        raise RunError({**report, **more})

    def require_state(self) -> dict:
        state = self.state()
        if state is None:
            self.refuse(
                f"no publishing.json in {self.folder}: `/symposium publishing start` first"
            )
        return state

    # ── sessions ────────────────────────────────────────────────────────────────────────
    def sessions_in(self, state: dict) -> list:
        """This machine's sessions in the run's community, on the run's data server."""
        held = self.sessions.in_community(state["community"])
        if self.sessions.servers_of(held):
            held = [s for s in held if s.host == state.get("host")]
        return held

    def session_of(self, state: dict, handle: str):
        return next((s for s in self.sessions_in(state) if s.handle == handle), None)

    def holding(self, state: dict, handle: str, grant: str, purpose: str):
        """This machine's session of `handle` in the run's community, its access read afresh,
        holding `grant`; refused otherwise."""
        session = self.session_of(state, handle)
        if session is None:
            self.refuse(
                f"{purpose}: this machine holds no session of {handle} in "
                f"{state['community']}; `/symposium use` lists the sessions"
            )
        self.symposium(["access", "--user-context", session.user_context()])
        session = self.sessions.at(session.directory) or session
        if session.holds((grant,)) is not True:
            self.refuse(
                f"{purpose}: {session.user_context()} does not hold the `{grant}` grant"
            )
        return session

    # ── start ───────────────────────────────────────────────────────────────────────────
    def role_types(self, file) -> dict | None:
        """The map `--role-types <file>` names, checked: each role chartered, each type the
        skill's own. None where the flag is not given."""
        if file is None:
            return None
        try:
            given = json.loads(Path(file).expanduser().read_text())
        except (OSError, ValueError) as e:
            self.refuse(f"--role-types {file} is not readable as JSON ({e})")
        if not (
            isinstance(given, dict)
            and given
            and all(
                isinstance(types, list)
                and types
                and all(isinstance(t, str) and t for t in types)
                for types in given.values()
            )
        ):
            self.refuse(
                "--role-types names a JSON object mapping a publishing role to the types a "
                'skill adds to it, e.g. {"hypothesize": ["SurveyPlan"]}'
            )
        unknown = sorted(set(given) - chartered_roles())
        if unknown:
            self.refuse(
                f"--role-types names roles with no charter in tools/roles/: {unknown}"
            )
        taken = sorted({t for types in given.values() for t in types} & defined_types())
        if taken:
            self.refuse(
                f"--role-types registers only a skill's own types; the specification or "
                f"this profile defines {taken}"
            )
        return {role: sorted(set(types)) for role, types in sorted(given.items())}

    def size_classes(self, file) -> str | None:
        """The size-classes file `--size-classes <file>` names, checked against its schema, as
        a full path. None where the flag is not given."""
        if file is None:
            return None
        path = str(Path(file).expanduser().resolve())
        try:
            sizing.load(path, validator().EMBED_REVIEW, REFERENCE)
        except sizing.Refused as e:
            self.refuse(**{"error": e.report["error"], **e.report})
        return path

    def start(
        self,
        community,
        prop,
        gate_handle,
        no_gate,
        short,
        types_file=None,
        classes_file=None,
    ) -> dict:
        if not community or not prop:
            self.refuse("start takes --community <c> and --goal-name-property <p>")
        if bool(gate_handle) == bool(no_gate):
            self.refuse(
                "start takes exactly one of --gate-handle <h> (the gate runs on this host) "
                "and --no-gate (it runs on another): settle which with the user"
            )
        role_types = self.role_types(types_file)
        size_classes = self.size_classes(classes_file)
        existing = self.state()
        host, _, name_given = community.rpartition("/")
        if existing is not None:
            same = (
                existing["community"] == name_given
                and host in ("", existing.get("host"))
                and existing["gate_elsewhere"] == bool(no_gate)
                and existing["gate_handle"] == (gate_handle or None)
                and short in (None, existing["goal_short_name_default"])
                and existing.get("role_types") == role_types
                and existing.get("size_classes") == size_classes
            )
            if not same:
                self.refuse(
                    "this run publishes as its publishing.json records: a different "
                    "community, gate setting, short name, size classes or role types is a "
                    "new run"
                )
            return self.view(existing)
        readers = self.sessions.in_community(community)
        if not readers:
            self.refuse(f"no session is established for {community} on this machine")
        if servers := self.sessions.servers_of(readers):
            self.refuse(
                f"{community} is on more than one data server: ask the user which, and pass "
                "it as --community <host>/<community>",
                communities=servers,
            )
        place = {"community": name_given}
        if readers[0].host:
            place["host"] = readers[0].host
        if gate_handle:
            self.holding(place, gate_handle, "gate", "--gate-handle")
        name = short or self.runs.read(self.folder)["short_name"]
        if not SHORT_NAME.fullmatch(name):
            self.refuse(
                f"the goal short name {name!r} should be lowercase words joined by "
                "underscores"
            )
        reader = readers[0].user_context()
        self.symposium(["sync", "--user-context", reader])
        # every version: a short name stays taken by a goal revised or withdrawn
        code, answer = self.symposium(
            [
                "goals",
                "--versions",
                "--where",
                f"{prop}={name}",
                "--user-context",
                reader,
            ]
        )
        if code != 0 or not isinstance(answer, dict):
            self.refuse(f"the goals of {community} could not be read", goals=answer)
        if answer.get("goals"):
            self.refuse(
                f"the short name {name} is taken: a goal in {community} already carries it "
                f"in {prop}; ask the user for another and pass it as --goal-short-name",
                goals=sorted({g.get("goal") or g["name"] for g in answer["goals"]}),
            )
        state = {
            "skill": self.skill,
            **place,
            "goal_name_property": prop,
            "goal_short_name_default": name,
            "gate_handle": gate_handle or None,
            "gate_elsewhere": bool(no_gate),
            "finished": False,
            "active_step": "open_goal",
        }
        if role_types is not None:
            state["role_types"] = role_types
        if size_classes is not None:
            state["size_classes"] = size_classes
        self.save(state)
        return self.view(state)

    # ── publish ─────────────────────────────────────────────────────────────────────────
    def publish(self, handle, role, file) -> dict:
        state = self.require_state()
        if not handle or not file:
            self.refuse("publish takes --publisher-handle <h> and an artifact file")
        try:
            doc = json.loads(Path(file).expanduser().read_text())
            header = doc["artifact"]
            name, kind = header["name"], header.get("type")
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.refuse(f"{file} is not an artifact file ({e})")
        step = state["active_step"]
        is_goal = kind == GOAL_TYPE
        if step == "open_goal" and not is_goal:
            self.refuse(
                "out of step: at open_goal the run's ResearchGoal is published first"
            )
        if step != "open_goal" and is_goal:
            self.refuse("the run has its goal: a second ResearchGoal is refused")
        publisher = self.holding(state, handle, "publish", "--publisher-handle")
        short = state["goal_short_name_default"]
        if f"_{short}_" not in f"_{name}_":
            self.refuse(
                f"the artifact name {name} does not carry the short name {short}"
            )
        context = publisher.user_context()
        sized = {}
        if state.get("size_classes"):
            self.symposium(["sync", "--user-context", context])
            doc, moved = self.sized(state, doc, publisher, context, True, file)
            Path(file).expanduser().write_text(json.dumps(doc, indent=2) + "\n")
            sized = {"moved": moved}
        self.check_file_names(doc, state["community"], context)
        if is_goal:
            prop = state["goal_name_property"]
            if header.get("skill") != state["skill"] or header.get(prop) != short:
                self.refuse(
                    f"the goal carries `skill` {state['skill']} and `{prop}` {short}"
                )
            return {**self.open_goal(state, doc, file, context, role), **sized}
        self.symposium(["sync", "--user-context", context])
        goals = one_goal_checker()
        record = goals.Record(publisher.directory / "record")
        goal = state["published_goal_name"]
        shared, foreign = goals.one_goal_faults(record, doc, goal, record.owned(goal))
        if shared or foreign:
            self.refuse(
                f"{name} breaks the one-goal rule: it serves {goal} alone and supersedes "
                "only an artifact that goal owns",
                serves_other_goals_too=[shared] if shared else [],
                supersedes_another_goals_artifact=foreign,
            )
        output = self.submit(context, role, file, state)
        if step == "finished":
            self.save({**state, "finished": False, "active_step": "ready"})
        return {
            "artifact": name,
            "decision": "submitted",
            "publish_output": output,
            **sized,
        }

    # ── the files an artifact cites ─────────────────────────────────────────────────────
    def check_file_names(self, doc, community, context) -> None:
        """Refuses `doc` where a Content cites a file in this community's `files` collection
        stored under another name than `<artifact name>.<content name>` (SIZING.md, "Files").
        A citation the data server gives no file for is left to the gate."""
        artifact = doc["artifact"]["name"]
        for o in doc.get("objects", []):
            location = str(o.get("location") or "")
            if not location.startswith(sizing.CITATION):
                continue
            code, stat = self.symposium(
                ["data", "stat", location, "--user-context", context]
            )
            if code != 0 or not isinstance(stat, dict):
                continue
            fault = sizing.name_fault(artifact, o.get("name"), stat, community)
            if fault:
                self.refuse(
                    fault,
                    content=o.get("name"),
                    location=location,
                    stored_name=stat.get("name"),
                    required_name=sizing.stored_name(artifact, o.get("name")),
                )

    # ── sizing ──────────────────────────────────────────────────────────────────────────
    def sized(self, state, doc, publisher, context, store, file) -> tuple:
        """`doc`, read from `file`, sized as SIZING.md sets out -> (the thin artifact, the
        `moved` list); its summary file is read beside `file`. With `store` false nothing is
        stored or rewritten: the plan is returned as `moved`, each entry without a citation."""
        validate = validator()
        try:
            classes = sizing.load(
                state["size_classes"], validate.EMBED_REVIEW, REFERENCE
            )
            record = one_goal_checker().load_record(
                Path(publisher.directory) / "record"
            )
            members = {
                r["artifact"]["published_by"].lstrip("@")
                for r in record
                if r.get("artifact", {}).get("published_by")
            } | {publisher.handle}
            found = sizing.link_faults(doc, record, members, validate.validate)
            if found:
                raise sizing.Refused(
                    f"{doc['artifact'].get('name')} fails Symposium's validator as built, "
                    "before anything moves to a file: correct what it names",
                    findings=found,
                )
            short = state["goal_short_name_default"]
            if not store:
                decided = sizing.plan(doc, classes, short, validate.EMBED_REVIEW, file)
                return doc, [
                    {**m, "file": sizing.file_name(doc["artifact"]["name"], m)}
                    for m in decided["moves"]
                ]

            def lookup(name):
                code, answer = self.symposium(
                    [
                        "data",
                        "find",
                        "name",
                        "--collection",
                        sizing.COLLECTION,
                        "--name",
                        name,
                        "--user-context",
                        context,
                    ]
                )
                return answer if code == 0 and isinstance(answer, dict) else None

            def put(path, name, metadata):
                code, answer = self.symposium(
                    [
                        "data",
                        "put",
                        str(path),
                        "--collection",
                        sizing.COLLECTION,
                        "--name",
                        name,
                        "--metadata",
                        json.dumps(metadata),
                        "--user-context",
                        context,
                    ]
                )
                if (
                    code != 0
                    or not isinstance(answer, dict)
                    or "citation" not in answer
                ):
                    raise sizing.Refused(
                        f"the data server did not store {name}", data_output=answer
                    )
                return answer

            return sizing.size(
                doc,
                classes,
                short,
                validate.EMBED_REVIEW,
                self.folder,
                lookup,
                put,
                {"skill": state["skill"], "goal": state.get("published_goal_name")},
                file,
            )
        except sizing.Refused as e:
            self.refuse(**e.report)

    def size(self, handle, file) -> dict:
        """`publishing size`: what `publish` would move or refuse for this artifact, storing
        and rewriting nothing."""
        state = self.require_state()
        if not handle or not file:
            self.refuse("size takes --publisher-handle <h> and an artifact file")
        if not state.get("size_classes"):
            self.refuse("this run was started without --size-classes: nothing is sized")
        try:
            doc = json.loads(Path(file).expanduser().read_text())
            doc["artifact"]["name"]
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.refuse(f"{file} is not an artifact file ({e})")
        publisher = self.holding(state, handle, "read", "--publisher-handle")
        context = publisher.user_context()
        self.symposium(["sync", "--user-context", context])
        _, moves = self.sized(state, doc, publisher, context, False, file)
        return {"artifact": doc["artifact"]["name"], "would_move": moves}

    def submit(self, context, role, file, state=None) -> str:
        """Symposium's `publish`, as `context`; for a role the run registered types for, with
        `--allow-types` naming them (`role_types`)."""
        argv = ["publish", "--user-context", context]
        if role:
            argv += ["--role", role]
            types = ((state or {}).get("role_types") or {}).get(role)
            if types:
                argv += ["--allow-types", ",".join(types)]
        code, output = self.symposium([*argv, str(file)])
        if code != 0:
            self.refuse("Symposium's publish refused it", publish_output=output)
        return output if isinstance(output, str) else json.dumps(output)

    def open_goal(self, state, doc, file, context, role) -> dict:
        """Submit the goal, unless it is accepted or still waiting, then wait for the gate."""
        name = doc["artifact"]["name"]
        waiting = False
        if not self.accepted(name, context):
            latest = self.latest_submission(name, context)
            waiting = latest is not None and self.reply(latest, context) is None
            if not waiting:
                self.submit(context, role, file, state)
        deadline = self.clock() + WAIT_SECONDS
        while True:
            if self.accepted(name, context):
                state = {**state, "published_goal_name": name, "active_step": "ready"}
                self.save(state)
                return {"artifact": name, "decision": "accepted", **self.view(state)}
            latest = self.latest_submission(name, context)
            text = self.reply(latest, context) if latest else None
            if text is not None:
                return {
                    "artifact": name,
                    "decision": "rejected",
                    "reply": text,
                    **self.view(state),
                }
            if self.clock() >= deadline:
                keeper = self.session_of(state, state["gate_handle"])
                gate = (
                    "the gate runs on another host"
                    if state["gate_elsewhere"]
                    else "`/symposium gate --watch --user-context "
                    f"{keeper.user_context() if keeper else state['gate_handle']}` "
                    "must be running"
                )
                self.refuse(
                    f"no decision on {name} within {WAIT_SECONDS} seconds: {gate}; run the "
                    "same publish again to resume waiting"
                )
            self.sleep(POLL_SECONDS)

    def accepted(self, name, context) -> bool:
        self.symposium(["sync", "--user-context", context])
        code, answer = self.symposium(
            ["goals", "--versions", "--user-context", context]
        )
        return (
            code == 0
            and isinstance(answer, dict)
            and any(g.get("name") == name for g in answer.get("goals", []))
        )

    def inbox(self, contains: dict, context) -> list:
        """Every inbox item this publisher may read whose metadata contains `contains`."""
        items, since = [], 0
        while True:
            code, page = self.symposium(
                [
                    "data",
                    "find",
                    "meta",
                    "--collection",
                    "inbox",
                    "--contains",
                    json.dumps(contains),
                    "--since",
                    str(since),
                    "--limit",
                    "1000",
                    "--user-context",
                    context,
                ]
            )
            if code != 0 or not isinstance(page, dict):
                self.refuse("the inbox could not be read", data=page)
            items.extend(page.get("items", []))
            if not page.get("more"):
                return items
            since = page["next_since"]

    def latest_submission(self, name, context) -> str | None:
        """The citation of this publisher's latest submission of `name`, or None. A
        submission is named `<name>@<UTC time>`, so the latest sorts last."""
        mine = [
            item
            for item in self.inbox({SUBMISSION_MARK: True}, context)
            if item.get("name", "").startswith(f"{name}@")
        ]
        return max(mine, key=lambda i: i["name"])["citation"] if mine else None

    def reply(self, submission, context) -> str | None:
        """The text of the gate's reply to that one submission, or None while it has none."""
        found = self.inbox({REPLY_MARK: True, SUBMISSION_CITATION: submission}, context)
        if not found:
            return None
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "reply.json"
            self.symposium(
                [
                    "data",
                    "get",
                    found[-1]["citation"],
                    "--out",
                    str(out),
                    "--user-context",
                    context,
                ]
            )
            try:
                return json.loads(out.read_text())["artifact"]["text"]
            except (OSError, ValueError, KeyError):
                return "REJECTED (the reply's text could not be read)"

    # ── status, finish ──────────────────────────────────────────────────────────────────
    def status(self) -> dict:
        return self.view(self.require_state())

    def finish(self, handle) -> dict:
        state = self.require_state()
        if state["active_step"] != "ready":
            self.refuse("finish follows ready: activate the active step first")
        if not handle:
            self.refuse("finish takes --publisher-handle <h>")
        session = self.session_of(state, handle)
        if session is None:
            self.refuse(
                f"this machine holds no session of {handle} in {state['community']}"
            )
        context = session.user_context()
        self.symposium(["sync", "--user-context", context])
        code, report = self.symposium(
            [
                "check-goal",
                "--goal",
                state["published_goal_name"],
                "--user-context",
                context,
            ]
        )
        if code != 0 or not isinstance(report, dict) or report.get("ok") is not True:
            self.refuse(
                "check-goal did not pass: correct what it names", check_goal=report
            )
        state = {**state, "finished": True, "active_step": "finished"}
        self.save(state)
        # a goal withdrawn while the run published: the run carried on, and says so
        record = one_goal_checker().Record(Path(session.directory) / "record")
        withdrawn = record.withdrawal(state["published_goal_name"])
        return {**self.view(state), **({"withdrawn": withdrawn} if withdrawn else {})}


def positional(args: list) -> str | None:
    """The one argument that is neither a flag nor a flag's value."""
    valued = {"--skill", "--publisher-handle", "--role"}
    out, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in valued:
            skip = True
        elif not arg.startswith("--"):
            out.append(arg)
    return out[0] if len(out) == 1 else None


def command(
    rest: list,
    home: Path | None = None,
    agent=None,
    sessions=None,
    symposium=None,
    clock=time.monotonic,
    sleep=time.sleep,
):
    """`/symposium publishing <subcommand> …` -> (exit code, the JSON object to print)."""
    if not rest or rest[0] in ("-h", "--help"):
        return 0, {"usage": USAGE}
    sub, args = rest[0], rest[1:]
    if sub not in FLAGS:
        return 1, {"error": f"unknown publishing command '{sub}'", "usage": USAGE}
    unknown = [
        a.split("=", 1)[0]
        for a in args
        if a.startswith("--") and a.split("=", 1)[0] not in ("--skill", *FLAGS[sub])
    ]
    if unknown:
        return 1, {"error": f"{sub} takes no {', '.join(unknown)}", "usage": USAGE}
    if sessions is None:
        from sessions import Sessions

        sessions = Sessions()
    try:
        publishing = Publishing(
            option(args, "--skill") or "",
            home,
            agent,
            sessions,
            symposium or run_symposium,
            clock,
            sleep,
        )
        if sub == "start":
            answer = publishing.start(
                option(args, "--community"),
                option(args, "--goal-name-property"),
                option(args, "--gate-handle"),
                "--no-gate" in args,
                option(args, "--goal-short-name"),
                option(args, "--role-types"),
                option(args, "--size-classes"),
            )
        elif sub == "publish":
            answer = publishing.publish(
                option(args, "--publisher-handle"),
                option(args, "--role"),
                positional(args),
            )
        elif sub == "size":
            answer = publishing.size(
                option(args, "--publisher-handle"), positional(args)
            )
        elif sub == "status":
            answer = publishing.status()
        else:
            answer = publishing.finish(option(args, "--publisher-handle"))
    except RunError as e:
        return e.exit_code, e.report
    return 0, answer
