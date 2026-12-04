"""Research goals in a record: their versions, their withdrawal, and the current ones.

Shared by the goal commands (`tools/goals.py`) and the data server, which answers a community's
current research goals from it (`POST /v1/memberships`). Standard library only.

**Versions.** An artifact's versions are the artifacts of its own type linked to it by
`supersedes`, forwards and backwards; a supersession across types makes no version. Its latest
version is the one no other version supersedes; where versions branch, the most recently created
latest version stands for the item. A goal is **withdrawn** where its latest version's
`supersedes_rationale` begins `Withdrawn by @<handle>: `, the handle that of a member who has
published in the record (tools/CANONICAL.md).
"""

from __future__ import annotations

import re

from .links import derived_links
from .validate import build_index

#: Header properties a goal listing leaves out: the identity fields it reports on its own.
IDENTITY = ("name", "type", "created")
#: The withdrawal marker: a goal's latest version whose `supersedes_rationale` begins with it.
WITHDRAWN = re.compile(r"^Withdrawn by @([A-Za-z0-9_\-]+): ")


class Goals:
    """The artifacts of a record and their links, each computed once."""

    def __init__(self, artifacts: list):
        self.artifacts = sorted(
            artifacts,
            key=lambda a: (a["artifact"].get("created") or "", a["artifact"]["name"]),
        )
        self.index = build_index(self.artifacts)
        self.links = {
            a["artifact"]["name"]: derived_links(a, self.index) for a in self.artifacts
        }
        self.superseded_by: dict = {}
        #: supersession between artifacts of one type, both ways: the edges of their versions
        self.version_edges: dict = {}
        for source, links in self.links.items():
            for link in links:
                if link["rel"] == "supersedes":
                    self.superseded_by.setdefault(link["target"], []).append(source)
                    t = link["target"]
                    if (
                        t in self.index
                        and self.index[t]["type"] == self.index[source]["type"]
                    ):
                        self.version_edges.setdefault(source, set()).add(t)
                        self.version_edges.setdefault(t, set()).add(source)
        self.members = {
            str(a["artifact"].get("published_by", "")).lstrip("@")
            for a in self.artifacts
            if a["artifact"].get("published_by")
        }

    def header(self, name: str) -> dict:
        return self.index[name]["header"]

    def versions(self, name: str) -> list:
        """Every version of an artifact, itself included, oldest first."""
        seen, todo = {name}, [name]
        while todo:
            for other in self.version_edges.get(todo.pop(), ()):
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
        return sorted(seen, key=lambda n: (str(self.header(n).get("created") or ""), n))

    def latest(self, name: str) -> str:
        """The latest version of an artifact; where versions branch, the most recently created."""
        vs = self.versions(name)
        tips = [
            v for v in vs if not any(s in vs for s in self.superseded_by.get(v, []))
        ]
        return (tips or vs)[-1]

    def withdrawal(self, goal: str):
        """The withdrawal a goal's latest version carries: {version, by, reason}, or None."""
        head = self.latest(goal)
        rationale = str(self.header(head).get("supersedes_rationale") or "")
        m = WITHDRAWN.match(rationale)
        if not m or m.group(1) not in self.members:
            return None
        return {"version": head, "by": m.group(1), "reason": rationale[m.end() :]}

    def groups(self) -> list:
        """Each research goal once, as its versions, in the order its first version was published."""
        groups, placed = [], set()
        for a in self.artifacts:
            name = a["artifact"]["name"]
            if a["artifact"].get("type") != "ResearchGoal" or name in placed:
                continue
            versions = self.versions(name)
            placed.update(versions)
            groups.append(versions)
        groups.sort(
            key=lambda vs: (str(self.header(vs[0]).get("created") or ""), vs[0])
        )
        return groups

    def current(self, where=()) -> list:
        """The current research goals: each by its latest version, withdrawn ones left out, those
        whose latest version carries every `where` property (a dict, or (property, value) pairs)
        with that value. -> [{name, created, current, versions, properties}]"""
        wanted = list(where.items() if isinstance(where, dict) else where)
        out = []
        for versions in self.groups():
            head = self.latest(versions[0])
            h = self.header(head)
            if self.withdrawal(head) is not None:
                continue
            if not all(str(h.get(k, "")) == v for k, v in wanted):
                continue
            out.append(
                {
                    "name": head,
                    "created": h.get("created"),
                    "current": True,
                    "versions": versions,
                    "properties": {k: x for k, x in h.items() if k not in IDENTITY},
                }
            )
        return out


def current_goals(artifacts: list, where=()) -> list:
    """The current research goals among a record's artifacts (see `Goals.current`)."""
    return Goals(artifacts).current(where)
