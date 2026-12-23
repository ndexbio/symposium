#!/usr/bin/env python3
"""`/symposium clone`: copy one research goal, every artifact in its graph and every data file
they cite, from a community on one Symposium Data server to a community on the same server or
another, through the destination's gate (reference/CLONE.md).

A copy is its source, published again: the same name and the same `published_by`, submitted
by that same member on the destination. Cloning again brings the destination up to date by
standard supersession: an unchanged copy is skipped, and a changed one is superseded by its
next version. Running the clone is also its verification: it ends with a second plan, which
must be all skips, and checks every cited file by sha256.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
MAIN = SKILL / "scripts" / "main.py"
# Installed from the bundle, the toolchain sits inside the skill; in a checkout it is the
# repository itself.
TOOLCHAIN = SKILL / "toolchain" if (SKILL / "toolchain").is_dir() else SKILL.parents[1]
sys.path.insert(0, str(TOOLCHAIN / "tools"))
from goal_chooser import key_report  # noqa: E402
from runs import KEY_UNUSABLE  # noqa: E402
from symposium_rules import links as rules_links  # noqa: E402
from symposium_rules.validate import parse_address, passed, validate  # noqa: E402

#: seconds between two looks for the gate's decision
POLL = float(os.environ.get("SYMPOSIUM_POLL") or 5)

EPILOG = """\
the source and the destination, one of two forms:
  --run <run folder>   the folder of a run whose goal chooser captured both: the call sites
                       symposium.clone.source (one community, one goal) and
                       symposium.clone.destination (one community). The clone reads each
                       response with `/symposium goal-chooser response --run-dir`, and takes
                       each side's server from the session its response names.
  --from with --destination
                       typed in full: <server>:<community>:<goal> and <server>:<community>.
  A goal is never cloned into the community it is in.

steps, in this order (reference/CLONE.md):
  1. check the members and the references; nothing is published
       /symposium clone --check-links --run <run folder>  > <run folder>/clone-links.csv
     or, typed in full:
       /symposium clone --check-links \\
           --from http://127.0.0.1:8790:ibd_library_demo:<goal name> \\
           --destination https://symposium.ndexbio.org:shawn_test  > clone-links.csv
  2. plan: each action (skip, create, supersede) and any conflict; nothing is published
       /symposium clone --plan --run <run folder> [--rewrite-url <run folder>/clone-links.csv]
  3. clone: publish each action through the destination's gate, then verify
       /symposium clone --run <run folder> [--rewrite-url <run folder>/clone-links.csv]

members:
  A copy keeps its source's name and `published_by`, and is submitted by that same member on
  the destination. A handle is a community user or a server-level user, on each data server,
  for good. Every member of the source the graph names (`published_by`, `authors`,
  `recipients`, and `@<handle>` anywhere) must be one the destination's gate resolves: a user
  of the destination community (removed ones included; an invite becomes a user when it is
  set up) or a server-level user. Each publisher must be a community user there who is not
  removed and holds `community-member`, with a session for the destination community on this
  machine. Every mode checks this first and stops with one row per handle that falls short:
  what it is in the source, where it is named, and what it needs. An invite gives an absent
  publisher `community-member:*` and any other absent member `community-observer:`. A
  publisher who is retired, or a server-level user, on the destination cannot be put in
  place: the goal cannot be cloned there.
  A `members:` line on stderr names each handle that is a community user on one side and a
  server-level user on the other: confirm that it is the same person.

references:
  Every `@name` address names an artifact within its own community, so the addresses inside
  the graph resolve on the destination as they do in the source. The clone rewrites what ties
  an artifact to its server: a download's file citation, an artifact URL naming the source
  server, and an address outside the graph. Everything else is copied as written, a
  community named in text included. --check-links prints, as CSV
  with the header `original_url,proposed_url`, the references it cannot rewrite by itself,
  with a note for each on stderr; stderr also lists each automatic rewrite. Confirm or
  correct the rows and pass the file with --rewrite-url. A header-only CSV needs no
  --rewrite-url.

how the destination is brought up to date:
  Each source lineage (a first version and each version that supersedes only the one before)
  is matched with the destination artifact of the same name and its `supersedes` chain. A
  destination version equals a source version when they match, leaving out `name`,
  `created`, `supersedes`, `supersedes_rationale` and each download's citation, with
  addresses compared by the first version of the lineage they name. The head is skipped when
  it equals the source head; otherwise each later source version is published, superseding
  it. A version takes its source name, or that name's next free `_v<N>` when its lineage
  already holds the name. Conflicts stop the run before its first publish.

before running:
  - a gate must be watching the destination community (`/symposium gate --watch`, run by its
    community admin, a gate-keeper or a server admin); each artifact waits for its decision.

what it prints:
  each action as it is published, then a STATUS block: published, skipped, the second plan
  (all skips when the destination matches the source), and files verified by sha256.

exit codes:
  0  the destination matches the source (--check-links: the CSV was printed; --plan: no
     conflict)
  1  stopped before publishing: a choice the run does not hold or the goal chooser refuses,
     the same community as both source and destination, a missing source session, a handle the destination's gate
     does not resolve, or a publisher it does not decide for or without a session here, a
     reference without a CSV row, a rewrite that does not resolve, or a conflict
  2  stopped while publishing: a rejection, a moved head, or no gate decision in time; or, at
     any step, a session whose key cannot be opened. A rerun resumes
  3  published, and verification found a difference
