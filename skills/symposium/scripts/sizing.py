"""Sizing what a run publishes, as reference/SIZING.md sets out: each property of an artifact is
classed by the skill's size-classes file (reference/size_classes.schema.json); a part over its
limit is stored as a file in the community's `files` collection and cited from a
`<part>_download` Content, and the artifact is rewritten as its thin form.

`publishing publish` calls `size` before it submits, where `publishing.json` names a size-classes
file; `publishing size` calls it to look, storing nothing.

The limits are these constants. A size-classes file may lower or raise them under `limits`, never
above EMBED_REVIEW, which Symposium's validator defines (tools/symposium_rules/validate.py).

Standard library only, Python 3.9+.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from goal_chooser import faults, load_schema

#: a narrative body (`text`) over this many bytes moves to a file; its summary file is held to it
NARRATIVE_LIMIT = 3 * 1024
#: a table over this many bytes moves to a file; any other property over it is refused
PART_LIMIT = 16 * 1024
LIMITS = {"NARRATIVE_LIMIT": NARRATIVE_LIMIT, "PART_LIMIT": PART_LIMIT}

SCHEMA = "size_classes.schema.json"
COLLECTION = "files"
#: a `location` that is a file version held on the data server
CITATION = "symposium-data:"
CLASSES = ("narrative", "table", "cited", "other")
#: header properties (CANONICAL.md, the header) never move; `text` moves under a narrative rule
HEADER = {
    "name",
    "type",
    "created",
    "published_by",
    "specification_version",
    "title",
    "description",
    "supersedes",
    "supersedes_rationale",
    "authors",
    "import_method",
    "produced_by",
    "groundable",
    "serves_goals",
    "inputs",
    "used_models",
    "recipients",
    "extracted_from",
    "extraction_method",
}
EXTENSION = {"narrative": "md", "table": "csv"}
#: the one property a narrative rule may name: the body, which the summary file stands in for
NARRATIVE_PROPERTY = "text"
SUMMARY_SUFFIX = ".summary.md"
VERSION = re.compile(r"_v\d+$")
#: an image embedded as encoded text: a data URI, or a long unbroken run of base64
IMAGE = re.compile(r"data:[\w.+-]+/[\w.+-]+;base64,|[A-Za-z0-9+/]{2000,}={0,2}")


class Refused(Exception):
    """A refusal: its `report` is printed as the refusal's JSON."""

    def __init__(self, error: str, **more):
        super().__init__(error)
        self.report = {"error": error, **more}


def nbytes(value) -> int:
    return len(value.encode("utf-8")) if isinstance(value, str) else 0


# ── the size-classes file ───────────────────────────────────────────────────────────────
def load(path, embed_review: int, reference: Path) -> dict:
    """The size-classes file at `path`, checked against the schema, with `limits` resolved: each
    to {"value": n, "source": "file" | "default"}."""
    try:
        doc = json.loads(Path(path).expanduser().read_text())
    except (OSError, ValueError) as e:
        raise Refused(
            f"the size-classes file {path} is not readable as JSON ({e})"
        ) from e
    found = faults(doc, load_schema(reference, SCHEMA))
    if found:
        raise Refused(
            f"the size-classes file {path} breaks {SCHEMA}", schema_faults=found
        )
    wrong = [
        f"topic {r['topic']!r}, property {r['property']!r}"
        for r in doc["rules"]
        if r["class"] == "narrative" and r["property"] != NARRATIVE_PROPERTY
    ]
    if wrong:
        raise Refused(
            f"the size-classes file {path} has a narrative rule on a property other than "
            f"`{NARRATIVE_PROPERTY}` ({'; '.join(wrong)}): only the body `text` is narrative "
            "(SIZING.md, Classes and limits)"
        )
    given = doc.get("limits", {})
    over = sorted(k for k, v in given.items() if v > embed_review)
    if over:
        raise Refused(
            f"the size-classes file {path} sets {', '.join(over)} over EMBED_REVIEW "
            f"({embed_review} bytes), Symposium's own limit"
        )
    limits = {
        k: {"value": given[k], "source": "file"}
        if k in given
        else {"value": v, "source": "default"}
        for k, v in LIMITS.items()
    }
    return {**doc, "limits": limits}


