"""`/symposium goal-chooser …`: the goal chooser's commands, as reference/GOAL_CHOOSER.md sets out.

The goal chooser is a chooser only: for one call site of a skill run it captures the names of the
communities and goals that call site needs, each community marked existing or to be created, and
each goal an existing one. The skill saves the call site's request in its run's folder; the agent
holds the dialog from the pages `capture` and `page` print and writes the response there; the
skill reads it with `response`.

    goal-chooser capture  --skill <s> --call-site <c> [--run-dir <folder>]
    goal-chooser page     --skill <s> --call-site <c> --at <key> [--run-dir <folder>]
    goal-chooser page     --skill <s> --call-site <c> --community <host>/<community>
                          [--at <key>] [--run-dir <folder>]
    goal-chooser response --skill <s> --call-site <c> [--run-dir <folder>]
    goal-chooser graph    --skill <s> --call-site <c> [--call-site <c> …] [--type <type>]
                          [--run-dir <folder>]

The run's folder is the one this agent process holds (runs.py), unless `--run-dir` names one. The
request is `goal_chooser.<call site>.request.json` in it, the response
`goal_chooser.<call site>.response.json`; each is checked against its schema in the skill's
`reference/` by the small checker below, which knows the keywords those schemas use. `capture`
records that it ran, in `goal_chooser.<call site>.capture.json`: when, the request it captured, and
the whole list of items it offers, from which every page is cut; for a request whose
`goals_per_community` is `zero_or_more`, also the list of communities the dialog offers first,
each community's goals then paged with `page --community`. Communities and their goals come
from the data servers, each read once with `/symposium data eligible`, never from a session's copy
of the record; a server that does not answer is left out.
`response` reads a response only where its capture ran first, on the request as it stands.
`graph` gives a run's input set from the responses of its read call sites: it syncs each
community captured, through the response's `user_context`, and has tools/goals.py `composite`
put together the graphs of the goals captured there (GOAL_ISOLATION.md, "The run's data"). Each
time it gives a set it records so, for each call site it read, in
`goal_chooser.<call site>.graph.json`: when, the call sites read together, and the names of the
artifacts in the set; a refused `graph` records nothing.

Standard library only, Python 3.9+.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from runs import KEY_UNUSABLE, RunError, Runs, option

SKILL = Path(__file__).resolve().parents[1]
TOOLCHAIN = SKILL / "toolchain" if (SKILL / "toolchain").is_dir() else SKILL.parents[1]
REFERENCE = SKILL / "reference"
REQUEST_SCHEMA = "goal_chooser_request_schema.json"
RESPONSE_SCHEMA = "goal_chooser_response_schema.json"
USAGE = (
    "/symposium goal-chooser <capture|page|response|graph> --skill <skill> --call-site "
    "<call site> [--call-site <call site> …] [--at <key>] [--community <host>/<community>] "
    "[--type <type>] [--run-dir <folder>]"
)
PAGE_SIZE = 10
#: The most data servers `capture` reads at once.
MAX_PARALLEL = 16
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
    "integer": int,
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
    if (
        "minimum" in schema
        and isinstance(instance, (int, float))
        and not isinstance(instance, bool)
        and instance < schema["minimum"]
    ):
        out.append(f"{path}: should be at least {schema['minimum']}")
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
    parsed when it is one JSON object). Raises RunError when the session's key cannot be
    opened: whatever the caller does next as that session would fail too, and ask the user's
    keychain again."""
    result = subprocess.run(
        [sys.executable, str(SKILL / "scripts" / "main.py"), *argv],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        answer = json.loads(result.stdout)
    except ValueError:
        answer = result.stdout
    if result.returncode == KEY_UNUSABLE:
        raise RunError(key_report(answer))
    return result.returncode, answer


def key_report(answer) -> dict:
    """{error, key_error} of a command that exited KEY_UNUSABLE: from its JSON object, or from
    a free-text report's `! <error>` and `key_error: <reason>` lines."""
    if isinstance(answer, dict):
        return {k: answer[k] for k in ("error", "key_error") if k in answer}
    message = re.search(r"^! (.+)$", answer, re.M)
    reason = re.search(r"^\s*key_error: (\w+)$", answer, re.M)
    return {
        "error": message.group(1) if message else answer.strip(),
        "key_error": reason.group(1) if reason else "unknown",
    }


def carrying(request: dict) -> str:
    """What a listed goal carries, in words: the request's `skill`, where it names one, and its
    goal filter."""
    props = where(request)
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
            lines.append(f"- `{i['host']}/{i['community']}`")
        elif i["title"]:
            lines.append(
                f"- `{i['host']}/{i['community']}` — `{i['goal']}`: {i['title']}"
            )
        else:
            lines.append(f"- `{i['host']}/{i['community']}` — `{i['goal']}`")
    return {
        "items": shown,
        "display": "".join(f"{line}\n" for line in lines),
        "next": items[start + PAGE_SIZE]["key"]
        if start + PAGE_SIZE < len(items)
        else None,
        "prev": items[max(start - PAGE_SIZE, 0)]["key"] if start > 0 else None,
    }


def where(request: dict) -> list:
    """The request's `skill` and goal filter as `<property>=<value>` clauses."""
    return ([f"skill={request['skill']}"] if request.get("skill") else []) + [
        f"{k}={v}" for k, v in sorted(request.get("goal_filter", {}).items())
    ]


def flatten(model: list, request: dict) -> list:
    """The items `capture` offers, in order, from the communities the data servers answered:
    where the request asks for goals, a community and goal pair per goal (titled pairs first,
    then the rest, each group newest first, then by community, goal name and host); where it
    asks for none, a community per community, by name, then host. Each item's `key` is
    `<host>/<community>`, with `/<goal>` for a pair."""
    if request["goals_per_community"] == "none":
        return community_items(model)
    pairs = [
        {
            "key": f"{c['host']}/{c['community']}/{g['name']}",
            "host": c["host"],
            "community": c["community"],
            "user_context": c["user_context"],
            "goal": g["name"],
            "title": g.get("title") or "",
            "created": g.get("created") or "",
        }
        for c in model
        for g in c.get("goals", [])
    ]
    pairs.sort(key=lambda i: (i["community"], i["goal"], i["host"]))
    pairs.sort(key=lambda i: i["created"], reverse=True)
    pairs.sort(key=lambda i: not i["title"])
    return pairs


def community_items(model: list) -> list:
    """A community item per community the data servers answered, by name, then host: what a
    request asking no goals offers, and what a `zero_or_more` request offers first."""
    items = [
        {
            "key": f"{c['host']}/{c['community']}",
            "host": c["host"],
            "community": c["community"],
            "user_context": c["user_context"],
        }
        for c in model
    ]
    return sorted(items, key=lambda i: (i["community"], i["host"]))


def hosts(found: list) -> str:
    return ", ".join(sorted({i["host"] for i in found}))


def matched(
    items: list, request: dict, problems: list, offered: list | None = None
) -> tuple:
    """The communities and goals the prompt named, each matched, ignoring case, against the
    items of every host -> (communities, goals); what does not match once adds to `problems`.
    A name on more than one host lists each host's candidate for the user to choose from.
    `offered`, for a `zero_or_more` request, is its community items: a community named is
    matched there, so one holding no matching goal is found, and its goals are its pairs."""
    asks_goals = request["goals_per_community"] != "none"
    provided = request.get("user_provided", {})
    communities = []
    for name in provided.get("communities", []):
        on = [
            i
            for i in (items if offered is None else offered)
            if i["community"].lower() == name.lower()
        ]
        by_host: dict = {}
        for i in on:
            by_host.setdefault(i["host"], []).append(i)
        entry = {"community": name, "eligible": bool(by_host)}
        if not by_host:
            problems.append(
                f"{name} is not a live community where this machine holds a session with "
                f"{request['access']} access"
            )
        elif len(by_host) == 1:
            entry["user_context"] = on[0]["user_context"]
            if asks_goals:
                entry["goals"] = pairs_of(items, on[0]["host"], on[0]["community"])
        else:
            problems.append(
                f"{name} is on more than one data server ({hosts(on)}): ask the user which"
            )
            entry["candidates"] = [
                {"host": host, "user_context": held[0]["user_context"]}
                | (
                    {"goals": pairs_of(items, host, held[0]["community"])}
                    if asks_goals
                    else {}
                )
                for host, held in sorted(by_host.items())
            ]
        communities.append(entry)
    limit = COUNT_LIMIT[request["communities"]]
    if limit is not None and len(provided.get("communities", [])) > limit:
        problems.append(
            f"the prompt names {len(provided['communities'])} communities; this call site "
            f"captures {request['communities'].replace('_', ' ')}: ask the user which"
        )
    goals = []
    for pair in provided.get("goals", []):
        on = [
            i
            for i in items
            if "goal" in i
            and i["community"].lower() == pair["community"].lower()
            and i["goal"].lower() == pair["goal"].lower()
        ]
        entry = {**pair, "found": bool(on)}
        if not on:
            problems.append(
                f"{pair['goal']} is not a goal in {pair['community']} carrying "
                f"{carrying(request)}"
            )
        elif len(on) > 1:
            problems.append(
                f"{pair['goal']} in {pair['community']} is on more than one data server "
                f"({hosts(on)}): ask the user which"
            )
            entry["candidates"] = [
                {"host": i["host"], "user_context": i["user_context"], "key": i["key"]}
                for i in sorted(on, key=lambda i: i["host"])
            ]
        goals.append(entry)
    return communities, goals


def pairs_of(items: list, host: str, community: str) -> list:
    """The community and goal pairs of one community on one host, in the items' order."""
    return [
        i
        for i in items
        if "goal" in i and i["host"] == host and i["community"] == community
    ]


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
    def encrypted(self, session) -> bool:
        """The session's key file is one Skill 0.4.3 or earlier encrypted: using it may prompt.
        Only the file's first line is read. Transitional, as the keystore's
        `convert_encrypted_key` is (tools/symposium-data/keystore.py, which lays the files out)."""
        server = session.server_id.replace(":", "_").replace("/", "_")
        folder = self.sessions.root / "keys" / server / (session.home or "admin")
        try:
            with open(folder / f"{session.handle}.ed25519.pem", "rb") as fh:
                return b"ENCRYPTED" in fh.readline()
        except OSError:
            return False

    def reachable(self, request: dict) -> tuple:
        """Every data server this machine holds community sessions on, each read once with
        `data eligible` and all of them at once -> (the communities they answer, each tagged with
        its server's `host`; the problems to report). A server that does not answer, or answers
        as another server, is left out silently; one that refuses the call is a problem, and so
        is a session whose key can never be opened. A key the keychain refuses to unlock ends
        the capture (RunError). While a key to be used is still encrypted the servers are read
        one after another, so that one refusal is the only prompt the user sees."""
        groups: dict = {}
        for session in self.sessions.all():
            if session.community and session.data_server_url and session.server_id:
                key = (session.data_server_url, session.server_id)
                groups.setdefault(key, []).append(session)
        if not groups:
            return [], []
        depth = "community" if request["goals_per_community"] == "none" else "goal"

        def read(group: tuple):
            (url, server_id), held = group
            with tempfile.TemporaryDirectory() as folder:
                listed = Path(folder) / "sessions.json"
                listed.write_text(
                    json.dumps(
                        [
                            {
                                "community": s.community,
                                "handle": s.handle,
                                "home": s.home or None,
                            }
                            for s in held
                        ]
                    )
                )
                argv = ["data", "eligible", "--data-server-url", url]
                argv += ["--server-id", server_id, "--sessions", str(listed)]
                argv += ["--access", request["access"], "--depth", depth]
                for clause in where(request):
                    argv += ["--where", clause]
                return self.symposium(argv)

        if any(self.encrypted(s) for held in groups.values() for s in held):
            answers = [read(group) for group in groups.items()]
        else:
            with ThreadPoolExecutor(min(len(groups), MAX_PARALLEL)) as pool:
                answers = list(pool.map(read, groups.items()))
        model, problems = [], []
        for ((url, _), held), (code, answer) in zip(groups.items(), answers):
            if code == 0 and isinstance(answer, dict):
                host = urlsplit(url).netloc
                # the server names a session as it was sent; the machine, by its user_context
                names = {f"{s.community}/{s.handle}": s.user_context() for s in held}
                model += [
                    {"host": host, **c, "user_context": names[c["user_context"]]}
                    for c in answer.get("communities", [])
                ]
                # one key can serve many sessions: each thing to do is said once
                for unusable in answer.get("unusable_keys", []):
                    if unusable["error"] not in problems:
                        problems.append(unusable["error"])
                continue
            report = answer if isinstance(answer, dict) else {}
            if report.get("kind") in ("unreachable", "server_id_mismatch"):
                continue
            problems.append(f"{url}: {report.get('error') or str(answer).strip()}")
        return model, problems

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
        model, problems = self.reachable(request)
        items = flatten(model, request)
        offered = (
            community_items(model)
            if request["goals_per_community"] == "zero_or_more"
            else None
        )
        self.record_capture(folder, call_site, path, items, offered)
        communities, goals = matched(items, request, problems, offered)
        return {
            "run_dir": str(folder),
            "request": request,
            "page": page(items if offered is None else offered),
            "user_provided": {"communities": communities, "goals": goals},
            "problems": problems,
            "response_path": str(self.file(folder, call_site, "response")),
        }

    def record_capture(
        self,
        folder: Path,
        call_site: str,
        request: Path,
        items: list,
        offered: list | None = None,
    ):
        """Record that `capture` ran for this call site: when, the request it captured, and the
        whole list of items, from which every page is cut; for a `zero_or_more` request, also
        its community items, the dialog's first list."""
        record = {
            "call_site": call_site,
            "captured_ns": time.time_ns(),
            "request_sha256": hashlib.sha256(request.read_bytes()).hexdigest(),
            "items": items,
        }
        if offered is not None:
            record["communities"] = offered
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
    def page_at(
        self,
        call_site: str,
        run_dir: str | None,
        at: str | None,
        community: str | None = None,
    ) -> dict:
        """The page that begins at the item keyed `at`, cut from the capture record: from its
        community items where the request is `zero_or_more`, else from its items. With
        `community`, that community's goals, from its first page unless `at` is given."""
        folder = self.run_dir(run_dir)
        marker = self.file(folder, call_site, "capture")
        if not marker.is_file():
            raise RunError(
                {
                    "error": f"{call_site} was not captured: run `goal-chooser capture` first"
                }
            )
        record = json.loads(marker.read_text())
        offered = record.get("communities")
        if community is not None:
            return self.community_page(folder, call_site, record, community, at)
        items = record.get("items", []) if offered is None else offered
        if not at or at not in {i["key"] for i in items}:
            raise RunError(
                {
                    "error": f"no item keyed {at!r} in what {call_site} captured: use a page's "
                    "`next` or `prev`"
                }
            )
        return page(items, at)

    def community_page(
        self, folder: Path, call_site: str, record: dict, community: str, at: str | None
    ) -> dict:
        """One community's goals, for step 3 of a `zero_or_more` dialog: its pairs from the
        capture record, paged; an empty page saying so where it holds no matching goal."""
        offered = record.get("communities")
        if offered is None:
            raise RunError(
                {
                    "error": f"{call_site} does not ask zero or more goals per community: "
                    "page --community is for a request whose goals_per_community is "
                    "zero_or_more"
                }
            )
        found = next((c for c in offered if c["key"] == community), None)
        if found is None:
            raise RunError(
                {
                    "error": f"no community keyed {community!r} in what {call_site} "
                    "captured: use a key from its community pages"
                }
            )
        goals = pairs_of(record.get("items", []), found["host"], found["community"])
        if not goals:
            request = json.loads(self.file(folder, call_site, "request").read_text())
            return {
                "items": [],
                "display": f"No goal in `{community}` carries {carrying(request)}.\n",
                "next": None,
                "prev": None,
            }
        if at is not None and at not in {i["key"] for i in goals}:
            raise RunError(
                {
                    "error": f"no goal keyed {at!r} in {community}: use a page's `next` or "
                    "`prev`"
                }
            )
        return page(goals, at)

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

    # graph --------------------------------------------------------------------------------
    def graph(self, call_sites: list, run_dir: str | None, type_: str | None) -> dict:
        """The run's input set from its read call sites' responses: one part per community
        captured, its goals the chosen ones, the current goals the request's filter matches
        (`every`), or the whole community (`none`); each community synced first, then
        tools/goals.py `composite`."""
        if not call_sites:
            raise RunError(
                {"error": "graph takes --call-site <call site>, once for each"}
            )
        folder = self.run_dir(run_dir)
        parts: dict = {}
        for call_site in call_sites:
            answer = self.response(call_site, run_dir)
            if answer["status"] == "absent":
                raise RunError(
                    {"error": f"{call_site} has no response: capture it first"}
                )
            request, _ = self.read_checked(
                self.file(folder, call_site, "request"), REQUEST_SCHEMA, call_site
            )
            if request["access"] != "read":
                raise RunError(
                    {
                        "error": f"{call_site} captures a community to publish into, not "
                        "goals to read: graph reads a read call site"
                    }
                )
            for c in answer.get("communities", []):
                if c["new"]:
                    continue
                session = self.session_for(c["user_context"])
                key = f"{urlsplit(session.data_server_url).netloc}/{session.community}"
                p = parts.setdefault(
                    key,
                    {
                        "key": key,
                        "community": session.community,
                        "user_context": c["user_context"],
                        "session": session,
                        "scopes": [],
                        "chosen": [],
                        "filters": [],
                    },
                )
                p["scopes"].append(c["goals_scope"])
                if c["goals_scope"] == "chosen":
                    p["chosen"] += [g["name"] for g in c["goals"]]
                elif c["goals_scope"] == "every":
                    p["filters"].append(where(request))
        goals = goals_module()
        built = []
        for p in parts.values():
            code, out = self.symposium(["sync", "--user-context", p["user_context"]])
            if code != 0:
                raise RunError(
                    {"error": f"sync of {p['user_context']} failed", "sync": out}
                )
            record = goals.Record(p["session"].directory / "record")
            if "none" in p["scopes"]:
                names, scope = None, "none"
            else:
                names = list(dict.fromkeys(p["chosen"]))
                for clauses in p["filters"]:
                    wanted = [tuple(c.split("=", 1)) for c in clauses]
                    names += [
                        g["name"]
                        for g in record.current(wanted)
                        if g["name"] not in names
                    ]
                for name in names:
                    if (problem := goals.require_goal(record, name)) is not None:
                        raise RunError({"error": f"{p['community']}: {problem}"})
                scope = "every" if "every" in p["scopes"] else "chosen"
            built.append(
                {
                    "key": p["key"],
                    "community": p["community"],
                    "user_context": p["user_context"],
                    "goals_scope": scope,
                    "record": record,
                    "goals": names,
                }
            )
        answer = goals.composite(built, type_)
        self.record_graph(folder, call_sites, type_, answer)
        return answer

    def record_graph(self, folder: Path, call_sites: list, type_, answer: dict) -> None:
        """Record that `graph` gave a set, for each call site it read: when, the call sites read
        together, the `--type`, the parts and the names of the artifacts in the set."""
        names = sorted({a["name"] for a in answer.get("artifacts", [])})
        for call_site in dict.fromkeys(call_sites):
            record = {
                "call_site": call_site,
                "ran_ns": time.time_ns(),
                "call_sites": list(dict.fromkeys(call_sites)),
                "type": type_,
                "parts": answer.get("parts", []),
                "artifacts": names,
            }
            self.file(folder, call_site, "graph").write_text(json.dumps(record))

    def session_for(self, user_context: str):
        from sessions import SessionError

        try:
            session, _ = self.sessions.selected(["--user-context", user_context])
        except SessionError as e:
            raise RunError(e.report) from None
        return session


def goals_module():
    """tools/goals.py: the graph module, which puts the input set together."""
    sys.path.insert(0, str(TOOLCHAIN / "tools"))
    import goals

    return goals


def options(rest: list, name: str) -> list:
    """Every value of an option given more than once."""
    out = []
    for i, arg in enumerate(rest):
        if arg == name and i + 1 < len(rest):
            out.append(rest[i + 1])
        elif arg.startswith(name + "="):
            out.append(arg.split("=", 1)[1])
    return out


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
            answer = chooser.page_at(
                call_site, run_dir, option(args, "--at"), option(args, "--community")
            )
        elif sub == "response":
            answer = chooser.response(call_site, run_dir)
        elif sub == "graph":
            answer = chooser.graph(
                options(args, "--call-site"), run_dir, option(args, "--type")
            )
        else:
            return 1, {"error": f"unknown goal-chooser command '{sub}'", "usage": USAGE}
    except RunError as e:
        return e.exit_code, e.report
    return 0, answer
