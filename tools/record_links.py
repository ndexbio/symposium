"""The links between artifacts in a record, read from the addresses each artifact holds.

One place resolves them, for every tool that walks a record: the record browser draws them, and
the goal commands (`goals.py`) build a goal's graph from them. A link comes from an address an
artifact holds and resolves against the record (N4), never from what an artifact is called.
"""

from __future__ import annotations

import json
import pathlib

from validate import CITATION_RE, parse_address  # noqa: E402


def load_record(record_dir):
    """Every canonical artifact in a directory, oldest first.

    Filters on STRUCTURE, not on filename: a mirror also holds manifest.json and
    dotfiles, and `Path.glob('*.json')` matches those too. Globbing blindly crashed a
    member agent's session during a live test.
    """
    arts = []
    for path in sorted(pathlib.Path(record_dir).glob("*.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            # Same reasoning as validate_record.load: a dotfile here is state or a saved
            # layout, never an Artifact, and a hand-edited one must not break the build.
            if path.name.startswith("."):
                continue
            raise SystemExit(f"ERROR: {path} is not valid JSON: {exc}") from exc
        if (
            isinstance(doc, dict)
            and isinstance(doc.get("artifact"), dict)
            and doc["artifact"].get("name")
            and doc["artifact"].get("type")
        ):
            arts.append(doc)
    arts.sort(key=lambda a: (a["artifact"].get("created") or "", a["artifact"]["name"]))
    return arts


def cited_addresses(doc):
    """Addresses cited in prose, in the profile's markdown-link form (CANONICAL.md 3.1).

    Bare `@name` in prose is deliberately NOT collected: the validator reports it as a
    REVIEW because it cannot be told apart from an email address, and a browser that
    guessed would be asserting something the gate refused to assert.
    """
    out = []
    h = doc["artifact"]
    scopes = [h] + [o for o in doc.get("objects", [])]
    for d in scopes:
        for k, v in d.items():
            if not isinstance(v, str) or k in (
                "citation",
                "published_by",
                "produced_by",
                "extracted_from",
            ):
                continue
            for m in CITATION_RE.finditer(v):
                out.append(m.group(1) or m.group(2))
    return out


# --------------------------------------------------------------------------- #
# Derived links: what each artifact points at, and the reverse, who points at it
# --------------------------------------------------------------------------- #

#: Header properties whose value is an address (or a list of them) that names another
#: artifact. The overview draws all of these but `serves_goals`: a goal is named by most of a
#: round, and drawn it would bury the evidence the way `cites` did. The reverse index and the
#: Rounds page read it.
_LINK_ONE = ("produced_by", "extracted_from")
_LINK_MANY = (
    "inputs",
    "used_models",
    "outputs",
    "supersedes",
    "recipients",
    "serves_goals",
)


def derived_links(doc, index):
    """Every link from one artifact to another. -> [{source, target, rel, address, ...}]

    Each comes from an address the artifact holds and resolves against the record (N4), never
    from what an artifact is called: a header property above, a Ground's `citation`, or a
    markdown link in prose. A Ground's link carries `ground` (its name) and `test` (whether it
    has a `criterion`); `rel` is `testimony` when it lands on another Argument's Assertion,
    else `grounded_by`. One per address held, so a table cited by three Grounds is three, and
    the overview counts them as it always has."""
    h = doc["artifact"]
    src = h["name"]
    out = []

    def add(addr, rel, **extra):
        p = parse_address(addr) if isinstance(addr, str) else None
        if p and p["root"] in index and p["root"] != src:
            out.append(
                {
                    "source": src,
                    "target": p["root"],
                    "rel": rel,
                    "address": addr,
                    **extra,
                }
            )

    for k in _LINK_ONE:
        add(h.get(k), k)
    for k in _LINK_MANY:
        v = h.get(k)
        for x in v if isinstance(v, list) else [v] if v else []:
            add(x, k)
    for o in doc.get("objects", []):
        if o.get("type") != "Ground":
            continue
        addr = o.get("citation", "")
        p = parse_address(addr)
        tgt = index.get(p["root"]) if p else None
        testimony = bool(
            tgt
            and p["segs"]
            and (tgt["objects"].get(p["segs"][0], {}) or {}).get("type") == "Assertion"
        )
        add(
            addr,
            "testimony" if testimony else "grounded_by",
            ground=o.get("name", ""),
            test=bool(o.get("criterion")),
        )
    for addr in cited_addresses(doc):
        add(addr, "cites")
    return out