def topic(name: str, short: str) -> str:
    """The topic: the artifact name with `<account>_<role>_<short>_` and `_v<N>` taken off."""
    padded = f"_{name}"
    at = padded.find(f"_{short}_")
    if at < 0:
        raise Refused(f"the artifact name {name} does not carry the short name {short}")
    return VERSION.sub("", padded[at + len(short) + 2 :])


def matches(pattern: str, value: str) -> bool:
    if pattern == "*":
        return True
    if pattern.endswith("_*"):
        return value.startswith(pattern[:-1])
    return pattern == value


def classify(rules: list, top: str, prop: str):
    """The class of `prop` on an artifact of topic `top`: the first rule matching both, or None
    where no rule matches the topic at all."""
    for rule in rules:
        if matches(rule["topic"], top) and matches(rule["property"], prop):
            return rule["class"]
    return None


# ── one artifact ─────────────────────────────────────────────────────────────────────────
def content(doc: dict, name: str):
    return next((o for o in doc.get("objects", []) if o.get("name") == name), None)


def table_shape(text: str) -> tuple:
    rows = list(csv.reader(io.StringIO(text)))
    header = rows[0] if rows else []
    return len(rows) - 1 if rows else 0, header


def measure(doc: dict) -> int:
    """The whole artifact's size, as Symposium's validator measures it (`embedded_size`)."""
    return len(json.dumps(doc))


def summary_path(artifact_file) -> Path:
    """The summary file of an artifact file: beside it, `.json` replaced by `.summary.md`."""
    path = Path(artifact_file)
    return path.with_name(path.name[: -len(".json")] + SUMMARY_SUFFIX)


def read_summary(doc: dict, top: str, rules: list, artifact_file, narrative: dict):
    """The summary file's text where the artifact's `text` is narrative (SIZING.md, The
    summary), else None. Refused where it is needed and missing, blank, over NARRATIVE_LIMIT or
    holding an image, or where the artifact file is not `*.json`."""
    header = doc.get("artifact", {})
    body = header.get(NARRATIVE_PROPERTY)
    if (
        not isinstance(body, str)
        or classify(rules, top, NARRATIVE_PROPERTY) != "narrative"
    ):
        return None
    name = header.get("name", "")
    if artifact_file is None or not str(artifact_file).endswith(".json"):
        raise Refused(
            f"{name}: its `text` is narrative, so its summary is read from the file beside "
            f"the artifact file, `<name>{SUMMARY_SUFFIX}`; the artifact file must end in "
            f"`.json` (given: {artifact_file})"
        )
    path = summary_path(Path(artifact_file).expanduser())
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise Refused(
            f"{name}: its `text` is narrative, so it needs its summary file {path} "
            "(SIZING.md, The summary)",
            summary_file=str(path),
        ) from e
    if not text.strip():
        raise Refused(
            f"{name}: its summary file {path} is blank", summary_file=str(path)
        )
    if nbytes(text) > narrative["value"]:
        raise Refused(
            f"{name}: its summary file {path} is {nbytes(text)} bytes, over NARRATIVE_LIMIT "
            f"({narrative['value']}, {narrative['source']})",
            summary_file=str(path),
            limit="NARRATIVE_LIMIT",
            limit_value=narrative["value"],
            limit_source=narrative["source"],
        )
    if IMAGE.search(text):
        raise Refused(
            f"{name}: its summary file {path} embeds an image as encoded text",
            summary_file=str(path),
        )
    return text