"""


class Stop(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


# ── the seams: every side effect goes through these ───────────────────────────────────────


def run(
    args: list, ctx: str | None = None, check: bool = True
) -> subprocess.CompletedProcess:
    """One /symposium command, as the session `ctx` names."""
    cmd = [sys.executable, str(MAIN), *map(str, args)]
    if ctx:
        cmd.append(f"--user-context={ctx}")
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode == KEY_UNUSABLE:
        # even unchecked: nothing more can be done as this session
        try:
            answer = json.loads(p.stdout)
        except ValueError:
            answer = p.stdout
        raise Stop(f"{ctx or 'no session'}: {key_report(answer)['error']}", 2)
    if check and p.returncode != 0:
        raise Stop(
            f"`/symposium {' '.join(map(str, args))}` ({ctx or 'no session'}) failed "
            f"(exit {p.returncode}):\n{(p.stdout + p.stderr).strip()[-2000:]}",
            2,
        )
    return p


def clock() -> float:
    return time.monotonic()


def sleep(seconds: float) -> None:
    time.sleep(seconds)


def workdir() -> Path:
    return Path(tempfile.mkdtemp(prefix="clone_goal_"))


def run_json(args: list, ctx: str | None = None, check: bool = True) -> dict:
    p = run(args, ctx, check)
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        raise Stop(
            f"`/symposium {' '.join(map(str, args))}` did not print JSON:\n{p.stdout[-2000:]}",
            2,
        ) from None


def say(*lines: str) -> None:
    for line in lines:
        print(line, flush=True)


def warn(*lines: str) -> None:
    for line in lines:
        print(line, file=sys.stderr, flush=True)


# ── arguments and sessions ────────────────────────────────────────────────────────────────


def norm_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def parse_args(argv):
    ap = argparse.ArgumentParser(
        prog="/symposium clone",
        description=__doc__,
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument(
        "--run",
        metavar="<run folder>",
        help="the run folder whose goal chooser captured the source "
        "(symposium.clone.source) and the destination (symposium.clone.destination); "
        "in place of --from and --destination",
    )
    ap.add_argument(
        "--from",
        dest="source",
        metavar="<server>:<community>:<goal>",
        help="the source data server's URL, its community, and the goal's artifact name "
        "(any version of it), e.g. http://127.0.0.1:8790:ibd_library_demo:<goal name>",
    )
    ap.add_argument(
        "--destination",
        metavar="<server>:<community>",
        help="the destination data server's URL and community, "
        "e.g. https://symposium.ndexbio.org:shawn_test",
    )
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--check-links",
        action="store_true",
        help="check the members, then print as CSV (original_url,proposed_url) the references "
        "the clone cannot rewrite by itself; notes go to stderr. Publishes nothing",
    )
    mode.add_argument(
        "--plan",
        action="store_true",
        help="check the members, then print each action (skip, create, supersede) and any "
        "conflict. Publishes nothing",
    )
    ap.add_argument(
        "--rewrite-url",
        metavar="<csv file>",
        help="the confirmed rewrites, as --check-links prints them (original_url,proposed_url)",
    )
    ap.add_argument(
        "--wait-seconds",
        type=int,
        default=600,
        help="how long to wait for the gate's decision on each artifact (default 600)",
    )
    a = ap.parse_args(argv)
    if a.check_links and a.rewrite_url:
        ap.error(
            "--check-links lists the rewrites; --rewrite-url goes with --plan or a clone"
        )
    a.src_ctx = a.dst_ctx = None
    if a.run:
        if a.source or a.destination:
            ap.error("--run takes the place of --from and --destination")
        a.src_server = a.src_community = a.goal = a.dst_server = a.dst_community = None
        return a
    if not (a.source and a.destination):
        ap.error("give --run <run folder>, or both --from and --destination")
    parts = a.source.rsplit(":", 2)
    if len(parts) != 3 or not all(parts):
        ap.error("--from takes <server>:<community>:<goal>")
    a.src_server, a.src_community, a.goal = parts
    parts = a.destination.rsplit(":", 1)
    if len(parts) != 2 or not all(parts):
        ap.error("--destination takes <server>:<community>")
    a.dst_server, a.dst_community = parts
    return a


def sessions() -> list:
    """Every community session on this machine, with its server and grants."""
    out = []
    for s in run_json(["use"]).get("sessions", []):
        if not s.get("community"):
            continue
        ctx_file = Path(s["directory"]) / ".symposium" / "context.json"
        try:
            ctx = json.loads(ctx_file.read_text())
        except (OSError, ValueError):
            continue
        out.append(
            {
                **s,
                "url": norm_url(ctx.get("data-server-url", "")),
                "grants": ((ctx.get("access") or {}).get("context") or {}).get("grants")
                or {},
            }
        )
    return out


def at(all_s: list, server: str, community: str) -> list:
    """The sessions for one community on one server, a member's before a server-level one."""
    found = [
        s
        for s in all_s
        if s["community"].lower() == community.lower() and s["url"] == norm_url(server)
    ]
    return sorted(found, key=lambda s: (bool(s.get("server_level")), s["handle"]))


#: the goal chooser's call sites for a clone (reference/CLONE.md)
SOURCE_SITE, DESTINATION_SITE = "symposium.clone.source", "symposium.clone.destination"


def read_choice(run_dir: str, call_site: str, goal: bool, all_s: list) -> tuple:
    """One call site's response, read by the goal chooser -> (its community, its goal or
    None, the session its `user_context` names); Stop(1) where the run does not hold one
    choice of what the call site asks."""
    p = run(
        [
            "goal-chooser",
            "response",
            "--skill",
            "symposium",
            "--call-site",
            call_site,
            "--run-dir",
            run_dir,
        ],
        check=False,
    )
    try:
        answer = json.loads(p.stdout)
    except ValueError:
        answer = None
    if p.returncode != 0 or not isinstance(answer, dict):
        detail = (
            json.dumps(answer) if isinstance(answer, dict) else (p.stdout + p.stderr)
        )
        raise Stop(
            f"{call_site}: the goal chooser refuses the response in {run_dir}: "
            f"{detail.strip()[-1500:]}",
            1,
        )
    status = answer.get("status")
    if status == "absent":
        raise Stop(f"{call_site}: no response in {run_dir}; hold its dialog first", 1)
    if status == "cancelled":
        raise Stop(f"{call_site}: the user cancelled the choice", 1)
    found = answer.get("communities") or []
    if len(found) != 1:
        raise Stop(f"{call_site}: {len(found)} communities chosen; it asks for one", 1)
    c = found[0]
    if c.get("new"):
        raise Stop(
            f"{call_site}: community '{c.get('community')}' is to be created; "
            "a clone takes an existing one",
            1,
        )
    name = None
    if goal:
        goals = c.get("goals") or []
        if c.get("goals_scope") != "chosen" or len(goals) != 1:
            raise Stop(f"{call_site}: {len(goals)} goals chosen; it asks for one", 1)
        name = goals[0]["name"]
    held = [s for s in all_s if s["user_context"] == c.get("user_context")]
    if not held:
        raise Stop(
            f"{call_site}: this machine holds no session '{c.get('user_context')}' "
            "(`/symposium use` lists the sessions)",
            1,
        )
    return c["community"], name, held[0]


def resolve_sides(a, all_s) -> None:
    """With --run, the two sides from the goal chooser's responses; in either form, refuse
    one community as both source and destination."""
    if a.run:
        a.src_community, a.goal, a.src_ctx = read_choice(
            a.run, SOURCE_SITE, True, all_s
        )
        a.dst_community, _, a.dst_ctx = read_choice(
            a.run, DESTINATION_SITE, False, all_s
        )
        a.src_server, a.dst_server = a.src_ctx["url"], a.dst_ctx["url"]
    if (
        norm_url(a.src_server) == norm_url(a.dst_server)
        and a.src_community.lower() == a.dst_community.lower()
    ):
        raise Stop(
            "cannot clone the goal into the same community it is in: "
            f"{a.src_community} on {a.src_server}",
            1,
        )


def find_source(a, all_s) -> dict:
    if a.src_ctx is not None:
        return a.src_ctx
    src = [s for s in at(all_s, a.src_server, a.src_community) if "read" in s["grants"]]
    if not src:
        raise Stop(
            f"no session on this machine reads community '{a.src_community}' on "
            f"{a.src_server} (`/symposium use` lists the sessions)",
            1,
        )
    return src[0]


def find_destination(a, all_s, handle: str) -> dict | None:
    """The session of the member `handle` in the destination community, or None."""
    for s in at(all_s, a.dst_server, a.dst_community):
        if s["handle"] == handle and not s.get("server_level"):
            return s
    return None


def find_reader(a, all_s) -> dict:
    """The session the destination's choice names, or any this machine holds for the
    destination community."""
    if a.dst_ctx is not None:
        return a.dst_ctx
    held = at(all_s, a.dst_server, a.dst_community)
    if not held:
        raise Stop(
            f"no session on this machine for community '{a.dst_community}' on "
            f"{a.dst_server}: join it with an invite (`/symposium setup --invite-file …`), "
            "or open one as a server admin (`/symposium use-community`)",
            1,
        )
    return held[0]


def reachable(s: dict, label: str) -> None:
    p = run(["sync"], s["user_context"], check=False)
    if p.returncode != 0:
        raise Stop(
            f"{label} ({s['user_context']} on {s['url']}) is not reachable: `sync` failed:\n"
            f"{(p.stdout + p.stderr).strip()[-1500:]}",
            1,
        )


def record_dir(s: dict) -> Path:
    return Path(s["directory"]) / "record"


def load(s: dict, name: str) -> dict | None:
    f = record_dir(s) / f"{name}.json"
    return json.loads(f.read_text()) if f.exists() else None


def record_names(s: dict) -> set:
    return {p.stem for p in record_dir(s).glob("*.json") if p.stem != "manifest"}


def record_docs(s: dict) -> dict:
    """Every artifact in a session's copy of the record, by name."""
    out = {}
    for p in record_dir(s).glob("*.json"):
        if p.stem == "manifest":
            continue
        doc = json.loads(p.read_text())
        if isinstance(doc.get("artifact"), dict):
            out[doc["artifact"]["name"]] = doc
    return out


# ── members ───────────────────────────────────────────────────────────────────────────────

