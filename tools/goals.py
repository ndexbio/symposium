"""Goals and their graphs, read from a copy of the record.

    goals.py goals      [--record <dir>] [--where <property>=<value> ...]
    goals.py graph      [--record <dir>] --goal <name> [--goal <name> ...] [--type <type>]
    goals.py provenance [--record <dir>] --artifact <name>
    goals.py check-goal [--record <dir>] --goal <name>

`/symposium goals`, `graph`, `provenance` and `check-goal` run this in a community's session,
where the record copy is `record/`; `--record` names another. Each prints one JSON object.
Nothing is written. skills/symposium/reference/GOAL_GRAPH.md documents the commands and the
definition of a goal's graph that `graph` computes:

- **Owned artifacts:** every artifact whose `serves_goals` names the goal.
- **Cited artifacts:** every artifact an owned artifact cites in its `inputs`, `produced_by`,
  `used_models` or `extracted_from`, or in the citation of one of its Grounds. A cited artifact
  still belongs to the goals its own `serves_goals` names.
- **Nothing else.** An artifact that only a cited artifact cites is not in the graph.

Links are resolved by `record_links.derived_links`, the resolver the record browser draws with:
from addresses an artifact holds, never from names.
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
from validate import build_index, parse_address  # noqa: E402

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
#: Header properties a goal listing leaves out: the identity fields it reports on its own.
IDENTITY = ("name", "type", "created")


class Record:
    """A record copy and its links, each computed once."""

    def __init__(self, record_dir: Path):
        self.artifacts = load_record(record_dir)
        self.index = build_index(self.artifacts)
        self.links = {
            a["artifact"]["name"]: derived_links(a, self.index) for a in self.artifacts
        }
        self.superseded_by: dict[str, list[str]] = {}
        for source, links in self.links.items():
            for link in links:
                if link["rel"] == "supersedes":
                    self.superseded_by.setdefault(link["target"], []).append(source)

    def header(self, name: str) -> dict:
        return self.index[name]["header"]

    def goals_served(self, name: str) -> list[str]:
        """The goals an artifact's `serves_goals` names, as resolved against the record."""
        return [
            link["target"]
            for link in self.links.get(name, [])
            if link["rel"] == "serves_goals"
        ]

    def owned(self, goal: str) -> list[str]:
        return [a for a in self.links if goal in self.goals_served(a)]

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


def cmd_goals(record: Record, where: list[str]) -> int:
    wanted = []
    for clause in where:
        key, sep, value = clause.partition("=")
        if not sep or not key:
            return fail(f"--where takes <property>=<value>, not {clause!r}")
        wanted.append((key, value))
    goals = []
    for a in record.artifacts:
        h = a["artifact"]
        if h.get("type") != "ResearchGoal":
            continue
        if any(str(h.get(k, "")) != v for k, v in wanted):
            continue
        goals.append(
            {
                "name": h["name"],
                "created": h.get("created"),
                "current": h["name"] not in record.superseded_by,
                "properties": {k: v for k, v in h.items() if k not in IDENTITY},
            }
        )
    print(json.dumps({"goals": goals, "count": len(goals)}))
    return 0


def cmd_graph(record: Record, goals: list[str], type_: str | None) -> int:
    for goal in goals:
        if (problem := require_goal(record, goal)) is not None:
            return fail(problem)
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
                and t not in goals
                and t not in cited
            ):
                cited.append(t)
    artifacts = [record.entry(g, "goal") for g in goals]
    artifacts += [record.entry(a, "owned") for a in owned]
    artifacts += [record.entry(a, "cited") for a in cited]
    if type_:
        artifacts = [
            e for e in artifacts if e["type"] == type_ or e["relation"] == "goal"
        ]
    unresolved = sorted({u for a in owned for u in record.unresolved(a)})
    external = [x for a in owned for x in record.external(a)]
    print(
        json.dumps(
            {
                "goals": goals,
                "artifacts": artifacts,
                "counts": {
                    "owned": sum(e["relation"] == "owned" for e in artifacts),
                    "cited": sum(e["relation"] == "cited" for e in artifacts),
                },
                "external_links": external,
                "unresolved": unresolved,
            }
        )
    )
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
    links resolved against the record: its `serves_goals` names `goal` alone, and each
    `supersedes` names an artifact in `owned`. -> (the `serves_goals` fault or None, the
    `supersedes` faults)."""
    header = doc["artifact"]
    name = header["name"]
    links = derived_links(doc, record.index)
    served = [link["target"] for link in links if link["rel"] == "serves_goals"]
    shared = (
        None
        if len(header.get("serves_goals") or []) == 1 and served == [goal]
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
        fault, superseding = one_goal_faults(record, record.index[a]["art"], goal, owned)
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
    a = ap.parse_args(argv)
    record_dir = Path(a.record)
    if not record_dir.is_dir():
        return fail(
            f"no record copy at {record_dir}: `/symposium sync` makes the session's copy"
        )
    record = Record(record_dir)
    if a.command == "goals":
        return cmd_goals(record, a.where)
    if a.command == "graph":
        if not a.goal:
            return fail("graph takes --goal <name>, once for each goal")
        return cmd_graph(record, a.goal, a.type_)
    if a.command == "provenance":
        if not a.artifact:
            return fail("provenance takes --artifact <name>")
        return cmd_provenance(record, a.artifact)
    if len(a.goal) != 1:
        return fail("check-goal takes one --goal <name>")
    return cmd_check_goal(record, a.goal[0])


if __name__ == "__main__":
    sys.exit(main())