def plan(
    doc: dict, classes: dict, short: str, embed_review: int, artifact_file=None
) -> dict:
    """What sizing does to `doc`, deciding without changing it: {"topic", "moves": [{part,
    class, bytes, limit, limit_source}], "summary": the summary file's text where `text` is
    narrative, else None}. Refuses what the rules refuse. Nothing but the moved parts changes:
    `text`, where it moves, takes the summary file's text."""
    header = doc.get("artifact", {})
    name = header.get("name", "")
    top = topic(name, short)
    rules, limits = classes["rules"], classes["limits"]
    if not any(matches(r["topic"], top) for r in rules):
        raise Refused(
            f"{name}: no rule in the size-classes file matches its topic `{top}`; every "
            "topic a skill publishes is declared there"
        )
    narrative = limits["NARRATIVE_LIMIT"]
    part = limits["PART_LIMIT"]
    moves, cited = [], False
    summary = read_summary(doc, top, rules, artifact_file, narrative)
    for prop, value in header.items():
        if not isinstance(value, str):
            continue
        if IMAGE.search(value):
            raise Refused(
                f"{name}: `{prop}` embeds an image as encoded text; a figure is a file, "
                "cited from a download Content beside the table it plots (SIZING.md)"
            )
        kind = classify(rules, top, prop) or "other"
        if prop in HEADER:  # `text` is not in HEADER: a narrative rule moves it
            kind = "other"
        if kind == "table" and content(doc, f"{prop}_csv") is None:
            kind = "other"
        size = nbytes(value)
        if kind == "cited":
            cited = True
            continue
        limit = narrative if kind == "narrative" else part
        if size <= limit["value"]:
            continue
        if kind == "other":
            raise Refused(
                f"{name}: `{prop}` is {size} bytes, over PART_LIMIT "
                f"({part['value']}, {part['source']}); it does not move to a file: shorten it",
                limit="PART_LIMIT",
                limit_value=part["value"],
                limit_source=part["source"],
            )
        moves.append(
            {
                "part": prop,
                "class": kind,
                "bytes": size,
                "limit": "NARRATIVE_LIMIT" if kind == "narrative" else "PART_LIMIT",
                "limit_value": limit["value"],
                "limit_source": limit["source"],
            }
        )
    if cited:
        after = thin(doc, moves, summary, {})
        total = measure(after)
        if total > embed_review:
            raise Refused(
                f"{name}: it is {total} bytes, over EMBED_REVIEW ({embed_review}), and the "
                "content a Ground cites never moves: narrow to the rows or passages the "
                "claims turn on",
                limit="EMBED_REVIEW",
                limit_value=embed_review,
                limit_source="default",
            )
    return {"topic": top, "moves": moves, "summary": summary}


def link_faults(doc: dict, record: list, members: set, validate) -> list:
    """The FAIL findings Symposium's validator gives `doc` as built, before anything moves, so
    the links in a body about to become a file are checked while the gate can still see them.
    Size findings are left out: sizing is what answers them."""
    return [
        f
        for f in validate(doc, record, members)
        if f["level"] == "FAIL" and f.get("check") != "SIZE"
    ]


def file_name(artifact: str, move: dict) -> str:
    return f"{artifact}.{move['part']}_download.{EXTENSION[move['class']]}"


def stored_name(artifact: str, content: str) -> str:
    """The name a file an artifact cites is stored under, before its extension (SIZING.md,
    "Files")."""
    return f"{artifact}.{content}"


def name_fault(artifact: str, content: str, stat: dict, community: str):
    """Why the file `stat` describes may not be cited from `content` of `artifact`, or None. A
    file in this community's `files` collection is stored under `<artifact>.<content>`, with or
    without an extension (SIZING.md, "Files"); a file anywhere else is not judged here."""
    if stat.get("community") != community or stat.get("collection") != COLLECTION:
        return None
    required = stored_name(artifact, content)
    name = str(stat.get("name") or "")
    if name == required or name.startswith(f"{required}."):
        return None
    return (
        f"{artifact}: `{content}` cites `{name}`, a file stored for another artifact or "
        f"Content; store this artifact's own file as `{required}.<extension>` and cite it "
        '(SIZING.md, "Files")'
    )


