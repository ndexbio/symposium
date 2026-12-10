"""Goals and their graphs, read from a copy of the record.

    goals.py goals      [--record <dir>] [--where <property>=<value> ...] [--versions]
    goals.py graph      [--record <dir>] --goal <name> [--goal <name> ...] [--type <type>] [--versions]
    goals.py provenance [--record <dir>] --artifact <name>
    goals.py check-goal [--record <dir>] --goal <name>

`/symposium goals`, `graph`, `provenance` and `check-goal` run this in a community's session,
where the record copy is `record/`; `--record` names another. Each prints one JSON object.
Nothing is written. skills/symposium/reference/GOAL_GRAPH.md documents the commands and the
definition of a goal's graph that `graph` computes:

- **Owned artifacts:** every artifact whose `serves_goals` names any version of the goal.
- **Cited artifacts:** every artifact an owned artifact cites in its `inputs`, `produced_by`,
  `used_models` or `extracted_from`, or in the citation of one of its Grounds. A cited artifact
  still belongs to the goals its own `serves_goals` names.
- **Nothing else.** An artifact that only a cited artifact cites is not in the graph.

Links are resolved by `symposium_rules.links.derived_links`, the resolver the record browser draws with:
from addresses an artifact holds, never from names.

**Versions.** An artifact's versions are the artifacts of its own type linked to it by
`supersedes`, forwards and backwards; a supersession across types makes no version. Its latest
version is the one no other version supersedes; where versions branch, the most recently created
latest version stands for the item. `goals` and `graph` show each item once, by its latest
version, and every version with `--versions`. A goal is **withdrawn** where its latest version's
`supersedes_rationale` begins `Withdrawn by @<handle>: `, the handle that of a member who has
published in the record (tools/CANONICAL.md); `goals` leaves it out without `--versions`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from record_links import derived_links, load_record  # noqa: E402
from symposium_rules.goals import IDENTITY, Goals  # noqa: E402
from validate import parse_address  # noqa: E402

#: The links that make an artifact cited by the artifact holding them: header properties
#: `inputs`, `produced_by`, `used_models`, `extracted_from`, and a Ground's citation (the
#: resolver names it `grounded_by`, or `testimony` when it lands on another Argument's
#: Assertion). `supersedes`, `recipients`, `serves_goals` and links in prose do not.
CITING = {
    "inputs",
    "produced_by",
    "used_models",
    "extracted_from",
    "grounded_by",
    "testimony",
}
#: What provenance follows back from an artifact: how it was made and from what.
PRODUCING = {"produced_by", "inputs", "used_models"}
#: A data-server location of an artifact in a community's record.
ARTIFACT_LOCATION = re.compile(r"/v1/communities/([A-Za-z0-9_]+)/artifacts/([^/?#\s]+)")


class Record(Goals):
    """A record copy and its links, each computed once."""

    def __init__(self, record_dir: Path):
        super().__init__(load_record(record_dir))

    @classmethod
    def from_artifacts(cls, artifacts: list) -> Record:
        """A Record of artifacts already loaded, as the record browser holds them."""
        record = cls.__new__(cls)
        Goals.__init__(record, artifacts)
        return record

    def goals_served(self, name: str) -> list[str]:
        """The goals an artifact's `serves_goals` names, as resolved against the record."""
        return [
            link["target"]
            for link in self.links.get(name, [])
            if link["rel"] == "serves_goals"
        ]

    def owned(self, goal: str) -> list[str]:
        """Every artifact whose `serves_goals` names any version of the goal."""
        versions = set(self.versions(goal))
        return [a for a in self.links if versions & set(self.goals_served(a))]

    def entry(self, name: str, relation: str) -> dict:
        h = self.header(name)
        return {
            "name": name,
            "type": h.get("type"),
            "title": h.get("title"),
            "created": h.get("created"),
            "relation": relation,
            "belongs_to": self.goals_served(name),
            "current": name not in self.superseded_by,
            "superseded_by": self.superseded_by.get(name, []),
        }

    def unresolved(self, name: str) -> list[str]:
        """Addresses in an artifact's citing fields that name nothing in this record."""
        doc = self.index[name]["art"]
        h = doc["artifact"]
        found = []
        for key in ("produced_by", "extracted_from"):
            found.append(h.get(key))
        for key in ("inputs", "used_models"):
            v = h.get(key)
            found.extend(v if isinstance(v, list) else [v] if v else [])
        found.extend(
            o.get("citation")
            for o in doc.get("objects", [])
            if o.get("type") == "Ground"
        )
        out = []
        for addr in found:
            p = parse_address(addr) if isinstance(addr, str) else None
            if p and p["root"] not in self.index and addr not in out:
                out.append(addr)
        return out

    def external(self, name: str) -> list[dict]:
        """Artifacts in another community an artifact links to by data-server location."""
        out = []
        for o in self.index[name]["art"].get("objects", []):
            m = ARTIFACT_LOCATION.search(str(o.get("location", "")))
            if m:
                out.append(
                    {
                        "from": name,
                        "content": o.get("name"),
                        "community": m.group(1),
                        "artifact": m.group(2),
                    }
                )
        return out