COMMUNITY_USER, SERVER_USER = "community user", "server-level user"


class Roster:
    """A community's members as the data server states them, each with its home."""

    def __init__(self, answer: dict):
        self.users = {u["handle"]: u for u in answer.get("users", [])}
        self.server = set(answer.get("server_users", []))
        self.handles = set(self.users) | self.server

    def kind(self, handle: str) -> str | None:
        if handle in self.users:
            return COMMUNITY_USER
        return SERVER_USER if handle in self.server else None


def roster(s: dict) -> Roster:
    return Roster(run_json(["users", "list"], s["user_context"]))


def mentions(handles: set) -> re.Pattern:
    """`@<handle>` in any text, for exactly these handles: not after a word character or `@`
    (an email address, SMILES), and not the start of a longer name."""
    if not handles:
        return re.compile(r"(?!)")
    known = "|".join(re.escape(h) for h in sorted(handles, key=len, reverse=True))
    return re.compile(rf"(?<![\w@])@({known})(?!\w|-\w)")


#: the properties whose whole values name members
MEMBER_PROPERTIES = ("published_by", "authors", "recipients")


def collect_member_refs(docs: dict, source: Roster) -> dict:
    """Every member reference the graph holds: each value of `published_by`, `authors` or
    `recipients` that is a source member's handle, and each `@<handle>` anywhere. A source
    member is a user of the source community, removed ones included, or a server-level user.
    -> {handle: {"publisher": bool, "where": [<artifact>.<property>, …]}}"""
    mention = mentions(source.handles)
    refs: dict = {}

    def note(handle: str, where: str, publisher: bool = False):
        entry = refs.setdefault(handle, {"publisher": False, "where": []})
        entry["publisher"] = entry["publisher"] or publisher
        if where not in entry["where"]:
            entry["where"].append(where)

    def walk(value, where: str, member_valued: bool):
        if isinstance(value, str):
            if member_valued and value.lstrip("@") in source.handles:
                note(value.lstrip("@"), where)
            for m in mention.finditer(value):
                note(m.group(1), where)
        elif isinstance(value, list):
            for v in value:
                walk(v, where, member_valued)
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(v, f"{where}.{k}", k in MEMBER_PROPERTIES)

    for name, doc in docs.items():
        h = doc["artifact"]
        publisher = str(h.get("published_by", "")).lstrip("@")
        if publisher:
            note(publisher, f"{name}.published_by", publisher=True)
        for k, v in h.items():
            if k != "published_by":
                walk(v, f"{name}.{k}", k in MEMBER_PROPERTIES)
        for o in doc.get("objects") or []:
            if isinstance(o, dict):
                walk(o, f"{name}.{o.get('name', 'object')}", False)
    for entry in refs.values():
        entry["where"].sort()
    return refs


def member_needs(refs: dict, source: Roster, dest: Roster, dest_sessions: dict) -> list:
    """What the destination lacks for each handle: the rows of the stop table, sorted by
    handle. -> [(handle, what it is in the source, where, need)]"""
    # what joining the destination community settles for a server-level user of the source
    for_good = (
        "; this makes the handle a community user there for good. Where this person will "
        "administer that server, root invites them as `server-admin` instead"
    )
    rows = []
    for handle in sorted(refs):
        entry = refs[handle]
        where = ", ".join(entry["where"][:3]) + (
            f" (+{len(entry['where']) - 3} more)" if len(entry["where"]) > 3 else ""
        )
        kind = source.kind(handle)
        need = None
        if entry["publisher"]:
            u = dest.users.get(handle)
            if dest.kind(handle) == SERVER_USER:
                need = (
                    "a server-level user there: a handle is either server-level or in "
                    "communities, and only community users publish, so this goal cannot be "
                    "cloned to this server"
                )
            elif u is None:
                need = (
                    "no account: an invite from the destination's community admin "
                    "(community-member:*), then `/symposium setup` with it on this machine "
                    "(an invite not yet set up counts as none)"
                )
            elif u.get("removed"):
                need = (
                    "retired: a retired handle is never used again, so this goal cannot "
                    "be cloned into this community"
                )
            elif not u.get("registered", True):
                need = (
                    "no active key: `/symposium rebind-key` from the community admin, then "
                    "`/symposium setup` with its new invite on this machine"
                )
            elif not any(
                r.get("role") == "community-member" for r in u.get("roles", [])
            ):
                need = (
                    "without publish: `/symposium assign --access community-member:*` "
                    "from the community admin"
                )
            elif handle not in dest_sessions:
                need = (
                    "no session on this machine: the clone runs on a machine holding a "
                    "session for every publisher"
                )
        elif dest.kind(handle) is None:
            need = (
                "no account: an invite from the destination's community admin "
                "(`community-observer:`), then `/symposium setup` with it by that person "
                "(an invite not yet set up counts as none)"
            ) + (for_good if kind == SERVER_USER else "")
        if need:
            rows.append((handle, kind or "not on the roster", where, need))
    return rows


def check_members(a, all_s, src, docs) -> tuple[dict, dict, Roster, Roster]:
    """Stop before anything is written unless every member the graph names is one the
    destination's gate resolves, and every publisher one it decides for, with a session
    here. -> ({publisher handle: its destination session}, the session that reads the
    destination, the source's roster, the destination's)"""
    source = roster(src)
    refs = collect_member_refs(docs, source)
    reader = find_reader(a, all_s)
    dest = roster(reader)
    publishers = {}
    for handle, entry in refs.items():
        if entry["publisher"]:
            s = find_destination(a, all_s, handle)
            if s is not None:
                publishers[handle] = s
    rows = member_needs(refs, source, dest, publishers)
    if rows:
        table = ["| handle | in the source | named in | needs |", "|---|---|---|---|"]
        table += [f"| {' | '.join(row)} |" for row in rows]
        raise Stop(
            f"{len(rows)} member(s) the destination {a.dst_community} on {a.dst_server} "
            "lacks; nothing was written:\n" + "\n".join(table),
            1,
        )
    for handle in sorted(refs):
        here, there = source.kind(handle), dest.kind(handle)
        if here and here != there:
            warn(
                f"members: @{handle} is a {here} in the source and a {there} in the "
                "destination: confirm they are the same person"
            )
    # the reader: the session chosen; otherwise a publisher's, so it reads as a member does
    if a.dst_ctx is None:
        for s in publishers.values():
            reader = s
            break
    return publishers, reader, source, dest


# ── server-specific rewrites ──────────────────────────────────────────────────────────────