def thin(doc: dict, moves: list, summary, stored: dict) -> dict:
    """`doc` rewritten as its thin form: each moved part replaced by its `<part>_download`
    Content, whose location and sha256 `stored[part]` gives (left out where it has none); a
    moved `text` replaced by `summary`, the summary file's text. Nothing else changes."""
    header = dict(doc["artifact"])
    objects = [dict(o) for o in doc.get("objects", [])]
    non_groundable = header.get("groundable") is False or header.get("type") in (
        "Analysis",
        "NonGroundable",
        "Message",
        "ResearchGoal",
    )
    for move in moves:
        prop = move["part"]
        value = header.pop(prop)
        if move["class"] == "table":
            old = content({"objects": objects}, f"{prop}_csv") or {}
            objects = [o for o in objects if o.get("name") != f"{prop}_csv"]
            rows, cols = table_shape(value)
            description = (
                f"The table `{prop}`, held as a file: {rows} rows and {len(cols)} columns "
                f"({', '.join(cols)}). {old.get('description', '')}"
            ).strip()
            addressing = (
                f"{old.get('addressing_method', 'row=<first column>&col=<column name>')} "
                "In the file; line 1 is the header."
            )
            groundable = bool(old.get("groundable", False)) and not non_groundable
        else:
            description = (
                f"The full `{prop}` of this artifact, in Markdown, held as a file."
            )
            addressing = "The whole file. No finer reference is defined."
            groundable = False
        entry = {
            "name": f"{prop}_download",
            "type": "Content",
            "groundable": groundable,
            "description": description,
            "addressing_method": addressing,
        }
        if prop in stored:
            entry.update(
                location=stored[prop]["citation"],
                sha256=stored[prop]["sha256"],
                access_method=(
                    f"A file in this community's `{COLLECTION}` collection on the data "
                    f"server. `/symposium data get {stored[prop]['citation']} --out "
                    f"{stored[prop]['name']}` downloads it, checked against its digest."
                ),
            )
        objects.append(entry)
        if move["class"] == "narrative":
            header[NARRATIVE_PROPERTY] = summary
    return {**doc, "artifact": header, "objects": objects}


def size(
    doc: dict,
    classes: dict,
    short: str,
    embed_review: int,
    run_folder: Path,
    lookup,
    store,
    metadata: dict,
    artifact_file=None,
) -> tuple:
    """Size `doc` and store each moved part -> (the thin artifact, the `moved` list).

    `lookup(name)` returns the stored file's stat, or None; `store(path, name, metadata)`
    stores a file in `files` and returns its stat (`citation`, `sha256`). A name already stored
    with the same content is reused; with other content it is refused: a change is a new
    `_v<N>`. `artifact_file` is the file the artifact was read from: its summary file lies
    beside it."""
    decided = plan(doc, classes, short, embed_review, artifact_file)
    artifact = doc["artifact"]["name"]
    upload = Path(run_folder) / "upload"
    stored, moved = {}, []
    for move in decided["moves"]:
        name = file_name(artifact, move)
        body = doc["artifact"][move["part"]].encode("utf-8")
        digest = hashlib.sha256(body).hexdigest()
        upload.mkdir(parents=True, exist_ok=True)
        path = upload / name
        path.write_bytes(body)
        found = lookup(name)
        if found is not None:
            if found.get("sha256") != digest:
                raise Refused(
                    f"{artifact}: `{name}` is already stored with other content; a changed "
                    f"artifact is a new `_v<N>`",
                    stored=found.get("citation"),
                )
            stat = found
        else:
            stat = store(
                path,
                name,
                {
                    **metadata,
                    "artifact": artifact,
                    "content": f"{move['part']}_download",
                },
            )
            if stat.get("sha256") != digest:
                raise Refused(
                    f"{artifact}: the data server stored `{name}` with sha256 "
                    f"{stat.get('sha256')}, not {digest}"
                )
        stored[move["part"]] = {**stat, "name": name}
        moved.append(
            {
                "part": move["part"],
                "file": name,
                "citation": stat["citation"],
                "bytes": move["bytes"],
                "limit": move["limit"],
                "limit_value": move["limit_value"],
                "limit_source": move["limit_source"],
            }
        )
    return thin(doc, decided["moves"], decided["summary"], stored), moved