def fail(message: str) -> int:
    print(json.dumps({"error": message}))
    return 1


def require_goal(record: Record, goal: str) -> str | None:
    """None when `goal` is a ResearchGoal in the record; otherwise what is wrong."""
    if goal not in record.index:
        return f"no artifact named {goal} in this record copy: sync, or check the name with `goals`"
    if record.index[goal]["type"] != "ResearchGoal":
        return f"{goal} is a {record.index[goal]['type']}, not a ResearchGoal"
    return None


def cmd_goals(record: Record, where: list[str], all_versions: bool = False) -> int:
    wanted = []
    for clause in where:
        key, sep, value = clause.partition("=")
        if not sep or not key:
            return fail(f"--where takes <property>=<value>, not {clause!r}")
        wanted.append((key, value))

    def matches(h: dict) -> bool:
        return all(str(h.get(k, "")) == v for k, v in wanted)

    if not all_versions:
        goals = record.current(wanted)
        print(json.dumps({"goals": goals, "count": len(goals)}))
        return 0
    goals = []
    for versions in record.groups():
        head = record.latest(versions[0])
        for v in versions:
            h = record.header(v)
            if matches(h):
                goals.append(
                    {
                        "name": v,
                        "goal": head,
                        "created": h.get("created"),
                        "current": v == head,
                        "supersedes_rationale": h.get("supersedes_rationale") or "",
                        "properties": {k: x for k, x in h.items() if k not in IDENTITY},
                    }
                )
    print(json.dumps({"goals": goals, "count": len(goals)}))
    return 0


def goal_graph(
    record: Record, goals: list[str], type_: str | None = None, all_versions: bool = False
) -> dict:
    """The graph of one goal, or of several together, from any version of each: what `graph`
    prints. Each goal must be a ResearchGoal in the record (`require_goal`)."""
    goal_versions: list[str] = []
    for goal in goals:
        goal_versions.extend(v for v in record.versions(goal) if v not in goal_versions)
    owned: list[str] = []
    for goal in goals:
        owned.extend(a for a in record.owned(goal) if a not in owned)
    cited: list[str] = []
    for name in owned:
        for link in record.links[name]:
            t = link["target"]
            if (
                link["rel"] in CITING
                and t not in owned
                and t not in goal_versions
                and t not in cited
            ):
                cited.append(t)
    heads = []
    for goal in goals:
        if (h := record.latest(goal)) not in heads:
            heads.append(h)
    artifacts = []
    for h in heads:
        e = record.entry(h, "goal")
        e["versions"] = record.versions(h)
        artifacts.append(e)
    if all_versions:
        artifacts += [record.entry(a, "owned") for a in owned]
    else:
        # each owned item once, by its latest version that serves the goal
        placed: set = set()
        for a in owned:
            if a in placed:
                continue
            serving = [v for v in record.versions(a) if v in owned]
            placed.update(serving)
            e = record.entry(serving[-1], "owned")
            e["versions"] = serving[:-1]
            artifacts.append(e)
    artifacts += [record.entry(a, "cited") for a in cited]
    if type_:
        artifacts = [
            e for e in artifacts if e["type"] == type_ or e["relation"] == "goal"
        ]
    return {
        "goals": goals,
        "artifacts": artifacts,
        "counts": {
            "owned": sum(e["relation"] == "owned" for e in artifacts),
            "cited": sum(e["relation"] == "cited" for e in artifacts),
        },
        "external_links": [x for a in owned for x in record.external(a)],
        "unresolved": sorted({u for a in owned for u in record.unresolved(a)}),
    }


def community_set(record: Record, type_: str | None = None) -> dict:
    """Everything in a record copy, for a community captured whole: every artifact, each with
    the relation `community`, in the shape `goal_graph` gives."""
    names = sorted(record.index)
    artifacts = [record.entry(a, "community") for a in names]
    if type_:
        artifacts = [e for e in artifacts if e["type"] == type_]
    return {
        "goals": None,
        "artifacts": artifacts,
        "counts": {"community": len(artifacts)},
        "external_links": [x for a in names for x in record.external(a)],
        "unresolved": sorted({u for a in names for u in record.unresolved(a)}),
    }