#: an artifact's data-server location: server, community, artifact name
ARTIFACT_URL = re.compile(
    r"(https?://[^/\s\"'()<>]+)/v1/communities/([A-Za-z0-9_]+)/artifacts/([A-Za-z0-9_]+)"
)
LOCAL_URL = re.compile(
    r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0)(?::\d+)?(?:/[^\s\"'()<>\[\]`,]*)?",
    re.I,
)
FILE_CITATION = re.compile(r"symposium-data:[0-9a-f-]{36}(?:@v\d+)?")
# a bare `@name` in prose: not after a word character, `@`, `<`, `(`, `[` or `/` (an email
# address, SMILES chirality such as [C@@H], an address already read as a citation) and not
# before `]`. A name takes inner hyphens, as a handle does
BARE_MENTION = re.compile(
    r"(?<![\w@<(\[/])@([A-Za-z][A-Za-z0-9_]*(?:-+[A-Za-z0-9_]+)*)(?![\]\w]|-+\w)"
)


def server_url_re(server: str) -> re.Pattern:
    """URLs on one data server, as they appear in text."""
    host = re.sub(r"^https?://", "", server.strip().rstrip("/"), flags=re.I)
    return re.compile(rf"https?://{re.escape(host)}(?:/[^\s\"'()<>\[\]`,]*)?", re.I)


def split_url(raw: str) -> tuple:
    """A URL found in prose, without the sentence punctuation after it. -> (url, tail)"""
    url = raw.rstrip(".;:!?")
    return url, raw[len(url) :]


def role_twin(name: str, handles: set, candidates: set) -> str | None:
    """The one artifact whose name differs from `name` only in its role segment
    (<handle>_<role>_<rest>), for the handle that prefixes it, or None."""
    for handle in sorted(handles, key=len, reverse=True):
        prefix = f"{handle}_"
        if not name.startswith(prefix):
            continue
        rest = name[len(prefix) :].partition("_")[2]
        if not rest:
            return None
        hits = [
            c
            for c in candidates
            if c.startswith(prefix) and c[len(prefix) :].partition("_")[2] == rest
        ]
        return hits[0] if len(hits) == 1 else None
    return None


class Rewriter:
    """The server-specific rewrites of a document's text, exact references only: URLs on the
    source server, other references held whole (a data-file citation, a local URL), and
    addresses outside the graph."""

    def __init__(self, src_server: str):
        self.urls = {}  # a URL on the source server -> its rewrite
        self.literal = {}  # another exact reference -> its rewrite
        self.addrs = {}  # an address root outside the graph -> its rewrite
        self.url_re = server_url_re(src_server)

    def url(self, m: re.Match) -> str:
        url, tail = split_url(m.group(0))
        return self.urls.get(url, url) + tail

    def text(self, s: str) -> str:
        if self.urls:
            s = self.url_re.sub(self.url, s)
        for old in sorted(self.literal, key=len, reverse=True):
            if old in s:
                s = s.replace(old, self.literal[old])
        for old, new in self.addrs.items():
            s = re.sub(rf"@{re.escape(old)}(?![A-Za-z0-9_])", f"@{new}", s)
        return s

    def doc(self, value):
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.doc(v) for v in value]
        if isinstance(value, dict):
            return {k: self.doc(v) for k, v in value.items()}
        return value


def downloads(doc: dict) -> list:
    """The data-server files a document cites: its Content Objects located on a data server."""
    return [
        o
        for o in doc.get("objects") or []
        if isinstance(o, dict)
        and o.get("type") == "Content"
        and str(o.get("location", "")).startswith("symposium-data:")
    ]


def replace_text(value, old: str, new: str):
    if isinstance(value, str):
        return value.replace(old, new)
    if isinstance(value, list):
        return [replace_text(v, old, new) for v in value]
    if isinstance(value, dict):
        return {k: replace_text(v, old, new) for k, v in value.items()}
    return value


def links(doc: dict, names: set) -> set:
    """The artifacts of `names` a document addresses."""
    text = json.dumps(doc)
    own = doc["artifact"]["name"]
    return {
        n
        for n in names
        if n != own and re.search(rf"@{re.escape(n)}(?![A-Za-z0-9_])", text)
    }


# ── the reference scan ────────────────────────────────────────────────────────────────────


def addresses(doc: dict) -> list:
    """Every address an artifact holds, where the toolchain reads addresses from: its address
    properties, `published_by`, each Ground's `citation`, and the markdown citations in its
    prose; then bare `@name` mentions in prose, which the gate does not resolve but a reader
    follows. -> [(where, address)]"""
    h = doc["artifact"]
    out = []
    for k in (*rules_links._LINK_ONE, "published_by"):
        if isinstance(h.get(k), str):
            out.append((k, h[k]))
    for k in rules_links._LINK_MANY:
        v = h.get(k)
        for x in v if isinstance(v, list) else [v] if v else []:
            if isinstance(x, str):
                out.append((k, x))
    for o in doc.get("objects") or []:
        if (
            isinstance(o, dict)
            and o.get("type") == "Ground"
            and isinstance(o.get("citation"), str)
        ):
            out.append(("Ground citation", o["citation"]))
    out += [("prose citation", x) for x in rules_links.cited_addresses(doc)]
    held = {x for _, x in out}
    out += [
        ("bare @mention", "@" + m.group(1))
        for m in BARE_MENTION.finditer(json.dumps(doc))
        if "@" + m.group(1) not in held
    ]
    return out


class Refs:
    """Every reference in the artifacts to copy that does not resolve on the destination as
    it stands, each with its rewrite (`rows`). A rewrite the destination confirms is `auto`:
    the clone makes it by itself. The rest are `manual`: --check-links lists them, and the
    clone takes their rewrite from --rewrite-url."""

    def __init__(
        self, a, docs: dict, members: set, all_sessions: list, dst: dict | None
    ):
        self.a, self.docs, self.names, self.members, self.dst = (
            a,
            docs,
            set(docs),
            members,
            dst,
        )
        self.source_sessions = [
            x
            for x in all_sessions
            if x["url"] == norm_url(a.src_server) and x.get("community")
        ]
        self.rows = {}  # original -> {"proposed", "kind", "auto", "from": set, "notes": [...]}
        self.notes = []
        self.counts = {}
        self.url_re = server_url_re(a.src_server)
        self.dst_names = record_names(dst) if dst is not None else None

    def lands(self, name: str) -> bool:
        """Whether an artifact of this name will be in the destination: in this copy, or
        already there."""
        return name in self.names or (
            self.dst_names is not None and name in self.dst_names
        )

    def unconfirmed(self) -> str:
        if self.dst is None:
            return "not confirmed: no session here for the destination"
        return f"not in {self.a.dst_community}"

    @property
    def manual(self) -> dict:
        return {o: row for o, row in self.rows.items() if not row["auto"]}

    @property
    def auto(self) -> dict:
        return {o: row for o, row in self.rows.items() if row["auto"]}

    def community_names(self, c: str) -> set | None:
        """The artifact names a source community holds, from every session on the source
        server for it together; None with no session."""
        held = [x for x in self.source_sessions if x["community"].lower() == c.lower()]
        return set().union(*(record_names(x) for x in held)) if held else None

    def add(self, original, proposed, kind, source, note=None, auto=False):
        row = self.rows.setdefault(
            original,
            {
                "proposed": proposed,
                "kind": kind,
                "auto": auto,
                "from": set(),
                "notes": [],
            },
        )
        row["from"].add(source)
        if note and note not in row["notes"]:
            row["notes"].append(note)

    def count(self, what):
        self.counts[what] = self.counts.get(what, 0) + 1

    def scan(self):
        a = self.a
        src_names = self.community_names(a.src_community) or set()
        own_files = {o["location"] for d in self.docs.values() for o in downloads(d)}
        unresolved_bare = {}
        for n, d in self.docs.items():
            # 1. addresses: relative to the community
            for where, addr in addresses(d):
                p = parse_address(addr)
                if not p:
                    continue
                self.count(where)
                root = p["root"]
                if root in self.names or {root, addr.lstrip("@")} & self.members:
                    continue  # in the copy, or a member the member check covers
                if root in src_names:
                    ok = self.lands(root)
                    self.add(
                        f"@{root}",
                        f"@{root}",
                        "address",
                        n,
                        f"{where}: an artifact outside the goal's graph"
                        + ("" if ok else f"; {root}: {self.unconfirmed()}"),
                        ok,
                    )
                elif where == "bare @mention":
                    unresolved_bare.setdefault(addr, set()).add(n)
                else:
                    twin = role_twin(root, self.members, self.names | src_names)
                    self.add(
                        f"@{root}",
                        f"@{twin or root}",
                        "address",
                        n,
                        f"{where}: BROKEN in the source, nothing named {root}"
                        + (f"; proposing {twin}" if twin else "; no correction found"),
                    )
            text = json.dumps(d)
            # 2. URLs on the source server: absolute, they name the source server
            for m in self.url_re.finditer(text):
                url = split_url(m.group(0))[0]
                self.count("source-server URL")
                self.add(url, *self.propose_url(url, n))
            # 3. other local URLs: no rewrite known
            for m in LOCAL_URL.finditer(text):
                url = split_url(m.group(0))[0]
                if self.url_re.fullmatch(url):
                    continue
                self.count("other local URL")
                self.add(
                    url,
                    url,
                    "local URL",
                    n,
                    "a local URL that is not the source data server: no rewrite is known",
                )
            # 4. data-file citations other than this copy's own downloads
            for m in FILE_CITATION.finditer(text):
                cite = m.group(0)
                self.count("data-file citation")
                if cite in own_files:
                    continue  # stored by the clone; its destination citation replaces it
                self.add(cite, *self.propose_file(cite, n))
        for addr, froms in sorted(unresolved_bare.items()):
            if addr in self.rows:
                continue  # also held as a citation: its row's rewrite covers the mention too
            self.notes.append(
                f"{addr} in prose is not a citation and names nothing in {a.src_community}; "
                f"left as is (in {len(froms)} artifact(s))"
            )
        return self

    def propose_url(self, url, source):
        """-> (proposed, kind, source, note, auto)"""
        a = self.a
        dst_base = a.dst_server.rstrip("/")
        m = ARTIFACT_URL.fullmatch(url)
        if not m:
            path = re.sub(r"^https?://[^/]+", "", url)
            path = re.sub(
                rf"/communities/{re.escape(a.src_community)}(?=/|$)",
                f"/communities/{a.dst_community}",
                path,
            )
            return (
                dst_base + path,
                "URL",
                source,
                "not an artifact location: the server is swapped only",
                False,
            )
        c, name = m.group(2), m.group(3)
        held = self.community_names(c)
        if c.lower() == a.src_community.lower():
            held = self.names | (held or set())
        target, note, auto = name, None, False
        if held is None:
            note = (
                f"no session on this machine for {c}: {name} not checked in the source"
            )
        elif name not in held:
            twin = role_twin(name, self.members, held)
            target = twin or name
            note = f"BROKEN in the source, nothing named {name} in {c}" + (
                f"; proposing {twin}" if twin else "; no correction found"
            )
        elif self.lands(name):
            auto = True
        else:
            note = f"{name}: {self.unconfirmed()}"
        new = f"{dst_base}/v1/communities/{a.dst_community}/artifacts/{target}"
        return new, "artifact URL", source, note, auto

    def propose_file(self, cite, source):
        """A file another artifact holds: the destination's file with the same bytes.
        -> (proposed, kind, source, note, auto)"""
        for x in self.source_sessions:
            p = run(["data", "stat", cite], x["user_context"], check=False)
            if p.returncode != 0:
                continue
            st = json.loads(p.stdout)
            if self.dst is not None:
                found = destination_file(self.dst, self.a.dst_community, st["sha256"])
                if found:
                    return (
                        found,
                        "file citation",
                        source,
                        f"the file {st['name']}, held in {self.a.dst_community}",
                        True,
                    )
            return (
                cite,
                "file citation",
                source,
                f"the file {st['name']} ({st.get('community')}) is not one this clone "
                f"stores, and its bytes are {self.unconfirmed()}",
                False,
            )
        return (
            cite,
            "file citation",
            source,
            "a data-file citation no session here can read",
            False,
        )


