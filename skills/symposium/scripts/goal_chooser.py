"""`/symposium goal-chooser …`: the goal chooser's commands, as reference/GOAL_CHOOSER.md sets out.

The goal chooser is a chooser only: for one call site of a skill run it captures the names of the
communities and goals that call site needs, each community marked existing or to be created, and
each goal an existing one. The skill saves the call site's request in its run's folder; the agent
holds the dialog from the pages `capture` and `page` print and writes the response there; the
skill reads it with `response`.

    goal-chooser capture  --skill <s> --call-site <c> [--run-dir <folder>]
    goal-chooser page     --skill <s> --call-site <c> --at <key> [--run-dir <folder>]
    goal-chooser response --skill <s> --call-site <c> [--run-dir <folder>]

The run's folder is the one this agent process holds (runs.py), unless `--run-dir` names one. The
request is `goal_chooser.<call site>.request.json` in it, the response
`goal_chooser.<call site>.response.json`; each is checked against its schema in the skill's
`reference/` by the small checker below, which knows the keywords those schemas use. `capture`
records that it ran, in `goal_chooser.<call site>.capture.json`: when, the request it captured, and
the whole list of items it offers, from which every page is cut. Communities and their goals come
from the data server, through `/symposium data`, never from a session's copy of the record; a
community that does not answer is left out.
`response` reads a response only where its capture ran first, on the request as it stands.

Standard library only, Python 3.9+.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from runs import RunError, Runs, option

SKILL = Path(__file__).resolve().parents[1]
REFERENCE = SKILL / "reference"
REQUEST_SCHEMA = "goal_chooser_request_schema.json"
RESPONSE_SCHEMA = "goal_chooser_response_schema.json"
USAGE = (
    "/symposium goal-chooser <capture|page|response> --skill <skill> --call-site <call site> "
    "[--at <key>] [--run-dir <folder>]"
)
PAGE_SIZE = 10
COUNT_LIMIT = {
    "exactly_one": 1,
    "zero_or_one": 1,
    "one_or_more": None,
    "zero_or_more": None,
}
TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


# ── the schema checker: the keywords the two schemas use ─────────────────────────────────
def faults(instance, schema, root=None, path="$") -> list:
    """Every way `instance` fails `schema`, each as '<path>: <what>'; empty when it passes."""
    root = schema if root is None else root
    if schema is True:
        return []
    if schema is False:
        return [f"{path}: is not allowed here"]
    if "$ref" in schema:
        ref = schema["$ref"]
        target = root
        for part in ref.lstrip("#/").split("/"):
            target = target[part]
        return faults(instance, target, root, path)
    out = []
    kind = schema.get("type")
    if kind is not None:
        kinds = kind if isinstance(kind, list) else [kind]
        ok = any(
            isinstance(instance, TYPES[k])
            and not (k != "boolean" and isinstance(instance, bool))
            for k in kinds
        )
        if not ok:
            return [f"{path}: should be {' or '.join(kinds)}"]
    if "enum" in schema and instance not in schema["enum"]:
        out.append(f"{path}: should be one of {schema['enum']}, not {instance!r}")
    if "const" in schema and instance != schema["const"]:
        out.append(f"{path}: should be {schema['const']!r}")
    if isinstance(instance, str) and len(instance) < schema.get("minLength", 0):
        out.append(f"{path}: should not be empty")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            out.append(f"{path}: should hold at least {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            out.append(f"{path}: should hold at most {schema['maxItems']} items")
        if "items" in schema:
            for i, item in enumerate(instance):
                out += faults(item, schema["items"], root, f"{path}[{i}]")
    if isinstance(instance, dict):
        if "minProperties" in schema and len(instance) < schema["minProperties"]:
            out.append(f"{path}: should hold at least {schema['minProperties']} fields")
        for key in schema.get("required", []):
            if key not in instance:
                out.append(f"{path}: missing '{key}'")
        properties = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in properties:
                out += faults(value, properties[key], root, f"{path}.{key}")
            elif extra is False:
                out.append(f"{path}: unknown field '{key}'")
            elif isinstance(extra, dict):
                out += faults(value, extra, root, f"{path}.{key}")
    for part in schema.get("allOf", []):
        out += faults(instance, part, root, path)
    if "if" in schema:
        branch = "then" if not faults(instance, schema["if"], root, path) else "else"
        if branch in schema:
            out += faults(instance, schema[branch], root, path)
    return out


def load_schema(directory: Path, name: str) -> dict:
    return json.loads((directory / name).read_text())


# ── the commands ─────────────────────────────────────────────────────────────────────────
def run_symposium(argv: list):
    """Run a /symposium command through the skill's entry point -> (exit code, its output,
    parsed when it is one JSON object)."""
    result = subprocess.run(
        [sys.executable, str(SKILL / "scripts" / "main.py"), *argv],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        return result.returncode, json.loads(result.stdout)
    except ValueError:
        return result.returncode, result.stdout


def carrying(request: dict) -> str:
    """What a listed goal carries, in words: the request's `skill`, where it names one, and its
    goal filter."""
    props = ([f"skill={request['skill']}"] if request.get("skill") else []) + [
        f"{k}={v}" for k, v in sorted(request.get("goal_filter", {}).items())
    ]
    return " and ".join(props) if props else "any properties (every research goal)"


def page(items: list, at: str | None = None) -> dict:
    """The page of `items` that begins at the item keyed `at` (the first page where `at` is None):
    up to PAGE_SIZE items, the same items as Markdown lines, and the keys that begin the next and
    the previous page, each None where there is none."""
    start = 0 if at is None else [i["key"] for i in items].index(at)
    shown = items[start : start + PAGE_SIZE]
    lines = []
    for i in shown:
        if "goal" not in i:
            lines.append(f"- `{i['community']}`")
        elif i["title"]:
            lines.append(f"- `{i['community']}` — `{i['goal']}`: {i['title']}")
        else:
            lines.append(f"- `{i['community']}` — `{i['goal']}`")
    return {
        "items": shown,
        "display": "".join(f"{line}\n" for line in lines),
        "next": items[start + PAGE_SIZE]["key"]
        if start + PAGE_SIZE < len(items)
        else None,
        "prev": items[max(start - PAGE_SIZE, 0)]["key"] if start > 0 else None,
    }


class GoalChooser:
    def __init__(
        self,
        skill: str,
        home: Path | None = None,
        agent=None,
        sessions=None,
        schema_dir: Path | None = None,
        symposium=run_symposium,
    ):
        if not skill:
            raise RunError({"error": "--skill names the skill whose run this is"})
        self.skill = skill
        self.runs = Runs(skill, home, agent)
        self.sessions = sessions
        self.schemas = schema_dir or REFERENCE
        self.symposium = symposium

    def run_dir(self, given: str | None) -> Path:
        if given:
            folder = Path(given).expanduser()
            if not folder.is_dir():
                raise RunError({"error": f"no run folder {folder}"})
            return folder
        folder = self.runs.held()
        if folder is None:
            raise RunError(
                {
                    "error": "this agent process holds no run of "
                    f"{self.skill}: `/symposium run start` first"
                }
            )
        return folder

    def file(self, folder: Path, call_site: str, kind: str) -> Path:
        if not call_site or "/" in call_site or "\\" in call_site:
            raise RunError(
                {"error": "--call-site names the call site, e.g. review.sources"}
            )
        return folder / f"goal_chooser.{call_site}.{kind}.json"

    def read_checked(self, path: Path, schema_name: str, call_site: str):
        """-> (the object, its faults)."""
        try:
            data = json.loads(path.read_text())
        except ValueError as e:
            return None, [f"$: not JSON ({e})"]
        found = faults(data, load_schema(self.schemas, schema_name))
        if isinstance(data, dict) and data.get("call_site") not in (None, call_site):
            found.append(f"$.call_site: should be {call_site!r}")
        return data, found

    # capture ------------------------------------------------------------------------------
    def eligible(self, access: str) -> list:
        """The community sessions this machine holds with the access asked, roles refreshed: the
        community's own sessions first, then server-level ones, so a community is read as one of
        its members wherever this machine holds one."""
        out = []
        for session in self.sessions.all():
            if not session.community:
                continue
            self.symposium(["access", "--user-context", session.user_context()])
            fresh = self.sessions.at(session.directory) or session
            if access == "read" or fresh.holds(("publish",)) is True:
                out.append(fresh)
        return sorted(out, key=lambda s: not s.home)

    def community_goals(self, request: dict, user_context: str) -> list | None:
        """A community as `user_context` reads it on the data server: None where its listing of
        research goals does not answer, so it is not live; otherwise, where the request asks for
        goals, its current goals (each listed goal fetched whole into a temporary folder, then
        Symposium's own `goals` over that folder, as `user_context`, with `skill` where the request
        names one and every `goal_filter` property, so versions, withdrawal and the filter are
        `goals`' own), each by its name with its `title` apart, empty where it carries none; and
        where it asks for none, no goals."""
        code, listed = self.symposium(
            ["data", "artifacts", "--type", "ResearchGoal", "--all"]
            + ["--user-context", user_context]
        )
        if code != 0 or not isinstance(listed, dict):
            return None
        if request["goals_per_community"] == "none":
            return []
        where = ([f"skill={request['skill']}"] if request.get("skill") else []) + [
            f"{k}={v}" for k, v in sorted(request.get("goal_filter", {}).items())
        ]
        with tempfile.TemporaryDirectory() as folder:
            for item in listed.get("items", []):
                code, doc = self.symposium(
                    ["data", "artifact", item["name"], "--user-context", user_context]
                )
                if code != 0 or not isinstance(doc, dict):
                    return None
                (Path(folder) / f"{item['name']}.json").write_text(json.dumps(doc))
            argv = ["goals"]
            for clause in where:
                argv += ["--where", clause]
            # `/symposium` names the session a command runs as, even where `--record` names the
            # copy it reads; this community's own session, as for the listing
            code, answer = self.symposium(
                [*argv, "--record", folder, "--user-context", user_context]
            )
        if code != 0 or not isinstance(answer, dict):
            return None
        return [
            {
                "name": g["name"],
                "title": g.get("properties", {}).get("title") or "",
                "created": g.get("created") or "",
                "current": g.get("current", True),
            }
            for g in answer.get("goals", [])
        ]

    def items(self, request: dict, eligible: list) -> list:
        """The items `capture` offers, in order, each live community read once: where the request
        asks for goals, a community and goal pair per goal (titled pairs first, then the rest, each
        group newest first, then by community and goal name); where it asks for none, a community
        per live community, by name."""
        pairs, communities, seen = [], [], set()
        for session in eligible:
            if session.community.lower() in seen:
                continue
            seen.add(session.community.lower())
            context = session.user_context()
            goals = self.community_goals(request, context)
            if goals is None:
                continue  # not live: it does not answer on its data server
            if request["goals_per_community"] == "none":
                communities.append(
                    {
                        "key": session.community,
                        "community": session.community,
                        "user_context": context,
                    }
                )
            for g in goals:
                pairs.append(
                    {
                        "key": f"{session.community}/{g['name']}",
                        "community": session.community,
                        "user_context": context,
                        "goal": g["name"],
                        "title": g["title"],
                        "created": g["created"],
                        "current": g["current"],
                    }
                )
        if request["goals_per_community"] == "none":
            return sorted(communities, key=lambda i: i["community"])
        pairs.sort(key=lambda i: (i["community"], i["goal"]))
        pairs.sort(key=lambda i: i["created"], reverse=True)
        pairs.sort(key=lambda i: not i["title"])
        return pairs

    def capture(self, call_site: str, run_dir: str | None) -> dict:
        folder = self.run_dir(run_dir)
        path = self.file(folder, call_site, "request")
        if not path.is_file():
            raise RunError(
                {
                    "error": f"no request saved for call site {call_site}",
                    "expected": str(path),
                }
            )
        request, found = self.read_checked(path, REQUEST_SCHEMA, call_site)
        if found:
            raise RunError(
                {"error": f"the request at {path} is invalid", "faults": found}
            )
        eligible = self.eligible(request["access"])
        items = self.items(request, eligible)
        self.record_capture(folder, call_site, path, items)
        live = {i["community"].lower(): i["user_context"] for i in items}
        asks_goals = request["goals_per_community"] != "none"
        provided = request.get("user_provided", {})
        problems = []
        communities = []
        for name in provided.get("communities", []):
            context = live.get(name.lower())
            entry = {"community": name, "eligible": context is not None}
            if context is not None:
                entry["user_context"] = context
                if asks_goals:
                    entry["goals"] = [
                        i for i in items if i["community"].lower() == name.lower()
                    ]
            else:
                problems.append(
                    f"{name} is not a live community where this machine holds a session with "
                    f"{request['access']} access"
                )
            communities.append(entry)
        limit = COUNT_LIMIT[request["communities"]]
        if limit is not None and len(provided.get("communities", [])) > limit:
            problems.append(
                f"the prompt names {len(provided['communities'])} communities; this call site "
                f"captures {request['communities'].replace('_', ' ')}: ask the user which"
            )
        goals = []
        for pair in provided.get("goals", []):
            key = f"{pair['community']}/{pair['goal']}".lower()
            found = any(i["key"].lower() == key for i in items)
            goals.append({**pair, "found": found})
            if not found:
                problems.append(
                    f"{pair['goal']} is not a goal in {pair['community']} carrying "
                    f"{carrying(request)}"
                )
        return {
            "run_dir": str(folder),
            "request": request,
            "eligible_sessions": [
                {
                    "community": s.community,
                    "user_context": s.user_context(),
                    "roles": s.view()["roles"],
                }
                for s in eligible
            ],
            "page": page(items),
            "user_provided": {"communities": communities, "goals": goals},
            "problems": problems,
            "response_path": str(self.file(folder, call_site, "response")),
        }

    def record_capture(self, folder: Path, call_site: str, request: Path, items: list):
        """Record that `capture` ran for this call site: when, the request it captured, and the
        whole list of items, from which every page is cut."""
        record = {
            "call_site": call_site,
            "captured_ns": time.time_ns(),
            "request_sha256": hashlib.sha256(request.read_bytes()).hexdigest(),
            "items": items,
        }
        self.file(folder, call_site, "capture").write_text(json.dumps(record))

    def capture_faults(self, folder: Path, call_site: str, response: Path) -> list:
        """Why a saved response cannot be read: no capture ran for its call site, the request
        changed since, or the response was written before the capture."""
        marker = self.file(folder, call_site, "capture")
        if not marker.is_file():
            return [
                f"the response for {call_site} was written without `goal-chooser capture`: "
                "run capture, hold the dialog from what it prints, then write the response"
            ]
        try:
            record = json.loads(marker.read_text())
        except ValueError:
            return [f"the capture record {marker} is not JSON: capture again"]
        request = self.file(folder, call_site, "request")
        if not request.is_file() or (
            hashlib.sha256(request.read_bytes()).hexdigest()
            != record.get("request_sha256")
        ):
            return [
                f"the request for {call_site} changed after it was captured: capture again"
            ]
        if response.stat().st_mtime_ns < int(record.get("captured_ns", 0)):
            return [
                f"the response for {call_site} was written before its capture: hold the "
                "dialog from what capture printed, then write the response"
            ]
        return []

    # page ---------------------------------------------------------------------------------
    def page_at(self, call_site: str, run_dir: str | None, at: str | None) -> dict:
        """The page that begins at the item keyed `at`, cut from the capture record."""
        marker = self.file(self.run_dir(run_dir), call_site, "capture")
        if not marker.is_file():
            raise RunError(
                {
                    "error": f"{call_site} was not captured: run `goal-chooser capture` first"
                }
            )
        items = json.loads(marker.read_text()).get("items", [])
        if not at or at not in {i["key"] for i in items}:
            raise RunError(
                {
                    "error": f"no item keyed {at!r} in what {call_site} captured: use a page's "
                    "`next` or `prev`"
                }
            )
        return page(items, at)

    # response -----------------------------------------------------------------------------
    def response(self, call_site: str, run_dir: str | None) -> dict:
        folder = self.run_dir(run_dir)
        path = self.file(folder, call_site, "response")
        if not path.is_file():
            return {"call_site": call_site, "status": "absent"}
        unread = self.capture_faults(folder, call_site, path)
        if unread:
            raise RunError(
                {"error": f"the response at {path} cannot be read", "faults": unread}
            )
        data, found = self.read_checked(path, RESPONSE_SCHEMA, call_site)
        if found:
            raise RunError(
                {"error": f"the response at {path} is invalid", "faults": found}
            )
        return data


def command(
    rest: list, home: Path | None = None, agent=None, sessions=None, symposium=None
):
    """`/symposium goal-chooser <subcommand> …` -> (exit code, the JSON object to print)."""
    if not rest or rest[0] in ("-h", "--help"):
        return 0, {"usage": USAGE}
    sub, args = rest[0], rest[1:]
    if sessions is None:
        from sessions import Sessions

        sessions = Sessions()
    try:
        chooser = GoalChooser(
            option(args, "--skill") or "",
            home,
            agent,
            sessions,
            symposium=symposium or run_symposium,
        )
        call_site = option(args, "--call-site") or ""
        run_dir = option(args, "--run-dir")
        if sub == "capture":
            answer = chooser.capture(call_site, run_dir)
        elif sub == "page":
            answer = chooser.page_at(call_site, run_dir, option(args, "--at"))
        elif sub == "response":
            answer = chooser.response(call_site, run_dir)
        else:
            return 1, {"error": f"unknown goal-chooser command '{sub}'", "usage": USAGE}
    except RunError as e:
        return 1, e.report
    return 0, answer