def composite(parts: list[dict], type_: str | None = None) -> dict:
    """A run's input set: the graphs of the goals captured in each community, or the whole of a
    community captured whole, as one set (GOAL_ISOLATION.md, "The run's data").

    Each part is one captured community: `{"key": "<host>/<community>", "community",
    "user_context", "goals_scope", "record": Record, "goals": [names] or None}`, `None` meaning
    the whole community; one part per key. Every artifact is tagged with its part's `key` and
    `community`, so the same name in two communities stays two artifacts. A link into another
    community is `in_set` where that community is a part and the artifact it names is in the set;
    the rest are outside the set and not read."""
    keys = [p["key"] for p in parts]
    if len(set(keys)) != len(keys):
        raise ValueError(f"one part per community, and these repeat: {keys}")
    sets = [
        (
            p,
            community_set(p["record"], type_)
            if p["goals"] is None
            else goal_graph(p["record"], p["goals"], type_),
        )
        for p in parts
    ]
    artifacts, external, unresolved = [], [], []
    for p, g in sets:
        tag = {"key": p["key"], "community": p["community"]}
        artifacts += [{**e, **tag} for e in g["artifacts"]]
        external += [{**x, "key": p["key"]} for x in g["external_links"]]
        if g["unresolved"]:
            unresolved.append({"key": p["key"], "addresses": g["unresolved"]})
    held = {(a["community"].lower(), a["name"]) for a in artifacts}
    for x in external:
        x["in_set"] = (x["community"].lower(), x["artifact"]) in held
    counts: dict = {}
    for a in artifacts:
        counts[a["relation"]] = counts.get(a["relation"], 0) + 1
    return {
        "parts": [
            {k: p[k] for k in ("key", "community", "user_context", "goals_scope")}
            | {"goals": g["goals"]}
            for p, g in sets
        ],
        "artifacts": artifacts,
        "counts": counts,
        "external_links": external,
        "unresolved": unresolved,
    }


def cmd_graph(
    record: Record, goals: list[str], type_: str | None, all_versions: bool = False
) -> int:
    for goal in goals:
        if (problem := require_goal(record, goal)) is not None:
            return fail(problem)
    print(json.dumps(goal_graph(record, goals, type_, all_versions)))
    return 0


def cmd_provenance(record: Record, artifact: str) -> int:
    if artifact not in record.index:
        return fail(f"no artifact named {artifact} in this record copy")
    steps, seen, frontier = [], {artifact}, [(artifact, 0)]
    while frontier:
        name, depth = frontier.pop(0)
        for link in record.links.get(name, []):
            if link["rel"] in PRODUCING and link["target"] not in seen:
                seen.add(link["target"])
                steps.append(
                    {
                        "from": name,
                        "rel": link["rel"],
                        "artifact": link["target"],
                        "type": record.index[link["target"]]["type"],
                        "depth": depth + 1,
                    }
                )
                frontier.append((link["target"], depth + 1))
    print(json.dumps({"artifact": artifact, "provenance": steps}))
    return 0


def one_goal_faults(record: Record, doc: dict, goal: str, owned: list) -> tuple:
    """The one-goal rule on one artifact, in the record or about to be submitted to it, its
    links resolved against the record: its `serves_goals` names versions of `goal` alone, and
    each `supersedes` names an artifact in `owned`. -> (the `serves_goals` fault or None, the
    `supersedes` faults)."""
    header = doc["artifact"]
    name = header["name"]
    links = derived_links(doc, record.index)
    served = [link["target"] for link in links if link["rel"] == "serves_goals"]
    versions = set(record.versions(goal)) if goal in record.index else {goal}
    declared = header.get("serves_goals") or []
    shared = (
        None
        if declared and len(served) == len(declared) and set(served) <= versions
        else {"artifact": name, "serves_goals": header.get("serves_goals")}
    )
    foreign = [
        {"artifact": name, "supersedes": link["target"]}
        for link in links
        if link["rel"] == "supersedes" and link["target"] not in owned
    ]
    return shared, foreign


def cmd_check_goal(record: Record, goal: str) -> int:
    if (problem := require_goal(record, goal)) is not None:
        return fail(problem)
    owned = record.owned(goal)
    shared, foreign = [], []
    for a in owned:
        fault, superseding = one_goal_faults(
            record, record.index[a]["art"], goal, owned
        )
        shared += [fault] if fault else []
        foreign += superseding
    print(
        json.dumps(
            {
                "goal": goal,
                "owned": len(owned),
                "ok": not shared and not foreign,
                "serves_other_goals_too": shared,
                "supersedes_another_goals_artifact": foreign,
            }
        )
    )
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["goals", "graph", "provenance", "check-goal"])
    ap.add_argument(
        "--record",
        default="record",
        help="the record copy to read (default: the session's record/)",
    )
    ap.add_argument("--where", action="append", default=[])
    ap.add_argument("--goal", action="append", default=[])
    ap.add_argument("--type", dest="type_")
    ap.add_argument("--artifact")
    ap.add_argument("--versions", action="store_true")
    a = ap.parse_args(argv)
    record_dir = Path(a.record)
    if not record_dir.is_dir():
        return fail(
            f"no record copy at {record_dir}: `/symposium sync` makes the session's copy"
        )
    record = Record(record_dir)
    if a.command == "goals":
        return cmd_goals(record, a.where, a.versions)
    if a.command == "graph":
        if not a.goal:
            return fail("graph takes --goal <name>, once for each goal")
        return cmd_graph(record, a.goal, a.type_, a.versions)
    if a.command == "provenance":
        if not a.artifact:
            return fail("provenance takes --artifact <name>")
        return cmd_provenance(record, a.artifact)
    if len(a.goal) != 1:
        return fail("check-goal takes one --goal <name>")
    return cmd_check_goal(record, a.goal[0])


if __name__ == "__main__":
    sys.exit(main())