def destination_file(dst: dict, community: str, sha256: str) -> str | None:
    """The citation of a live file in the destination's `files` holding these bytes."""
    found = run_json(
        ["data", "find", "hash", "--sha256", sha256], dst["user_context"], check=False
    )
    for item in found.get("items", []):
        if (
            item.get("community", community).lower() == community.lower()
            and item.get("collection", "files") == "files"
            and not item.get("deleted")
            and not item.get("file_deleted")
            and not item.get("purged")
        ):
            return item["citation"]
    return None


def read_rewrites(path: str) -> dict:
    with open(path, newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows or [h.strip() for h in rows[0]] != ["original_url", "proposed_url"]:
        raise Stop(f"{path}: the first line must be `original_url,proposed_url`", 1)
    out = {}
    for i, row in enumerate(rows[1:], 2):
        if not row or not "".join(row).strip():
            continue
        if len(row) != 2 or not row[0].strip() or not row[1].strip():
            raise Stop(f"{path}, line {i}: two columns, original_url,proposed_url", 1)
        out[row[0].strip()] = row[1].strip()
    return out


def plan_rewrites(
    refs: Refs, csv_rows: dict, rw: Rewriter, dst: dict, dest: Roster, a
) -> None:
    """The rewrites: each automatic one, and each manual one from its CSV row, which every
    manual reference must have (a row overrides an automatic rewrite too). Each must resolve
    in the destination: an artifact there or in this copy, a member there, a file there."""
    missing = sorted(o for o in refs.manual if o not in csv_rows)
    if missing:
        raise Stop(
            "references the clone cannot rewrite by itself, with no row in --rewrite-url "
            "(run --check-links):\n  " + "\n  ".join(missing),
            1,
        )
    rewrites = {o: csv_rows.get(o, row["proposed"]) for o, row in refs.rows.items()}
    have = record_names(dst)
    bad = []
    for orig, row in refs.rows.items():
        new = rewrites[orig]
        if row["kind"] == "address":
            root = (parse_address(new) or {}).get("root")
            if root not in have and root not in refs.names and root not in dest.handles:
                bad.append(
                    f"{orig} -> {new}: no artifact or member {root} in {a.dst_community}"
                )
            if new != orig:
                rw.addrs[orig[1:]] = new[1:]
            continue
        m = ARTIFACT_URL.fullmatch(new)
        if (
            m
            and norm_url(m.group(1)) == norm_url(a.dst_server)
            and m.group(2).lower() == a.dst_community.lower()
            and m.group(3) not in have
            and m.group(3) not in refs.names
        ):
            bad.append(
                f"{orig} -> {new}: no {m.group(3)} in {a.dst_community} or this copy"
            )
        if row["kind"] == "file citation" and new != orig:
            if (
                run(["data", "stat", new], dst["user_context"], check=False).returncode
                != 0
            ):
                bad.append(f"{orig} -> {new}: no such file in {a.dst_community}")
        if row["kind"] in ("URL", "artifact URL"):
            rw.urls[orig] = new
        else:
            rw.literal[orig] = new
    if bad:
        raise Stop(
            "rewrites that will not resolve in the destination (clone their goal first, to "
            "the same destination, or correct the CSV):\n  " + "\n  ".join(bad),
            1,
        )
    from_csv = sum(1 for o in refs.rows if o in csv_rows)
    say(
        f"references: {len(refs.rows)} rewritten, {len(refs.rows) - from_csv} automatically"
        + (f", {from_csv} as {a.rewrite_url} says" if from_csv else "")
    )


# ── the source graph and its lineages ─────────────────────────────────────────────────────


def read_graph(a, src) -> tuple[list, dict, dict]:
    """The goal's graph with every version. -> (names in source `created` order, documents,
    created by name)"""
    g = run_json(
        ["graph", "--goal", a.goal, "--versions"], src["user_context"], check=False
    )
    if g.get("error"):
        raise Stop(f"source graph: {g['error']}", 1)
    if g.get("unresolved"):
        raise Stop(f"the source graph has unresolved addresses: {g['unresolved']}", 1)
    entries = sorted(g["artifacts"], key=lambda x: (x.get("created") or "", x["name"]))
    names = [x["name"] for x in entries]
    docs = {}
    for n in names:
        d = load(src, n)
        if d is None:
            raise Stop(
                f"{n} is in the graph but not in the source copy of the record", 1
            )
        docs[n] = d
    return names, docs, {x["name"]: x.get("created") or "" for x in entries}


def supersedes_roots(doc: dict) -> list:
    """The names a document supersedes."""
    out = []
    for addr in doc["artifact"].get("supersedes") or []:
        p = parse_address(addr) if isinstance(addr, str) else None
        if p:
            out.append(p["root"])
    return out


def source_lineages(names: list, docs: dict) -> tuple[list, dict, list]:
    """Each source lineage: a first version and each version that supersedes only the one
    before it; a version superseding several artifacts consolidates them and is the first of
    a lineage of its own. -> (lineages, lineage by version name, conflicts)"""
    known = set(names)
    superseders: dict = {}
    for n in names:
        for t in supersedes_roots(docs[n]):
            if t in known:
                superseders.setdefault(t, []).append(n)
    conflicts = [
        f"{t} is superseded twice in the source, by {', '.join(sorted(s))}"
        for t, s in sorted(superseders.items())
        if len(s) > 1
    ]
    lineages, of = [], {}
    for n in names:
        targets = supersedes_roots(docs[n])
        if (
            len(targets) == 1
            and targets[0] in of
            and of[targets[0]]["versions"][-1] == targets[0]
        ):
            lineage = of[targets[0]]
            lineage["versions"].append(n)
        else:
            lineage = {
                "first": n,
                "versions": [n],
                "consolidates": [t for t in targets if t in known]
                if len(targets) > 1
                else [],
            }
            lineages.append(lineage)
        of[n] = lineage
    return lineages, of, conflicts


def dest_chain(
    first: str, dst_docs: dict, dst_superseders: dict
) -> tuple[list, str | None]:
    """A destination lineage: the artifact named `first` and the `supersedes` chain from it.
    -> (its versions in order, a conflict or None)"""
    if first not in dst_docs:
        return [], None
    chain, cur = [first], first
    while True:
        sups = dst_superseders.get(cur, [])
        if len(sups) > 1:
            return (
                chain,
                f"{cur} is superseded twice in the destination, by {', '.join(sorted(sups))}",
            )
        if not sups or len(supersedes_roots(dst_docs[sups[0]])) != 1:
            return chain, None
        cur = sups[0]
        chain.append(cur)


# ── rendering and comparison ──────────────────────────────────────────────────────────────

V_SUFFIX = re.compile(r"^(.*_v)(\d+)$")


def file_token(sha256: str) -> str:
    """A stand-in citation for a file by its bytes, in the citation form, until the
    destination's own citation is known."""
    s = sha256.lower()
    return f"symposium-data:{s[:8]}-{s[8:12]}-{s[12:16]}-{s[16:20]}-{s[20:32]}@v1"


def render(doc: dict, rw: Rewriter, stats: dict) -> dict:
    """A source version as the destination holds it: its server-specific values rewritten
    and each download standing for its bytes."""
    out = json.loads(json.dumps(doc))
    for c in downloads(doc):
        st = stats[c["location"]]
        out = replace_text(out, c["location"], file_token(st["sha256"]))
    out = rw.doc(out)
    tokens = {
        file_token(stats[c["location"]]["sha256"]): stats[c["location"]]["sha256"]
        for c in downloads(doc)
    }
    for o in downloads(out):
        if o["location"] in tokens:
            o["sha256"] = tokens[o["location"]]
    return out


def comparable(doc: dict, first_of: dict) -> dict:
    """A document as two versions of one artifact are compared: `name`, `created`,
    `supersedes` and `supersedes_rationale` left out, each download standing for its bytes,
    and each address and artifact URL naming the first version of its lineage."""
    d = json.loads(json.dumps(doc))
    for k in ("name", "created", "supersedes", "supersedes_rationale"):
        d["artifact"].pop(k, None)
    for o in downloads(d):
        if o.get("sha256"):
            d = replace_text(d, o["location"], file_token(o["sha256"]))
    text = json.dumps(d, sort_keys=True)
    if first_of:
        names = "|".join(re.escape(n) for n in sorted(first_of, key=len, reverse=True))
        text = re.sub(
            rf"(?<=@)({names})(?![A-Za-z0-9_])|(?<=/artifacts/)({names})(?![A-Za-z0-9_])",
            lambda m: first_of[m.group(1) or m.group(2)],
            text,
        )
    return json.loads(text)


def differing(a: dict, b: dict) -> list:
    """The header properties and Objects in which two comparable documents differ."""
    out = [
        k
        for k in sorted(set(a["artifact"]) | set(b["artifact"]))
        if a["artifact"].get(k) != b["artifact"].get(k)
    ]
    ao = {o.get("name"): o for o in a.get("objects") or [] if isinstance(o, dict)}
    bo = {o.get("name"): o for o in b.get("objects") or [] if isinstance(o, dict)}
    out += [
        f"object {k}"
        for k in sorted(set(ao) | set(bo), key=str)
        if ao.get(k) != bo.get(k)
    ]
    if a.get("relationships") != b.get("relationships"):
        out.append("relationships")
    return out


# ── the plan ──────────────────────────────────────────────────────────────────────────────


def file_stats(src: dict, docs: dict) -> dict:
    """Each download's file on the source server: its name, sha256 and content type."""
    stats = {}
    for d in docs.values():
        for c in downloads(d):
            if c["location"] not in stats:
                stats[c["location"]] = run_json(
                    ["data", "stat", c["location"]], src["user_context"]
                )
    return stats


def next_name(name: str, taken: set) -> str | None:
    """`name` with its `_v<N>` counted on to the first free one, or None without a suffix."""
    m = V_SUFFIX.match(name)
    if not m:
        return None
    n = int(m.group(2)) + 1
    while f"{m.group(1)}{n}" in taken:
        n += 1
    return f"{m.group(1)}{n}"


def plan(ctx: dict) -> dict:
    """Every action that brings the destination in line with the source, in source `created`
    order, and every conflict. -> {"actions", "conflicts", "aligned", "planned"}"""
    names, docs, created = ctx["names"], ctx["docs"], ctx["created"]
    dst_docs, rw, stats = ctx["dst_docs"], ctx["rw"], ctx["stats"]
    lineages, of, conflicts = source_lineages(names, docs)
    dst_superseders: dict = {}
    for n, d in dst_docs.items():
        for t in supersedes_roots(d):
            dst_superseders.setdefault(t, []).append(n)
    chains = {}
    for lineage in lineages:
        chain, problem = dest_chain(lineage["first"], dst_docs, dst_superseders)
        chains[lineage["first"]] = chain
        if problem:
            conflicts.append(problem)
        publishers = {
            docs[v]["artifact"].get("published_by") for v in lineage["versions"]
        }
        for d in chain:
            if dst_docs[d]["artifact"].get("published_by") not in publishers:
                conflicts.append(
                    f"{d} in the destination lineage of {lineage['first']} was published by "
                    f"{dst_docs[d]['artifact'].get('published_by')}, who published no version "
                    "of it in the source"
                )
    first_of = {}
    for lineage in lineages:
        for v in lineage["versions"]:
            first_of[v] = lineage["first"]
        for d in chains[lineage["first"]]:
            first_of.setdefault(d, lineage["first"])
    renders = {n: render(docs[n], rw, stats) for n in names}
    want = {n: comparable(renders[n], first_of) for n in names}
    aligned, actions = {}, []
    for lineage in lineages:
        chain = chains[lineage["first"]]
        have = [comparable(dst_docs[d], first_of) for d in chain]
        # from the newest back: each source version takes the latest destination version
        # equal to it, before the one the next source version took
        bound = len(chain)
        for v in reversed(lineage["versions"]):
            for j in range(bound - 1, -1, -1):
                if have[j] == want[v]:
                    aligned[v] = chain[j]
                    bound = j
                    break
        versions = lineage["versions"]
        if not chain:
            for v in versions:
                actions.append({"kind": "create", "source": v})
            continue
        head = chain[-1]
        at_head = [v for v in versions if aligned.get(v) == head]
        if at_head and at_head[0] == versions[-1]:
            actions.append({"kind": "skip", "source": versions[-1], "name": head})
        elif at_head:
            for v in versions[versions.index(at_head[0]) + 1 :]:
                actions.append({"kind": "supersede", "source": v, "head": head})
        else:
            changed = differing(
                want[versions[-1]], comparable(dst_docs[head], first_of)
            )
            actions.append(
                {
                    "kind": "supersede",
                    "source": versions[-1],
                    "head": head,
                    "override": True,
                    "rationale": f"Brings {head} in line with its source, {versions[-1]} in "
                    f"{ctx['a'].src_community}: {', '.join(changed) or 'its content'} "
                    "differ.",
                }
            )
    actions.sort(key=lambda x: (created[x["source"]], x["source"]))
    # names: the source name, or its next free version in the lineage
    taken = set(dst_docs)
    planned = {}
    for act in actions:
        if act["kind"] == "skip":
            continue
        v = act["source"]
        lineage = of[v]
        mine = set(chains[lineage["first"]]) | {
            planned[x] for x in lineage["versions"] if x in planned
        }
        name = v
        if name in taken:
            if name not in mine:
                conflicts.append(
                    f"{name} is held in the destination by an artifact outside its lineage"
                )
                continue
            name = next_name(v, taken)
            if name is None:
                conflicts.append(
                    f"{v} needs a next version, but its name has no _v<N> suffix"
                )
                continue
        act["name"] = name
        planned[v] = name
        taken.add(name)

    def target(s: str) -> str:
        if s in aligned:
            return aligned[s]
        if s in planned:
            return planned[s]
        lineage = of[s]
        for e in reversed(lineage["versions"][: lineage["versions"].index(s)]):
            if e in aligned:
                return aligned[e]
            if e in planned:
                return planned[e]
        return lineage["first"]

    mapping = {s: target(s) for s in names if target(s) != s}
    # a supersession already made in the destination is never made a second time
    for act in actions:
        if act["kind"] == "skip" or "name" not in act:
            continue
        doc = publishable(act, renders[act["source"]], mapping, {})
        for t in supersedes_roots(doc):
            if t in dst_superseders:
                conflicts.append(
                    f"{act['name']} would supersede {t}, which {', '.join(dst_superseders[t])} "
                    "already supersedes in the destination"
                )
    return {
        "actions": actions,
        "conflicts": conflicts,
        "aligned": aligned,
        "planned": planned,
        "mapping": mapping,
        "renders": renders,
    }


def publishable(act: dict, rendered: dict, mapping: dict, citations: dict) -> dict:
    """The document an action publishes: its render, each reference naming the destination
    version it maps to, each file at its destination citation, and its own name."""
    doc = json.loads(json.dumps(rendered))
    for token, citation in citations.items():
        doc = replace_text(doc, token, citation)
    if mapping:
        names = "|".join(re.escape(n) for n in sorted(mapping, key=len, reverse=True))
        text = re.sub(
            rf"(?<=@)({names})(?![A-Za-z0-9_])|(?<=/artifacts/)({names})(?![A-Za-z0-9_])",
            lambda m: mapping[m.group(1) or m.group(2)],
            json.dumps(doc),
        )
        doc = json.loads(text)
    h = doc["artifact"]
    h["name"] = act["name"]
    h["created"] = None
    if act.get("override"):
        h["supersedes"] = [f"@{act['head']}"]
        h["supersedes_rationale"] = act["rationale"]
    return doc


def validate_plan(p: dict, ctx: dict) -> list:
    """Each planned artifact against the destination record together with those planned
    before it, as the gate will validate it. -> the failures"""
    record = list(ctx["dst_docs"].values())
    members = ctx["dest"].handles | {
        str(d["artifact"].get("published_by", "")).lstrip("@") for d in record
    }
    stamps = [d["artifact"].get("created") or "" for d in record]
    base = datetime.now(timezone.utc)
    for s in stamps:
        try:
            base = max(base, datetime.fromisoformat(s))
        except ValueError:
            continue
    failures = []
    for i, act in enumerate(
        a for a in p["actions"] if a["kind"] != "skip" and "name" in a
    ):
        doc = publishable(act, p["renders"][act["source"]], p["mapping"], {})
        doc["artifact"]["created"] = (base + timedelta(seconds=i + 1)).isoformat(
            timespec="seconds"
        )
        findings = validate(doc, record, members)
        if not passed(findings):
            failures.append(
                f"{act['name']}: "
                + "; ".join(f["msg"] for f in findings if f["level"] == "FAIL")
            )
        record.append(doc)
    return failures


def print_plan(p: dict) -> None:
    for act in p["actions"]:
        if act["kind"] == "skip":
            say(f"skip       {act['name']}: equals {act['source']}")
        elif act["kind"] == "create":
            say(f"create     {act.get('name', act['source'])}")
        else:
            why = act.get("rationale") or f"the source has {act['source']}"
            say(
                f"supersede  {act['head']} with {act.get('name', act['source'])}: {why}"
            )
    for c in p["conflicts"]:
        say(f"conflict   {c}")
    counts = {}
    for act in p["actions"]:
        counts[act["kind"]] = counts.get(act["kind"], 0) + 1
    say(
        f"plan: {counts.get('create', 0)} create, {counts.get('supersede', 0)} supersede, "
        f"{counts.get('skip', 0)} skip, {len(p['conflicts'])} conflict"
    )


# ── the clone ─────────────────────────────────────────────────────────────────────────────


def prepare(a) -> dict:
    """Everything a mode needs, the member check first: the sessions, the source graph, and
    for --plan and a clone the destination and the rewrites."""
    all_s = sessions()
    resolve_sides(a, all_s)
    src = find_source(a, all_s)
    warn(f"source:      {src['user_context']} on {src['url']}")
    reachable(src, "the source")
    names, docs, created = read_graph(a, src)
    publishers, reader, source, dest = check_members(a, all_s, src, docs)
    warn(f"destination: {reader['user_context']} on {reader['url']}")
    reachable(reader, "the destination")
    refs = Refs(a, docs, source.handles, all_s, reader).scan()
    return {
        "a": a,
        "src": src,
        "reader": reader,
        "publishers": publishers,
        "names": names,
        "docs": docs,
        "created": created,
        "refs": refs,
        "dest": dest,
    }


def check_links(a) -> int:
    """--check-links: the CSV of references that need a rewrite, with their proposals."""
    ctx = prepare(a)
    refs = ctx["refs"]
    w = csv.writer(sys.stdout, lineterminator="\n")
    w.writerow(["original_url", "proposed_url"])
    for orig in sorted(refs.manual):
        w.writerow([orig, refs.manual[orig]["proposed"]])
    sys.stdout.flush()
    warn(
        f"scanned {len(ctx['names'])} artifacts: "
        + ", ".join(f"{v} {k}" for k, v in sorted(refs.counts.items())),
        f"{len(refs.manual)} reference(s) listed: the clone cannot rewrite them by itself; "
        f"{len(refs.auto)} rewritten automatically (below); every other reference resolves "
        "on the destination as it stands",
    )
    for orig in sorted(refs.auto):
        row = refs.auto[orig]
        warn(f"auto: {orig} -> {row['proposed']} (in {len(row['from'])} artifact(s))")
    for orig in sorted(refs.manual):
        row = refs.manual[orig]
        for note in row["notes"]:
            warn(f"note: {orig}: {note} (in {len(row['from'])} artifact(s))")
    for note in refs.notes:
        warn(f"note: {note}")
    return 0


def planned(ctx: dict) -> dict:
    """Sync the destination and plan against it."""
    run(["sync"], ctx["reader"]["user_context"], check=False)
    ctx["dst_docs"] = record_docs(ctx["reader"])
    return plan(ctx)


def wait_for_decision(s: dict, name: str, wait: int, before: set) -> None:
    """Until the gate decides on `name`: accepted, it is in the copy after `sync`; rejected,
    a reply about it that was not there before it was submitted."""
    deadline = clock() + wait
    while True:
        run(["sync"], s["user_context"], check=False)
        if (record_dir(s) / f"{name}.json").exists():
            return
        hits = [ln for ln in replies(s) if name in ln and ln not in before]
        if hits:
            raise Stop(
                f"the gate rejected {name}:\n  "
                + "\n  ".join(hits)
                + "\n(`/symposium sync --replies` in the publisher's session lists them)",
                2,
            )
        if clock() > deadline:
            raise Stop(
                f"no gate decision on {name} within {wait}s: no gate appears to be deciding "
                "for the destination community (start `/symposium gate --watch` there)",
                2,
            )
        sleep(POLL)


def replies(s: dict) -> set:
    p = run(["sync", "--replies"], s["user_context"], check=False)
    return {
        ln.strip().replace("(new)", "").strip()
        for ln in p.stdout.splitlines()
        if "reply from the gate" in ln
    }


def store_files(act: dict, ctx: dict, work: Path, status: dict) -> dict:
    """Each file the version cites, held by the destination: found by its bytes, or stored
    by the version's publisher under its source name. -> {token: destination citation}"""
    doc = ctx["docs"][act["source"]]
    publisher = ctx["publishers"][str(doc["artifact"]["published_by"]).lstrip("@")]
    citations = {}
    for c in downloads(doc):
        st = ctx["stats"][c["location"]]
        token = file_token(st["sha256"])
        found = destination_file(ctx["reader"], ctx["a"].dst_community, st["sha256"])
        if found is None:
            local = work / "files" / st["name"]
            local.parent.mkdir(parents=True, exist_ok=True)
            run_json(
                ["data", "get", c["location"], "--out", str(local)],
                ctx["src"]["user_context"],
            )
            put_args = [
                "data",
                "put",
                str(local),
                "--collection",
                "files",
                "--name",
                st["name"],
            ]
            if st.get("content_type"):
                put_args += ["--content-type", st["content_type"]]
            put = run_json(put_args, publisher["user_context"])
            if put.get("sha256") != st["sha256"]:
                raise Stop(
                    f"{st['name']}: stored with sha256 {put.get('sha256')}, the source is "
                    f"{st['sha256']}",
                    2,
                )
            found = put["citation"]
            say(f"  stored {st['name']} as {found}")
        citations[token] = found
    return citations


def check_file_names(p: dict, ctx: dict) -> None:
    """A file the clone stores goes under its source name: a taken name holding other bytes
    is a conflict."""
    for act in p["actions"]:
        if act["kind"] == "skip":
            continue
        for c in downloads(ctx["docs"][act["source"]]):
            st = ctx["stats"][c["location"]]
            if destination_file(ctx["reader"], ctx["a"].dst_community, st["sha256"]):
                continue
            got = run(
                ["data", "find", "name", "--collection", "files", "--name", st["name"]],
                ctx["reader"]["user_context"],
                check=False,
            )
            if got.returncode == 0:
                held = json.loads(got.stdout)
                if held.get("sha256") != st["sha256"]:
                    p["conflicts"].append(
                        f"the file name {st['name']} is taken in the destination by other "
                        "bytes"
                    )


def apply(p: dict, ctx: dict, status: dict) -> None:
    a = ctx["a"]
    work = workdir()
    todo = [x for x in p["actions"] if x["kind"] != "skip"]
    for i, act in enumerate(todo, 1):
        publisher = str(ctx["docs"][act["source"]]["artifact"]["published_by"]).lstrip(
            "@"
        )
        s = ctx["publishers"][publisher]
        # the destination as the plan saw it: each head it supersedes is still a head
        run(["sync"], ctx["reader"]["user_context"], check=False)
        now = record_docs(ctx["reader"])
        doc = publishable(act, p["renders"][act["source"]], p["mapping"], {})
        if act["name"] in now:
            raise Stop(f"{act['name']} is in the destination already: plan again", 2)
        for t in supersedes_roots(doc):
            later = [n for n, d in now.items() if t in supersedes_roots(d)]
            if later:
                raise Stop(
                    f"{t} moved since the plan: {', '.join(later)} supersedes it now; run "
                    "the clone again to plan from here",
                    2,
                )
        citations = store_files(act, ctx, work, status)
        doc = publishable(act, p["renders"][act["source"]], p["mapping"], citations)
        path = work / f"{act['name']}.json"
        path.write_text(json.dumps(doc, indent=2))
        before = replies(s)
        run(["publish", str(path)], s["user_context"])
        say(f"[{i}/{len(todo)}] submitted {act['kind']} {act['name']} as {publisher}")
        wait_for_decision(s, act["name"], a.wait_seconds, before)
        status["published"].append(act["name"])
        say(f"[{i}/{len(todo)}] accepted  {act['name']}")


def verify(ctx: dict, status: dict) -> None:
    """A second plan, all skips, and every cited file matching its sha256."""
    again = planned(ctx)
    status["second"] = [
        f"{x['kind']} {x.get('name', x['source'])}"
        for x in again["actions"]
        if x["kind"] != "skip"
    ] + [f"conflict {c}" for c in again["conflicts"]]
    for d_name in sorted(set(again["aligned"].values())):
        for c in downloads(ctx["dst_docs"][d_name]):
            if c["location"] in status["files"]:
                continue
            p = run(
                [
                    "data",
                    "verify",
                    "--cite",
                    c["location"],
                    "--sha256",
                    str(c.get("sha256")),
                ],
                ctx["reader"]["user_context"],
                check=False,
            )
            status["files"][c["location"]] = (
                None if p.returncode == 0 else (p.stdout + p.stderr).strip()[-300:]
            )


def report(status: dict) -> bool:
    say("", "══ STATUS ══")
    say(f"published:      {len(status['published'])} of {status['planned']}")
    say(f"skipped:        {status['skipped']}")
    second = status["second"]
    if second is None:
        say("second plan:    not run")
    else:
        say(
            f"second plan:    {'all skips' if not second else f'{len(second)} not skipped'}"
        )
        for line in second:
            say(f"  - {line}")
    files = status["files"]
    ok_files = sum(1 for v in files.values() if v is None)
    say(f"files verified: {ok_files}/{len(files)}")
    for loc, err in files.items():
        if err is not None:
            say(f"  - {loc}: {err}")
    return second == [] and ok_files == len(files)


def main(argv=None) -> int:
    a = parse_args(sys.argv[1:] if argv is None else argv)
    status = {"published": [], "planned": 0, "skipped": 0, "second": None, "files": {}}
    try:
        if a.check_links:
            return check_links(a)
        ctx = prepare(a)
        ctx["rw"] = rw = Rewriter(a.src_server)
        refs = ctx["refs"]
        if refs.manual and not a.rewrite_url:
            raise Stop(
                f"{len(refs.manual)} reference(s) the clone cannot rewrite by itself: run "
                "--check-links, confirm the CSV, and pass it with --rewrite-url",
                1,
            )
        csv_rows = read_rewrites(a.rewrite_url) if a.rewrite_url else {}
        plan_rewrites(refs, csv_rows, rw, ctx["reader"], ctx["dest"], a)
        ctx["stats"] = file_stats(ctx["src"], ctx["docs"])
        p = planned(ctx)
        check_file_names(p, ctx)
        if not p["conflicts"]:
            p["conflicts"] += [f"invalid: {f}" for f in validate_plan(p, ctx)]
        print_plan(p)
        if p["conflicts"]:
            raise Stop(f"{len(p['conflicts'])} conflict(s); nothing was published", 1)
        if a.plan:
            return 0
        status["planned"] = sum(1 for x in p["actions"] if x["kind"] != "skip")
        status["skipped"] = sum(1 for x in p["actions"] if x["kind"] == "skip")
        apply(p, ctx, status)
        verify(ctx, status)
    except Stop as e:
        warn(f"ERROR: {e}")
        if e.code >= 2 and not a.check_links and not a.plan:
            report(status)  # how far publishing got
        return e.code
    return 0 if report(status) else 3


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
