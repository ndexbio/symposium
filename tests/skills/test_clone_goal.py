"""`/symposium clone` (reference/CLONE.md), function by function and end to end, without a
server: a stand-in for the /symposium commands the clone runs serves a source and a
destination community from records, files, users and sessions held here, and records each
command with the session it ran as. The graph is the toolchain's own (`goals.py`), and the
plan is validated by the toolchain's own validator."""

from __future__ import annotations

import contextlib
import io
import json
import re
import subprocess
import sys
import uuid
from hashlib import sha256
from pathlib import Path

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))
sys.path.insert(0, str(REPO / "tools"))

import clone_goal as cg  # noqa: E402
import goals  # noqa: E402

SRC_URL = "http://127.0.0.1:8790"
DST_URL = "https://dest.example.org"
G = "lyra_principal_panel_goal_v1"
DATA = "lyra_importer_panel_data_a_v1"
NOTE = "vega_note_panel_v1"
FROM = f"{SRC_URL}:lab:{G}"
TO = f"{DST_URL}:pub"
RUN = Path("/runs/clone_1")


# ── the stand-in ──────────────────────────────────────────────────────────────────────────


class Community:
    def __init__(self, url: str, name: str):
        self.url, self.name = url, name
        self.users: list = []
        self.server_users: list = []
        self.record: dict = {}
        self.files: dict = {}  # citation -> entry
        self.replies: dict = {}  # handle -> [line]
        self.ticks = 0
        self.gate = "accept"  # accept | reject | silent
        self.down = False
        self.on_accept = None  # a change the gate makes to what it accepts

    def user(self, handle, role="community-member", removed=False, registered=True):
        self.users.append(
            {
                "handle": handle,
                "community": self.name,
                "registered": registered,
                "removed": "2026-01-01T00:00:00+00:00" if removed else None,
                "roles": [{"role": role, "collections": ["*"]}] if role else [],
            }
        )

    def stamp(self) -> str:
        self.ticks += 1
        return f"2026-01-01T{self.ticks // 3600:02d}:{self.ticks // 60 % 60:02d}:{self.ticks % 60:02d}+00:00"

    def accept(self, doc: dict) -> dict:
        doc = json.loads(json.dumps(doc))
        doc["artifact"]["created"] = self.stamp()
        self.record[doc["artifact"]["name"]] = doc
        return doc

    def store(self, name: str, data: bytes, by: str = "lyra") -> dict:
        citation = f"symposium-data:{uuid.uuid4()}@v1"
        entry = {
            "citation": citation,
            "name": name,
            "community": self.name,
            "collection": "files",
            "sha256": sha256(data).hexdigest(),
            "content_type": "text/csv",
            "created_by": by,
            "deleted": False,
            "data": data,
        }
        self.files[citation] = entry
        return entry


class World:
    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.communities: dict = {}
        self.sessions: list = []
        self.log: list = []
        self.now = 0.0
        self.put_sha = None  # a stored file reported with other bytes
        self.publish_fails = False
        self.responses: dict = {}  # call site -> (exit code, what `goal-chooser response` prints)

    def community(self, url: str, name: str) -> Community:
        return self.communities.setdefault((url, name), Community(url, name))

    def session(
        self, url, name, handle, grants=("read", "write", "publish"), server_level=False
    ):
        directory = self.tmp / "sessions" / (name or "-") / handle
        (directory / ".symposium").mkdir(parents=True, exist_ok=True)
        (directory / ".symposium" / "context.json").write_text(
            json.dumps(
                {
                    "community": name,
                    "data-server-url": url,
                    "handle": handle,
                    "access": {"context": {"grants": {g: ["*"] for g in grants}}},
                }
            )
        )
        s = {
            "community": name,
            "handle": handle,
            "server_level": server_level,
            "directory": str(directory),
            "user_context": f"{name}/{handle}" if name else handle,
        }
        self.sessions.append(s)
        return s

    def at(self, ctx):
        s = next(s for s in self.sessions if s["user_context"] == ctx)
        ctx_doc = json.loads(
            (Path(s["directory"]) / ".symposium" / "context.json").read_text()
        )
        return s, self.community(ctx_doc["data-server-url"], s["community"])

    # every command the clone runs
    def run(self, args, ctx=None, check=True):
        args = [str(x) for x in args]
        self.log.append((args, ctx))
        rc, out = self.answer(args, ctx)
        if not isinstance(out, str):
            out = json.dumps(out)
        p = subprocess.CompletedProcess(args, rc, out, "")
        if check and rc != 0:
            raise cg.Stop(f"`{' '.join(args)}` failed: {out}", 2)
        return p

    def answer(self, args, ctx):
        if args == ["use"]:
            return 0, {"sessions": self.sessions}
        if args[:2] == ["goal-chooser", "response"]:
            assert ctx is None and args[args.index("--skill") + 1] == "symposium"
            assert args[args.index("--run-dir") + 1] == str(RUN)
            site = args[args.index("--call-site") + 1]
            return self.responses.get(
                site, (0, {"call_site": site, "status": "absent"})
            )
        s, c = self.at(ctx)
        record = Path(s["directory"]) / "record"
        if args == ["sync"]:
            if c.down:
                return 1, "! the server does not answer"
            record.mkdir(exist_ok=True)
            (record / "manifest.json").write_text("{}")
            for name, doc in c.record.items():
                (record / f"{name}.json").write_text(json.dumps(doc))
            return 0, "synced"
        if args == ["sync", "--replies"]:
            return 0, "\n".join(c.replies.get(s["handle"], []))
        if args == ["users", "list"]:
            return 0, {"users": c.users, "server_users": c.server_users}
        if args[0] == "graph":
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = goals.main([*args, "--record", str(record)])
            return code, out.getvalue()
        if args[:2] == ["data", "stat"]:
            entry = c.files.get(args[2])
            return (0, public(entry)) if entry else (1, {"error": "no such file"})
        if args[:3] == ["data", "find", "hash"]:
            items = [public(e) for e in c.files.values() if e["sha256"] == args[4]]
            return 0, {"items": items}
        if args[:3] == ["data", "find", "name"]:
            for e in c.files.values():
                if e["name"] == args[-1]:
                    return 0, public(e)
            return 1, {"error": "no such name"}
        if args[:2] == ["data", "get"]:
            entry = c.files[args[2]]
            Path(args[4]).write_bytes(entry["data"])
            return 0, {"sha256": entry["sha256"]}
        if args[:2] == ["data", "put"]:
            name = args[args.index("--name") + 1]
            if any(e["name"] == name for e in c.files.values()):
                return 1, {"error": f"{name} exists"}
            entry = c.store(name, Path(args[2]).read_bytes(), s["handle"])
            return 0, {
                "citation": entry["citation"],
                "sha256": self.put_sha or entry["sha256"],
            }
        if args[:2] == ["data", "verify"]:
            entry = c.files.get(args[3])
            return (
                (0, {"ok": True})
                if entry and entry["sha256"] == args[5]
                else (1, "mismatch")
            )
        if args[0] == "publish":
            if self.publish_fails:
                return 1, "FAIL: refused by publish's own check"
            doc = json.loads(Path(args[1]).read_text())
            name, handle = doc["artifact"]["name"], s["handle"]
            if c.gate == "silent":
                return 0, "submitted"
            if c.gate == "reject" or not name.startswith(f"{handle}_"):
                c.replies.setdefault(handle, []).append(
                    f"reply from the gate: {name} rejected (new)"
                )
                return 0, "submitted"
            if c.on_accept:
                c.on_accept(doc)
            c.accept(doc)
            return 0, "submitted"
        raise AssertionError(f"unexpected command {args}")

    def commands(self, ctx_prefix=None) -> list:
        return [a[0] if a[0] != "data" else f"data {a[1]}" for a, ctx in self.log]

    def writes(self) -> list:
        return [a for a, _ in self.log if a[0] == "publish" or a[:2] == ["data", "put"]]


def public(entry: dict) -> dict:
    return {k: v for k, v in entry.items() if k != "data"}


def art(name, type_, publisher, objects=(), **header):
    return {
        "artifact": {
            "name": name,
            "type": type_,
            "specification_version": "1.0",
            "published_by": f"@{publisher}",
            "created": None,
            **header,
        },
        "objects": list(objects),
        "relationships": [],
    }


def goal_doc(name=G, publisher="lyra", **header):
    header.setdefault("short_name", "panel")
    return art(
        name,
        "ResearchGoal",
        publisher,
        groundable=False,
        title="The panel",
        text="Does the panel replicate?",
        skill="example-skill",
        **header,
    )


def download(entry: dict) -> dict:
    return {
        "name": "download",
        "type": "Content",
        "groundable": False,
        "description": "The file.",
        "addressing_method": "The whole file.",
        "location": entry["citation"],
        "sha256": entry["sha256"],
        "access_method": f"`/symposium data get {entry['citation']}` downloads it.",
    }


def data_doc(name, entry, publisher="lyra", serves=G, **header):
    header.setdefault("description", "Rows of the panel.")
    return art(
        name,
        "Data",
        publisher,
        [download(entry)] if entry else [],
        title=name,
        authors=[publisher, "Hall B"],
        serves_goals=[f"@{serves}"],
        **header,
    )


def note_doc(name, publisher="vega", text="A note.", serves=G, **header):
    return art(
        name,
        "NonGroundable",
        publisher,
        title=name,
        authors=[publisher],
        text=text,
        serves_goals=[f"@{serves}"],
        **header,
    )


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World(tmp_path)
    monkeypatch.setattr(cg, "run", w.run)

    def tick(seconds):
        w.now += seconds

    monkeypatch.setattr(cg, "sleep", tick)
    monkeypatch.setattr(cg, "clock", lambda: w.now)
    work = tmp_path / "work"

    def made():
        work.mkdir(exist_ok=True)
        return work

    monkeypatch.setattr(cg, "workdir", made)
    return w


def lab(w: World, publishers=("lyra", "vega")) -> Community:
    """The source: `lab`, a goal by lyra, lyra's Data with a file, vega's note citing it."""
    src = w.community(SRC_URL, "lab")
    for h in publishers:
        src.user(h)
    src.user("old", removed=True)
    src.server_users = ["root"]
    src.accept(goal_doc())
    entry = src.store(f"{DATA}.download.csv", b"gene,score\nBST2,0.91\n")
    src.accept(data_doc(DATA, entry))
    src.accept(note_doc(NOTE, text=f"Reads [the panel](@{DATA}) with @lyra."))
    w.session(SRC_URL, "lab", "lyra")
    return src


def pub(w: World, publishers=("lyra", "vega")) -> Community:
    """The destination: `pub`, each publisher a member with a session here."""
    dst = w.community(DST_URL, "pub")
    for h in publishers:
        dst.user(h)
        w.session(DST_URL, "pub", h)
    return dst


def clone(*extra) -> int:
    return cg.main(["--from", FROM, "--destination", TO, *map(str, extra)])


@pytest.fixture
def both(world):
    return world, lab(world), pub(world)


# ── arguments and sessions ────────────────────────────────────────────────────────────────


def test_arguments_split_from_the_right():
    a = cg.parse_args(
        ["--from", "https://h.org:8443:lab:g_v1", "--destination", "http://x:9:pub"]
    )
    assert (a.src_server, a.src_community, a.goal) == (
        "https://h.org:8443",
        "lab",
        "g_v1",
    )
    assert (a.dst_server, a.dst_community) == ("http://x:9", "pub")
    assert not a.check_links and not a.plan and a.wait_seconds == 600
    assert cg.parse_args(["--from", FROM, "--destination", TO, "--plan"]).plan
    assert cg.norm_url(" HTTPS://H.org/ ") == "https://h.org"


@pytest.mark.parametrize(
    "argv",
    [
        ["--from", "lab:g", "--destination", TO],
        ["--from", FROM, "--destination", "pub"],
        ["--from", FROM, "--destination", TO, "--check-links", "--plan"],
        [
            "--from",
            FROM,
            "--destination",
            TO,
            "--check-links",
            "--rewrite-url",
            "x.csv",
        ],
        ["--destination", TO],
        ["--from", FROM],
        [],
        ["--run", str(RUN), "--from", FROM],
        ["--run", str(RUN), "--destination", TO],
    ],
)
def test_arguments_refused(argv, capsys):
    with pytest.raises(SystemExit) as e:
        cg.parse_args(argv)
    assert e.value.code == 2


def test_arguments_with_a_run():
    a = cg.parse_args(["--run", str(RUN)])
    assert a.run == str(RUN) and a.src_ctx is None and a.dst_ctx is None
    assert a.src_server is None and a.goal is None and a.dst_community is None
    assert cg.parse_args(["--run", str(RUN), "--check-links"]).check_links
    assert cg.parse_args(["--run", str(RUN), "--plan"]).plan
    assert cg.parse_args(["--from", FROM, "--destination", TO]).run is None


def test_sessions_and_choosing_them(world):
    world.sessions.append(
        {
            "community": None,
            "handle": "root",
            "directory": "/nowhere",
            "user_context": "root",
        }
    )
    broken = world.session(SRC_URL, "lab", "ghost")
    (Path(broken["directory"]) / ".symposium" / "context.json").write_text("{not json")
    world.session(SRC_URL, "lab", "admin", server_level=True)
    world.session(SRC_URL, "lab", "reader", grants=("read",))
    world.session(DST_URL, "pub", "lyra")
    world.session(DST_URL, "pub", "vega", server_level=True)
    all_s = cg.sessions()
    assert {s["user_context"] for s in all_s} == {
        "lab/admin",
        "lab/reader",
        "pub/lyra",
        "pub/vega",
    }
    a = cg.parse_args(["--from", FROM, "--destination", TO])
    assert (
        cg.find_source(a, all_s)["handle"] == "reader"
    )  # a member before a server admin
    assert cg.find_destination(a, all_s, "lyra")["handle"] == "lyra"
    assert (
        cg.find_destination(a, all_s, "vega") is None
    )  # server-level: not a publisher
    assert cg.find_destination(a, all_s, "mia") is None
    assert cg.find_reader(a, all_s)["handle"] == "lyra"
    none = cg.parse_args(
        ["--from", f"{SRC_URL}:other:{G}", "--destination", f"{DST_URL}:other"]
    )
    with pytest.raises(cg.Stop) as e:
        cg.find_source(none, all_s)
    assert e.value.code == 1 and "other" in str(e.value)
    with pytest.raises(cg.Stop) as e:
        cg.find_reader(none, all_s)
    assert e.value.code == 1 and "use-community" in str(e.value)


def test_reachable_and_the_record_copy(world):
    src = lab(world)
    s = cg.sessions()[0]
    cg.reachable(s, "the source")
    assert cg.record_names(s) == {G, DATA, NOTE}
    assert cg.load(s, G)["artifact"]["type"] == "ResearchGoal"
    assert cg.load(s, "nothing") is None
    (cg.record_dir(s) / "stray.json").write_text("{}")
    assert set(cg.record_docs(s)) == {G, DATA, NOTE}
    src.down = True
    with pytest.raises(cg.Stop) as e:
        cg.reachable(s, "the source")
    assert e.value.code == 1 and "not reachable" in str(e.value)


# ── members ───────────────────────────────────────────────────────────────────────────────

SOURCE_USERS = {
    "users": [
        {"handle": "lyra"},
        {"handle": "vega"},
        {"handle": "old", "removed": "2026-01-01"},
        {"handle": "a.b"},
        {"handle": "2chris"},
    ],
    "server_users": ["root", "ndexbio-admin"],
}


@pytest.mark.parametrize(
    "docs,expected",
    [
        (
            {"lyra_x_v1": art("lyra_x_v1", "Data", "lyra")},
            {"lyra": (True, ["lyra_x_v1.published_by"])},
        ),
        (
            {
                "lyra_x_v1": art(
                    "lyra_x_v1", "Data", "lyra", authors=["vega", "Hall B", "et al."]
                )
            },
            {
                "lyra": (True, ["lyra_x_v1.published_by"]),
                "vega": (False, ["lyra_x_v1.authors"]),
            },
        ),
        (
            {"lyra_m_v1": art("lyra_m_v1", "Message", "lyra", recipients=["@vega"])},
            {
                "lyra": (True, ["lyra_m_v1.published_by"]),
                "vega": (False, ["lyra_m_v1.recipients"]),
            },
        ),
        (
            {
                "lyra_x_v1": art(
                    "lyra_x_v1",
                    "Data",
                    "lyra",
                    text="See @vega and [it](@lyra_y_v1), mail a@root.org",
                )
            },
            {
                "lyra": (True, ["lyra_x_v1.published_by"]),
                "vega": (False, ["lyra_x_v1.text"]),
            },
        ),
        (
            {
                "lyra_x_v1": art(
                    "lyra_x_v1",
                    "Data",
                    "lyra",
                    [{"name": "csv", "type": "Content", "note": "kept by @root"}],
                )
            },
            {
                "lyra": (True, ["lyra_x_v1.published_by"]),
                "root": (False, ["lyra_x_v1.csv.note"]),
            },
        ),
        (
            {"lyra_x_v1": art("lyra_x_v1", "Data", "lyra", authors=["old"])},
            {
                "lyra": (True, ["lyra_x_v1.published_by"]),
                "old": (False, ["lyra_x_v1.authors"]),
            },
        ),
        (
            {
                "lyra_x_v1": art(
                    "lyra_x_v1",
                    "Data",
                    "lyra",
                    authors=["ndexbio-admin", "@2chris"],
                    text="By @ndexbio-admin, @a.b and @2chris; thanks @vega. Not @old-x, "
                    "@root_y_v1, x@old.org or [C@@old]",
                )
            },
            {
                "lyra": (True, ["lyra_x_v1.published_by"]),
                "ndexbio-admin": (False, ["lyra_x_v1.authors", "lyra_x_v1.text"]),
                "2chris": (False, ["lyra_x_v1.authors", "lyra_x_v1.text"]),
                "a.b": (False, ["lyra_x_v1.text"]),
                "vega": (False, ["lyra_x_v1.text"]),
            },
        ),
        (
            {
                "lyra_x_v1": art("lyra_x_v1", "Data", "lyra"),
                "vega_y_v1": art("vega_y_v1", "Data", "vega", authors=["lyra"]),
            },
            {
                "lyra": (True, ["lyra_x_v1.published_by", "vega_y_v1.authors"]),
                "vega": (True, ["vega_y_v1.published_by"]),
            },
        ),
    ],
)
def test_the_members_the_source_states(docs, expected):
    refs = cg.collect_member_refs(docs, cg.Roster(SOURCE_USERS))
    assert {h: (e["publisher"], e["where"]) for h, e in refs.items()} == expected


def test_a_roster_with_no_member_finds_no_mention():
    assert cg.mentions(set()).findall("@lyra @ @x") == []


def dest(*users, server_users=()):
    out = []
    for handle, *rest in users:
        u = {
            "handle": handle,
            "registered": True,
            "removed": None,
            "roles": [{"role": "community-member"}],
        }
        for change in rest:
            u.update(change)
        out.append(u)
    return cg.Roster({"users": out, "server_users": list(server_users)})


PUBLISHER = {"publisher": True, "where": ["lyra_x_v1.published_by"]}
AUTHOR = {"publisher": False, "where": ["lyra_x_v1.authors"]}


# the source these rows are read against: root is its one server-level user
SOURCE = dest(("lyra",), ("vega",), server_users=["root"])
FOR_GOOD = "this makes the handle a community user there for good"


@pytest.mark.parametrize(
    "refs,users,sessions,need",
    [
        ({"lyra": PUBLISHER}, dest(), {}, "no account: an invite"),
        (
            {"lyra": PUBLISHER},
            dest(server_users=["lyra"]),
            {},
            "a server-level user there: a handle is either server-level or in communities",
        ),
        (
            {"lyra": PUBLISHER},
            dest(("lyra", {"registered": False})),
            {},
            "no active key: `/symposium rebind-key`",
        ),
        (
            {"lyra": PUBLISHER},
            dest(("lyra", {"roles": [{"role": "community-observer"}]})),
            {"lyra": 1},
            "without publish",
        ),
        ({"lyra": PUBLISHER}, dest(("lyra",)), {}, "no session on this machine"),
        (
            {"lyra": PUBLISHER},
            dest(("lyra", {"removed": "2026"})),
            {"lyra": 1},
            "retired",
        ),
        (
            {"vega": AUTHOR},
            dest(),
            {},
            "no account: an invite from the destination's community admin "
            "(`community-observer:`), then `/symposium setup`",
        ),
        (
            {"root": AUTHOR},
            dest(),
            {},
            "no account: an invite from the destination's community admin "
            "(`community-observer:`), then `/symposium setup`",
        ),
    ],
)
def test_what_the_destination_lacks(refs, users, sessions, need):
    [(handle, kind, where, got)] = cg.member_needs(refs, SOURCE, users, sessions)
    assert got.startswith(need)
    assert where == refs[handle]["where"][0]
    assert kind == ("server-level user" if handle == "root" else "community user")
    # joining a community settles the kind of a handle that is server-level in the source
    assert (FOR_GOOD in got) == (handle == "root")
    if users.kind(handle) == "server-level user":
        assert "invite" not in got  # the server refuses one: nothing puts this in place


def test_handles_the_destination_gate_resolves():
    # an author removed, without an active key, or a server-level user resolves
    refs = {"old": AUTHOR, "new": AUTHOR, "root": AUTHOR, "lyra": PUBLISHER}
    users = dest(
        ("old", {"removed": "2026"}),
        ("new", {"registered": False}),
        ("lyra",),
        server_users=["root"],
    )
    assert cg.member_needs(refs, SOURCE, users, {"lyra": 1}) == []
    # a user of another community is not one of this community's users
    assert cg.member_needs({"vega": AUTHOR}, SOURCE, dest(), {})[0][0] == "vega"
    # several at once, sorted, the places abbreviated past three
    many = {"publisher": False, "where": ["a", "b", "c", "d", "e"]}
    rows = cg.member_needs({"zed": AUTHOR, "abe": many}, SOURCE, dest(), {})
    assert [r[:2] for r in rows] == [
        ("abe", "not on the roster"),
        ("zed", "not on the roster"),
    ]
    assert rows[0][2] == "a, b, c (+2 more)"


NO_WRITES = {"use", "sync", "users", "graph"}


@pytest.mark.parametrize("mode", [["--check-links"], ["--plan"], []])
@pytest.mark.parametrize(
    "setup,row",
    [
        (lambda d, w: d.users.pop(1), "| vega |"),  # a publisher with no account
        (lambda d, w: d.users[1].update(registered=False), "no active key"),
        (
            lambda d, w: d.users[1].update(roles=[{"role": "community-observer"}]),
            "without publish",
        ),
        (
            lambda d, w: w.sessions.remove(
                next(s for s in w.sessions if s["user_context"] == "pub/vega")
            ),
            "no session on this machine",
        ),
        (lambda d, w: d.users[1].update(removed="2026"), "retired"),
        (
            lambda d, w: d.server_users.append(d.users.pop(1)["handle"]),
            "| vega | community user | vega_note_panel_v1.authors, "
            "vega_note_panel_v1.published_by | a server-level user there",
        ),
    ],
)
def test_preflight_stops_before_anything_is_written(world, capsys, mode, setup, row):
    lab(world)
    d = pub(world)
    setup(d, world)
    assert clone(*mode) == 1
    out = capsys.readouterr()
    assert row in out.err and "nothing was written" in out.err
    assert out.out == ""  # no CSV, no plan
    assert {a[0] for a, _ in world.log} <= NO_WRITES
    assert world.writes() == []


def test_an_author_without_an_account_stops_the_clone(world, capsys):
    src = lab(world)
    src.user("mia")
    src.record[NOTE]["artifact"]["authors"] = ["vega", "mia"]
    pub(world)
    assert clone("--plan") == 1
    err = capsys.readouterr().err
    assert "| handle | in the source | named in | needs |" in err
    assert f"| mia | community user | {NOTE}.authors | no account: an invite" in err
    assert "(`community-observer:`), then `/symposium setup`" in err


@pytest.mark.parametrize("mode", [["--check-links"], ["--plan"], []])
@pytest.mark.parametrize("here", ["community user", "server-level user"])
@pytest.mark.parametrize("there", ["community user", "server-level user"])
def test_a_handle_whose_kind_differs_is_named(world, capsys, mode, here, there):
    src, dst = lab(world), pub(world)
    for c, kind in ((src, here), (dst, there)):
        c.user("chris") if kind == "community user" else c.server_users.append("chris")
    src.record[NOTE]["artifact"]["authors"] = ["vega", "chris"]
    assert clone(*mode) == 0
    said = [
        line
        for line in capsys.readouterr().err.splitlines()
        if line.startswith("members:")
    ]
    assert said == (
        []
        if here == there
        else [
            f"members: @chris is a {here} in the source and a {there} in the destination: "
            "confirm they are the same person"
        ]
    )


def test_no_destination_session_names_the_community(world, capsys):
    lab(world)
    world.community(DST_URL, "pub").user("lyra")
    assert clone("--plan") == 1
    assert "no session on this machine for community 'pub'" in capsys.readouterr().err
    assert not [a for a, ctx in world.log if ctx and ctx.startswith("pub/")]


def test_the_roster_read_through_a_community_admins_session(world, capsys):
    lab(world)
    d = world.community(DST_URL, "pub")
    d.user("steward", role="community-admin")
    d.user("lyra")
    d.user("vega")
    world.session(DST_URL, "pub", "steward", grants=("read", "gate", "members"))
    assert clone("--plan") == 1
    err = capsys.readouterr().err
    assert err.count("no session on this machine: the clone runs on a machine") == 2


def test_everything_matching_goes_on_to_the_plan(both, capsys):
    assert clone("--plan") == 0
    out = capsys.readouterr().out
    assert "plan: 3 create, 0 supersede, 0 skip, 0 conflict" in out
    assert both[0].writes() == []


# ── the clone, end to end against the stand-in ───────────────────────────────────────────


def test_a_clone_keeps_names_and_publishers_and_converges(both, capsys):
    w, src, dst = both
    assert clone() == 0
    out = capsys.readouterr().out
    assert set(dst.record) == {G, DATA, NOTE}
    for name in (G, DATA, NOTE):
        assert (
            dst.record[name]["artifact"]["published_by"]
            == src.record[name]["artifact"]["published_by"]
        )
    publishes = [(a, ctx) for a, ctx in w.log if a[0] == "publish"]
    assert [ctx for _, ctx in publishes] == ["pub/lyra", "pub/lyra", "pub/vega"]
    [stored] = dst.files.values()
    assert stored["name"] == f"{DATA}.download.csv" and stored["created_by"] == "lyra"
    copy = dst.record[DATA]
    assert copy["objects"][0]["location"] == stored["citation"]
    assert stored["citation"] in copy["objects"][0]["access_method"]
    assert "second plan:    all skips" in out and "files verified: 1/1" in out
    # again: nothing to publish
    w.log.clear()
    assert clone() == 0
    assert w.writes() == []
    assert "plan: 0 create, 0 supersede, 3 skip, 0 conflict" in capsys.readouterr().out


def test_a_file_the_destination_holds_is_cited_where_it_is(both):
    w, src, dst = both
    held = dst.store("elsewhere.csv", b"gene,score\nBST2,0.91\n")
    assert clone() == 0
    assert dst.record[DATA]["objects"][0]["location"] == held["citation"]
    assert not [a for a in w.writes() if a[:2] == ["data", "put"]]


def test_new_source_versions_supersede_the_head(both, capsys):
    w, src, dst = both
    assert clone() == 0
    v2 = data_doc(
        "lyra_importer_panel_data_a_v2",
        next(iter(src.files.values())),
        description="Rows of the panel, corrected.",
        supersedes=[f"@{DATA}"],
        supersedes_rationale="Corrects the description.",
    )
    src.accept(v2)
    v3 = json.loads(json.dumps(v2))
    v3["artifact"].update(
        name="lyra_importer_panel_data_a_v3",
        description="Rows, final.",
        supersedes=["@lyra_importer_panel_data_a_v2"],
        supersedes_rationale="Final wording.",
    )
    src.accept(v3)
    capsys.readouterr()
    assert clone("--plan") == 0
    out = capsys.readouterr().out
    assert f"supersede  {DATA} with lyra_importer_panel_data_a_v2" in out
    assert "plan: 0 create, 2 supersede, 2 skip" in out
    assert clone() == 0
    got = dst.record["lyra_importer_panel_data_a_v3"]["artifact"]
    assert got["supersedes"] == ["@lyra_importer_panel_data_a_v2"]
    assert got["supersedes_rationale"] == "Final wording."
    assert dst.record["lyra_importer_panel_data_a_v2"]["artifact"]["supersedes"] == [
        f"@{DATA}"
    ]


def test_a_head_changed_by_hand_is_brought_back_in_line(both, capsys):
    w, src, dst = both
    assert clone() == 0
    hand = json.loads(json.dumps(dst.record[NOTE]))
    hand["artifact"].update(
        name="vega_note_panel_v2",
        text="Edited on the destination.",
        supersedes=[f"@{NOTE}"],
        supersedes_rationale="A local edit.",
    )
    dst.accept(hand)
    capsys.readouterr()
    assert clone() == 0
    out = capsys.readouterr().out
    assert (
        "supersede  vega_note_panel_v2 with vega_note_panel_v3: Brings vega_note_panel_v2 in line"
        in out
    )
    got = dst.record["vega_note_panel_v3"]["artifact"]
    assert got["text"] == src.record[NOTE]["artifact"]["text"]
    assert (
        got["supersedes"] == ["@vega_note_panel_v2"]
        and "text" in got["supersedes_rationale"]
    )


def test_a_stale_head_behind_new_source_versions(both, capsys):
    w, src, dst = both
    assert clone() == 0
    # the destination's copy of the note differs from the source, and the source moved on
    dst.record[NOTE]["artifact"]["text"] = "Stale."
    v2 = note_doc(
        "vega_note_panel_v2",
        text="Second.",
        supersedes=[f"@{NOTE}"],
        supersedes_rationale="Second.",
    )
    src.accept(v2)
    capsys.readouterr()
    assert clone("--plan") == 0
    out = capsys.readouterr().out
    assert f"supersede  {NOTE} with vega_note_panel_v2: Brings {NOTE} in line" in out


def test_a_reference_rewrite_alone_supersedes(both, tmp_path, capsys):
    w, src, dst = both
    other = w.community(SRC_URL, "elsewhere")
    other.accept(note_doc("lyra_note_far_v1", "lyra"))
    w.session(SRC_URL, "elsewhere", "lyra")
    url = f"{SRC_URL}/v1/communities/elsewhere/artifacts/lyra_note_far_v1"
    src.record[NOTE]["artifact"]["text"] = f"See {url}."
    rows = tmp_path / "links.csv"
    rows.write_text(f"original_url,proposed_url\n{url},https://first.example.org/x\n")
    assert clone("--rewrite-url", rows) == 0
    assert "https://first.example.org/x" in dst.record[NOTE]["artifact"]["text"]
    rows.write_text(f"original_url,proposed_url\n{url},https://second.example.org/x\n")
    capsys.readouterr()
    assert clone("--rewrite-url", rows) == 0
    assert (
        "https://second.example.org/x"
        in dst.record["vega_note_panel_v2"]["artifact"]["text"]
    )


def test_a_version_changed_only_in_which_target_version_it_cites(both, capsys):
    w, src, dst = both
    v2 = data_doc(
        "lyra_importer_panel_data_a_v2",
        next(iter(src.files.values())),
        description="Rows, again.",
        supersedes=[f"@{DATA}"],
        supersedes_rationale="Again.",
    )
    src.accept(v2)
    n2 = note_doc(
        "vega_note_panel_v2",
        text="Reads [the panel](@lyra_importer_panel_data_a_v2) with @lyra.",
        supersedes=[f"@{NOTE}"],
        supersedes_rationale="Cites the new rows.",
    )
    src.accept(n2)
    assert clone() == 0
    assert (
        "@lyra_importer_panel_data_a_v2"
        in dst.record["vega_note_panel_v2"]["artifact"]["text"]
    )
    capsys.readouterr()
    assert clone() == 0
    assert "plan: 0 create, 0 supersede, 3 skip" in capsys.readouterr().out


def test_a_source_reverting_to_earlier_content(both, capsys):
    w, src, dst = both
    first = src.record[NOTE]["artifact"]["text"]
    src.accept(
        note_doc(
            "vega_note_panel_v2",
            text="Changed.",
            supersedes=[f"@{NOTE}"],
            supersedes_rationale="x",
        )
    )
    src.accept(
        note_doc(
            "vega_note_panel_v3",
            text=first,
            supersedes=["@vega_note_panel_v2"],
            supersedes_rationale="Back.",
        )
    )
    assert clone() == 0
    assert dst.record["vega_note_panel_v3"]["artifact"]["text"] == first
    capsys.readouterr()
    assert clone() == 0
    assert "0 create, 0 supersede, 3 skip" in capsys.readouterr().out


def test_consolidation_is_copied_then_skipped(both, capsys):
    w, src, dst = both
    e2 = src.store("lyra_importer_panel_data_b_v1.download.csv", b"gene\nX\n")
    src.accept(data_doc("lyra_importer_panel_data_b_v1", e2))
    merged = data_doc(
        "lyra_importer_panel_data_ab_v1",
        None,
        description="A and B together.",
        supersedes=[f"@{DATA}", "@lyra_importer_panel_data_b_v1"],
        supersedes_rationale="Consolidates A and B.",
    )
    src.accept(merged)
    assert clone() == 0
    got = dst.record["lyra_importer_panel_data_ab_v1"]["artifact"]
    assert got["supersedes"] == [f"@{DATA}", "@lyra_importer_panel_data_b_v1"]
    capsys.readouterr()
    assert clone("--plan") == 0
    assert "0 create, 0 supersede, 5 skip" in capsys.readouterr().out


def test_a_consolidation_over_a_moved_head_is_a_conflict(both, capsys):
    w, src, dst = both
    e2 = src.store("lyra_importer_panel_data_b_v1.download.csv", b"gene\nX\n")
    src.accept(data_doc("lyra_importer_panel_data_b_v1", e2))
    assert clone() == 0
    # in the destination, A's head moves past the version the source consolidates
    moved = json.loads(json.dumps(dst.record[DATA]))
    moved["artifact"].update(
        name="lyra_importer_panel_data_a_v2",
        description="Moved.",
        supersedes=[f"@{DATA}"],
        supersedes_rationale="m",
    )
    dst.accept(moved)
    src.accept(
        data_doc(
            "lyra_importer_panel_data_ab_v1",
            None,
            supersedes=[f"@{DATA}", "@lyra_importer_panel_data_b_v1"],
            supersedes_rationale="Consolidates.",
        )
    )
    capsys.readouterr()
    assert clone("--plan") == 1
    assert (
        "which lyra_importer_panel_data_a_v2 already supersedes"
        in capsys.readouterr().out
    )


def test_cited_artifacts_and_a_multi_publisher_lineage(both):
    w, src, dst = both
    # vega revises lyra's data: one lineage, two publishers, each published by its own session
    v2 = data_doc(
        "vega_importer_panel_data_a_v2",
        next(iter(src.files.values())),
        publisher="vega",
        supersedes=[f"@{DATA}"],
        supersedes_rationale="Vega's revision.",
    )
    src.accept(v2)
    assert clone() == 0
    pubs = {a[1]: ctx for a, ctx in w.log if a[0] == "publish"}
    assert any(ctx == "pub/vega" and "vega_importer" in p for p, ctx in pubs.items())


# ── conflicts ─────────────────────────────────────────────────────────────────────────────


def conflict(capsys, needle):
    assert clone("--plan") == 1
    out = capsys.readouterr()
    assert needle in out.out, out.out + out.err
    assert "nothing was published" in out.err


def test_conflict_a_version_by_another_member(both, capsys):
    w, src, dst = both
    dst.user("mia")
    dst.accept(note_doc(NOTE, publisher="mia"))
    conflict(
        capsys, "was published by @mia, who published no version of it in the source"
    )


def test_conflict_a_destination_version_superseded_twice(both, capsys):
    w, src, dst = both
    assert clone() == 0
    for n in ("vega_note_panel_v2", "vega_note_panel_v3"):
        dst.accept(note_doc(n, supersedes=[f"@{NOTE}"], supersedes_rationale="x"))
    conflict(capsys, f"{NOTE} is superseded twice in the destination")


def test_conflict_a_source_artifact_superseded_twice(both, capsys):
    w, src, dst = both
    for n in ("vega_note_panel_v2", "vega_note_panel_v3"):
        src.accept(note_doc(n, supersedes=[f"@{NOTE}"], supersedes_rationale="x"))
    conflict(capsys, f"{NOTE} is superseded twice in the source")


def test_conflict_a_name_held_outside_the_lineage(both, capsys):
    w, src, dst = both
    dst.accept(note_doc("vega_note_panel_v2", text="Unrelated."))
    src.accept(
        note_doc(
            "vega_note_panel_v2",
            text="Next.",
            supersedes=[f"@{NOTE}"],
            supersedes_rationale="n",
        )
    )
    conflict(
        capsys,
        "vega_note_panel_v2 is held in the destination by an artifact outside its lineage",
    )


def test_conflict_a_name_without_a_version_suffix(both, capsys):
    w, src, dst = both
    src.accept(note_doc("vega_note_plain", text="One."))
    assert clone() == 0
    dst.record["vega_note_plain"]["artifact"]["text"] = "Edited."
    conflict(
        capsys, "vega_note_plain needs a next version, but its name has no _v<N> suffix"
    )


def test_conflict_a_file_name_taken_by_other_bytes(both, capsys):
    w, src, dst = both
    dst.store(f"{DATA}.download.csv", b"other bytes")
    conflict(capsys, "is taken in the destination by other bytes")


def test_conflict_a_planned_artifact_the_validator_refuses(both, capsys):
    w, src, dst = both
    del src.record[NOTE]["artifact"]["specification_version"]
    conflict(capsys, "invalid: vega_note_panel_v1:")


# ── applying the plan ─────────────────────────────────────────────────────────────────────


def test_a_rejection_stops_the_clone(both, capsys):
    w, src, dst = both
    dst.replies["lyra"] = ["reply from the gate: an older reply about something else"]
    dst.gate = "reject"
    assert clone() == 2
    out = capsys.readouterr()
    assert f"the gate rejected {G}" in out.err and "published:      0 of 3" in out.out


def test_no_gate_decision_in_time(both, capsys):
    w, src, dst = both
    dst.gate = "silent"
    assert cg.main(["--from", FROM, "--destination", TO, "--wait-seconds", "12"]) == 2
    assert "no gate decision on" in capsys.readouterr().err
    assert w.now >= 12


def test_a_head_moved_since_the_plan(both, capsys, monkeypatch):
    w, src, dst = both
    assert clone() == 0
    src.accept(
        note_doc(
            "vega_note_panel_v2",
            text="Next.",
            supersedes=[f"@{NOTE}"],
            supersedes_rationale="n",
        )
    )
    real = cg.planned

    def then_moved(ctx):
        p = real(ctx)
        dst.accept(
            note_doc(
                "vega_note_panel_vx_v1",
                text="x",
                supersedes=[f"@{NOTE}"],
                supersedes_rationale="x",
            )
        )
        return p

    monkeypatch.setattr(cg, "planned", then_moved)
    capsys.readouterr()
    assert clone() == 2
    assert f"{NOTE} moved since the plan" in capsys.readouterr().err


def test_a_name_published_since_the_plan(both, capsys, monkeypatch):
    w, src, dst = both
    real = cg.planned

    def then_taken(ctx):
        p = real(ctx)
        dst.accept(goal_doc())
        return p

    monkeypatch.setattr(cg, "planned", then_taken)
    assert clone() == 2
    assert f"{G} is in the destination already" in capsys.readouterr().err


def test_a_publish_refused_and_a_file_stored_wrong(both, capsys):
    w, src, dst = both
    w.publish_fails = True
    assert clone() == 2
    assert "refused by publish's own check" in capsys.readouterr().err
    w.publish_fails = False
    w.put_sha = "0" * 64
    assert clone() == 2
    assert "stored with sha256 " + "0" * 64 in capsys.readouterr().err


def test_a_rerun_resumes_after_a_stop(both, capsys):
    w, src, dst = both
    dst.gate = "silent"
    assert cg.main(["--from", FROM, "--destination", TO, "--wait-seconds", "5"]) == 2
    dst.gate = "accept"
    assert clone() == 0
    assert set(dst.record) == {G, DATA, NOTE}


def test_wait_for_decision_polls_until_accepted(world):
    s = world.session(DST_URL, "pub", "lyra")
    dst = world.community(DST_URL, "pub")
    calls = []

    def later(seconds):
        calls.append(seconds)
        dst.accept(goal_doc())

    cg.sleep = later
    cg.wait_for_decision(s, G, 60, set())
    assert calls == [cg.POLL]


def test_verification_finds_a_difference(both, capsys):
    w, src, dst = both

    def alter(doc):
        doc["artifact"]["title"] = "Altered by the gate"

    dst.on_accept = alter
    assert clone() == 3
    out = capsys.readouterr().out
    assert "second plan:    3 not skipped" in out


def test_verification_finds_a_file_that_differs(both, capsys, monkeypatch):
    w, src, dst = both
    real = w.answer

    def corrupt(args, ctx):
        if args[:2] == ["data", "verify"]:
            return 1, "sha256 mismatch"
        return real(args, ctx)

    monkeypatch.setattr(w, "answer", corrupt)
    assert clone() == 3
    out = capsys.readouterr().out
    assert "files verified: 0/1" in out and "sha256 mismatch" in out


def test_the_report_before_any_plan():
    assert (
        cg.report(
            {"published": [], "planned": 0, "skipped": 0, "second": None, "files": {}}
        )
        is False
    )


# ── references ────────────────────────────────────────────────────────────────────────────


def links_csv(capsys) -> tuple[list, str]:
    assert clone("--check-links") == 0
    out = capsys.readouterr()
    return out.out.splitlines(), out.err


def test_check_links_header_only(both, capsys):
    rows, err = links_csv(capsys)
    assert rows == ["original_url,proposed_url"]
    assert "0 reference(s) listed" in err


def test_check_links_lists_what_cannot_be_rewritten(both, capsys):
    w, src, dst = both
    other = w.community(SRC_URL, "elsewhere")
    other.accept(note_doc("lyra_note_far_v1", "lyra"))
    w.session(SRC_URL, "elsewhere", "lyra")
    src.accept(
        note_doc("lyra_note_outside_v1", "lyra", serves="lyra_principal_other_goal_v1")
    )
    far = f"{SRC_URL}/v1/communities/elsewhere/artifacts/lyra_note_far_v1"
    inside = f"{SRC_URL}/v1/communities/lab/artifacts/{DATA}"
    broken = f"{SRC_URL}/v1/communities/lab/artifacts/lyra_nothing_panel_data_a_v1"
    unknown = f"{SRC_URL}/v1/communities/nobody/artifacts/lyra_x_v1"
    held = dst.store("held.csv", b"held")
    src.store("held_src.csv", b"held")
    lone = src.store("lone.csv", b"lone")
    src.record[NOTE]["artifact"]["text"] = (
        f"[o](@lyra_note_outside_v1) [x](@lyra_importer_panel_data_b_v1) [z](@lyra_zzz_q_v1) "
        f"@nobody_here {far}, {inside}. {broken} {unknown} {SRC_URL}/docs/page "
        f"http://localhost:9999/x {next(c for c, e in src.files.items() if e['name'] == 'held_src.csv')} "
        f"{lone['citation']} symposium-data:{uuid.uuid4()}@v1"
    )
    rows, err = links_csv(capsys)
    listed = dict(r.split(",", 1) for r in rows[1:])
    assert (
        listed["@lyra_note_outside_v1"] == "@lyra_note_outside_v1"
    )  # outside, not in pub
    assert (
        f"{DST_URL}/v1/communities/pub/artifacts/lyra_importer_panel_data_a_v1"
        == listed[broken]
    )
    assert listed[far].endswith("/pub/artifacts/lyra_note_far_v1")
    assert listed[f"{SRC_URL}/docs/page"] == f"{DST_URL}/docs/page"
    assert listed["http://localhost:9999/x"] == "http://localhost:9999/x"
    assert listed[lone["citation"]] == lone["citation"]
    assert inside not in listed  # in the graph: rewritten automatically
    assert f"auto: {inside} -> {DST_URL}/v1/communities/pub/artifacts/{DATA}" in err
    assert "auto: symposium-data:" in err and held["citation"] in err
    assert "BROKEN in the source, nothing named lyra_importer_panel_data_b_v1" in err
    assert "no correction found" in err
    assert "no session on this machine for nobody" in err
    assert "@nobody_here in prose is not a citation" in err
    assert "a data-file citation no session here can read" in err
    # the outside artifact, once it is in pub, lands
    dst.accept(note_doc("lyra_note_outside_v1", "lyra"))
    dst.accept(note_doc("lyra_note_far_v1", "lyra"))
    rows, err = links_csv(capsys)
    assert "@lyra_note_outside_v1" not in dict(r.split(",", 1) for r in rows[1:])


def test_a_clone_needs_the_csv_for_what_it_cannot_rewrite(both, tmp_path, capsys):
    w, src, dst = both
    src.record[NOTE]["artifact"]["text"] = "See http://localhost:9999/x"
    assert clone() == 1
    assert "run --check-links" in capsys.readouterr().err
    rows = tmp_path / "links.csv"
    rows.write_text("original_url,proposed_url\nhttp://elsewhere/x,y\n")
    assert clone("--rewrite-url", rows) == 1
    assert "with no row in --rewrite-url" in capsys.readouterr().err
    rows.write_text(
        "original_url,proposed_url\nhttp://localhost:9999/x,https://kept.example.org/x\n"
    )
    assert clone("--rewrite-url", rows) == 0
    assert "https://kept.example.org/x" in dst.record[NOTE]["artifact"]["text"]


def test_rewrites_that_do_not_resolve(both, tmp_path, capsys):
    w, src, dst = both
    gone = f"{SRC_URL}/v1/communities/lab/artifacts/lyra_gone_v1"
    lone = src.store("lone.csv", b"lone")
    src.record[NOTE]["artifact"]["text"] = (
        f"[x](@lyra_zzz_q_v1) {gone} {lone['citation']}"
    )
    rows = tmp_path / "links.csv"
    rows.write_text(
        "original_url,proposed_url\n"
        "@lyra_zzz_q_v1,@lyra_nowhere_v1\n"
        f"{gone},{DST_URL}/v1/communities/pub/artifacts/lyra_gone_v1\n"
        f"{lone['citation']},symposium-data:{uuid.uuid4()}@v1\n"
    )
    assert clone("--rewrite-url", rows) == 1
    err = capsys.readouterr().err
    assert "no artifact or member lyra_nowhere_v1 in pub" in err
    assert "no lyra_gone_v1 in pub or this copy" in err
    assert "no such file in pub" in err


def test_read_rewrites(tmp_path):
    f = tmp_path / "r.csv"
    f.write_text("original_url,proposed_url\na,b\n\n , \nc,d\n".replace(" , \n", ""))
    assert cg.read_rewrites(str(f)) == {"a": "b", "c": "d"}
    f.write_text("from,to\na,b\n")
    with pytest.raises(cg.Stop):
        cg.read_rewrites(str(f))
    f.write_text("original_url,proposed_url\na\n")
    with pytest.raises(cg.Stop) as e:
        cg.read_rewrites(str(f))
    assert "line 2" in str(e.value)


def test_rewriter_and_text_helpers():
    rw = cg.Rewriter(SRC_URL)
    rw.urls[f"{SRC_URL}/x"] = "https://d.org/x"
    rw.literal["symposium-data:a"] = "symposium-data:b"
    rw.addrs["lyra_a_v1"] = "lyra_b_v1"
    doc = {
        "t": [
            f"see {SRC_URL}/x. @lyra_a_v1 @lyra_a_v12 symposium-data:a in lab, lab_x, "
            "https://kept.org/communities/lab/y",
            3,
        ]
    }
    assert rw.doc(doc) == {
        "t": [
            "see https://d.org/x. @lyra_b_v1 @lyra_a_v12 symposium-data:b in lab, lab_x, "
            "https://kept.org/communities/lab/y",
            3,
        ]
    }
    assert cg.split_url("http://a/b).") == ("http://a/b)", ".")
    assert cg.server_url_re("HTTP://h:1/").fullmatch("https://h:1/v1/communities/x")
    names = {"lyra_analyst_panel_v1", "lyra_reader_panel_v1", "lyra_reader_other_v1"}
    assert (
        cg.role_twin("lyra_critic_other_v1", {"lyra"}, names) == "lyra_reader_other_v1"
    )
    assert cg.role_twin("lyra_critic_panel_v1", {"lyra"}, names) is None  # two twins
    assert cg.role_twin("vega_x_v1", {"lyra"}, names) is None
    assert cg.role_twin("lyra_x", {"lyra"}, names) is None
    assert cg.replace_text({"a": ["x1", 2]}, "x", "y") == {"a": ["y1", 2]}
    doc = {"artifact": {"name": "a_v1", "text": "@b_v1 @b_v10 @a_v1"}}
    assert cg.links(doc, {"a_v1", "b_v1", "c_v1"}) == {"b_v1"}


@pytest.mark.parametrize("name", ["lab", "Data", "lyra"])
def test_a_community_name_in_text_is_kept(world, name):
    """A source community named as a common word, an artifact type or a member's handle: its
    name in text is copied as written, and an artifact URL still names the destination."""
    lab(world)
    src = world.communities.pop((SRC_URL, "lab"))
    src.name = name
    world.communities[(SRC_URL, name)] = src
    world.sessions.clear()
    for handle in ("lyra", "vega"):
        world.session(SRC_URL, name, handle)
    dst = pub(world)
    text = f"Processed in the {name}; {name} rows, from {name}."
    url = "{}/v1/communities/{}/artifacts/" + DATA
    src.record[NOTE]["artifact"]["text"] = f"{text} See {url.format(SRC_URL, name)}"
    source = ["--from", f"{SRC_URL}:{name}:{G}", "--destination", TO]
    assert cg.main(source) == 0
    for copied, doc in src.record.items():
        for key in ("type", "published_by", "authors", "title"):
            assert dst.record[copied]["artifact"].get(key) == doc["artifact"].get(key)
    copy = dst.record[NOTE]["artifact"]["text"]
    assert copy == f"{text} See {url.format(DST_URL, 'pub')}"


def test_addresses_read_every_place():
    doc = art(
        "lyra_x_v1",
        "Analysis",
        "lyra",
        [
            {"name": "g", "type": "Ground", "citation": "@lyra_g_v1.text"},
            {
                "name": "c",
                "type": "Content",
                "smiles": "C[C@@H](O)N",
                "mail": "a@b.org",
            },
        ],
        inputs=["@lyra_in_v1"],
        produced_by="@lyra_an_v1",
        text="[it](@lyra_cited_v1) and @lyra_bare_v1, by @ndexbio-admin. (see @x-y])",
    )
    got = {a for _, a in cg.addresses(doc)}
    assert {
        "@lyra_in_v1",
        "@lyra_an_v1",
        "@lyra",
        "@lyra_g_v1.text",
        "@lyra_cited_v1",
        "@lyra_bare_v1",
        "@ndexbio-admin",
    } <= got
    assert not any("@H" in a or "@b" in a or "@x" in a for a in got)
    assert "@ndexbio" not in got


def test_refs_without_a_destination_session():
    a = cg.parse_args(["--from", FROM, "--destination", TO])
    refs = cg.Refs(a, {}, set(), [], None)
    assert refs.unconfirmed().startswith("not confirmed") and not refs.lands("x")
    assert refs.community_names("lab") is None


# ── lineages, rendering, names ────────────────────────────────────────────────────────────


def test_source_lineages():
    docs = {
        "a_v1": art("a_v1", "Data", "a"),
        "a_v2": art("a_v2", "Data", "a", supersedes=["@a_v1"]),
        "b_v1": art("b_v1", "Data", "a", supersedes=["@outside_v1"]),
        "c_v1": art("c_v1", "Data", "a", supersedes=["@a_v2", "@b_v1"]),
    }
    lineages, of, conflicts = cg.source_lineages(list(docs), docs)
    assert [(x["first"], x["versions"], x["consolidates"]) for x in lineages] == [
        ("a_v1", ["a_v1", "a_v2"], []),
        ("b_v1", ["b_v1"], []),
        ("c_v1", ["c_v1"], ["a_v2", "b_v1"]),
    ]
    assert of["a_v2"]["first"] == "a_v1" and conflicts == []
    assert cg.supersedes_roots(art("x", "Data", "a", supersedes=["@a_v1.part", 3])) == [
        "a_v1"
    ]


def test_destination_chains():
    docs = {
        "a_v1": art("a_v1", "Data", "a"),
        "a_v2": art("a_v2", "Data", "a", supersedes=["@a_v1"]),
        "m_v1": art("m_v1", "Data", "a", supersedes=["@a_v2", "@b_v1"]),
    }
    sup = {"a_v1": ["a_v2"], "a_v2": ["m_v1"]}
    assert cg.dest_chain("a_v1", docs, sup) == (["a_v1", "a_v2"], None)
    assert cg.dest_chain("z_v1", docs, sup) == ([], None)
    chain, problem = cg.dest_chain("a_v1", docs, {"a_v1": ["a_v2", "a_v3"]})
    assert chain == ["a_v1"] and "superseded twice" in problem


def test_next_names_and_comparison():
    assert cg.next_name("a_v1", {"a_v1", "a_v2"}) == "a_v3"
    assert cg.next_name("plain", set()) is None
    one = art(
        "a_v2",
        "Data",
        "a",
        supersedes=["@a_v1"],
        text="[x](@b_v3) https://h/v1/communities/c/artifacts/b_v3",
    )
    two = art(
        "a_v9", "Data", "a", text="[x](@b_v1) https://h/v1/communities/c/artifacts/b_v1"
    )
    first = {"b_v1": "b_v1", "b_v3": "b_v1"}
    assert cg.comparable(one, first) == cg.comparable(two, first)
    assert cg.comparable(one, {}) != cg.comparable(two, {})
    three = art("a_v1", "Data", "a", [{"name": "o", "x": 1}], title="t")
    four = art("a_v1", "Data", "a", [{"name": "o", "x": 2}], title="u")
    four["relationships"] = [{"r": 1}]
    assert cg.differing(cg.comparable(three, {}), cg.comparable(four, {})) == [
        "title",
        "object o",
        "relationships",
    ]


def test_the_source_graph_must_resolve(world, capsys):
    src = lab(world)
    pub(world)
    assert (
        cg.main(
            [
                "--from",
                f"{SRC_URL}:lab:lyra_principal_nothing_goal_v1",
                "--destination",
                TO,
            ]
        )
        == 1
    )
    assert "source graph: no artifact named" in capsys.readouterr().err
    src.record[NOTE]["artifact"]["inputs"] = ["@lyra_missing_v1"]
    assert clone() == 1
    assert "unresolved addresses" in capsys.readouterr().err


def test_a_graph_artifact_missing_from_the_copy(world, monkeypatch):
    lab(world)
    s = cg.sessions()[0]
    cg.reachable(s, "the source")
    (cg.record_dir(s) / f"{NOTE}.json").unlink()
    real = world.answer

    def graph_with_note(args, ctx):
        code, out = real(args, ctx)
        if args[0] == "graph":
            g = json.loads(out)
            g["artifacts"].append({"name": NOTE, "created": "2099"})
            return code, g
        return code, out

    monkeypatch.setattr(world, "answer", graph_with_note)
    a = cg.parse_args(["--from", FROM, "--destination", TO])
    with pytest.raises(cg.Stop) as e:
        cg.read_graph(a, s)
    assert "not in the source copy of the record" in str(e.value)


# ── the real seams ────────────────────────────────────────────────────────────────────────


def test_run_calls_the_skill(tmp_path, monkeypatch):
    script = tmp_path / "main.py"
    script.write_text(
        "import json, sys\n"
        "args = sys.argv[1:]\n"
        "print(json.dumps(args) if args[0] != 'text' else 'not json')\n"
        "sys.exit(3 if args[0] == 'fail' else 0)\n"
    )
    monkeypatch.setattr(cg, "MAIN", script)
    assert json.loads(cg.run(["use"], "lab/lyra").stdout) == [
        "use",
        "--user-context=lab/lyra",
    ]
    assert cg.run(["fail"], check=False).returncode == 3
    with pytest.raises(cg.Stop) as e:
        cg.run(["fail"])
    assert e.value.code == 2 and "exit 3" in str(e.value)
    with pytest.raises(cg.Stop) as e:
        cg.run_json(["text"])
    assert "did not print JSON" in str(e.value)
    assert cg.clock() > 0
    cg.sleep(0)
    assert cg.workdir().is_dir()


# ── the guide, and the path to it ─────────────────────────────────────────────────────────

SKILL_DIR = REPO / "skills" / "symposium"
SKILL_MD = (SKILL_DIR / "SKILL.md").read_text()
GUIDE = (SKILL_DIR / "reference" / "CLONE.md").read_text()
FLAT = " ".join(GUIDE.split())


def test_a_request_to_copy_a_goal_leads_to_the_guide():
    description = re.search(r"^description: (.*)$", SKILL_MD, re.M).group(1)
    assert "copy, clone or promote a research goal" in description
    assert len(description) <= 1024
    row = next(
        line
        for line in SKILL_MD.splitlines()
        if line.startswith("| Copy, clone or promote")
    )
    assert "[`reference/CLONE.md`](reference/CLONE.md)" in row
    whole = next(
        line
        for line in SKILL_MD.splitlines()
        if "export and import a whole community" in line
    )
    assert "README.md" in whole
    command = next(
        line for line in SKILL_MD.splitlines() if line.startswith("| `clone ")
    )
    assert "reference/CLONE.md" in command
    assert "reference/CLONE.md" in (SKILL_DIR / "README.md").read_text()


def test_the_guide_restates_the_request_and_names_every_flag():
    assert FLAT.startswith(
        "# Cloning a goal to another community Read this when the user asks to copy, clone or "
        "promote a research goal"
    )
    assert "use export and import" in FLAT
    script = (SKILL_DIR / "scripts" / "clone_goal.py").read_text()
    flags = set(re.findall(r'add_argument\(\s*"(--[a-z-]+)"', script))
    assert flags == {
        "--run",
        "--from",
        "--destination",
        "--check-links",
        "--plan",
        "--rewrite-url",
        "--wait-seconds",
    }
    for flag in flags:
        assert flag in FLAT, flag
    steps = re.findall(r"^## (\d)\. ", GUIDE, re.M)
    assert steps == ["1", "2", "3", "4"]


def test_the_guide_gives_every_member_outcome():
    for outcome in (
        "a publisher joins with `community-member:*`",
        "joins with `community-observer:`",
        "root invites them as `server-admin` instead",
        "a publisher who is retired there, or a server-level user there",
        "**A `members:` line (stderr):**",
        "text is copied as written",
    ):
        assert outcome in FLAT, outcome


# ── the source and the destination chosen with the goal chooser ───────────────────────────


def chosen(community, user_context, goals=None, **extra):
    entry = {"community": community, "new": False, "user_context": user_context}
    if goals is None:
        entry.update(goals_scope="none", goals=[])
    else:
        entry.update(
            goals_scope="chosen",
            goals=[{"name": g, "title": "", "created": "2026-01-01"} for g in goals],
        )
    entry.update(extra)
    return entry


def choose(w, source=None, destination=None):
    """The two responses the goal chooser hands the clone."""
    w.responses[cg.SOURCE_SITE] = (
        0,
        {
            "call_site": cg.SOURCE_SITE,
            "status": "captured",
            "communities": [source or chosen("lab", "lab/lyra", [G])],
        },
    )
    w.responses[cg.DESTINATION_SITE] = (
        0,
        {
            "call_site": cg.DESTINATION_SITE,
            "status": "captured",
            "communities": [destination or chosen("pub", "pub/lyra")],
        },
    )


def captured(site, *communities):
    return (
        0,
        {"call_site": site, "status": "captured", "communities": list(communities)},
    )


def test_read_choices_gives_each_side_and_its_server(both):
    w, _, _ = both
    choose(w)
    a = cg.parse_args(["--run", str(RUN)])
    cg.resolve_sides(a, cg.sessions())
    assert (a.src_community, a.goal, a.src_ctx["user_context"]) == (
        "lab",
        G,
        "lab/lyra",
    )
    assert (a.dst_community, a.dst_ctx["user_context"]) == ("pub", "pub/lyra")
    assert (a.src_server, a.dst_server) == (cg.norm_url(SRC_URL), cg.norm_url(DST_URL))


@pytest.mark.parametrize(
    "site, response, needle",
    [
        (
            cg.SOURCE_SITE,
            (1, {"error": "the response cannot be read"}),
            "refuses the response",
        ),
        (cg.SOURCE_SITE, (1, "not json"), "refuses the response"),
        (cg.DESTINATION_SITE, None, "no response"),
        (
            cg.SOURCE_SITE,
            (0, {"call_site": cg.SOURCE_SITE, "status": "cancelled"}),
            "cancelled",
        ),
        (cg.SOURCE_SITE, captured(cg.SOURCE_SITE), "0 communities chosen"),
        (
            cg.DESTINATION_SITE,
            captured(
                cg.DESTINATION_SITE,
                chosen("pub", "pub/lyra"),
                chosen("pub", "pub/vega"),
            ),
            "2 communities chosen",
        ),
        (
            cg.DESTINATION_SITE,
            captured(
                cg.DESTINATION_SITE,
                {"community": "fresh", "new": True, "goals_scope": "none", "goals": []},
            ),
            "is to be created",
        ),
        (
            cg.SOURCE_SITE,
            captured(cg.SOURCE_SITE, chosen("lab", "lab/lyra", [])),
            "0 goals chosen",
        ),
        (
            cg.SOURCE_SITE,
            captured(cg.SOURCE_SITE, chosen("lab", "lab/lyra", [G, "lyra_other_v1"])),
            "2 goals chosen",
        ),
        (
            cg.SOURCE_SITE,
            captured(cg.SOURCE_SITE, chosen("lab", "lab/lyra", goals_scope="every")),
            "0 goals chosen",
        ),
        (
            cg.DESTINATION_SITE,
            captured(cg.DESTINATION_SITE, chosen("pub", "pub/nobody")),
            "holds no session 'pub/nobody'",
        ),
    ],
)
def test_a_choice_the_clone_refuses(both, capsys, site, response, needle):
    w, _, _ = both
    choose(w)
    if response is None:
        del w.responses[site]
    else:
        w.responses[site] = response
    for mode in (["--check-links"], ["--plan"], []):
        assert cg.main(["--run", str(RUN), *mode]) == 1
        err = capsys.readouterr().err
        assert site in err and needle in err, err
    assert w.writes() == []


def test_a_clone_from_the_chosen_sessions(both, capsys):
    w, src, dst = both
    w.session(SRC_URL, "lab", "vega")
    dst.user("steward", role="community-admin")
    w.session(DST_URL, "pub", "steward", grants=("read", "gate"))
    choose(
        w,
        source=chosen("lab", "lab/vega", [G]),
        destination=chosen("pub", "pub/steward"),
    )
    assert cg.main(["--run", str(RUN)]) == 0
    reads = {(a[0], ctx) for a, ctx in w.log if a[0] in ("graph", "sync")}
    assert ("graph", "lab/vega") in reads and ("graph", "lab/lyra") not in reads
    assert ("sync", "pub/steward") in reads
    assert set(dst.record) == set(src.record)
    publishers = {ctx for a, ctx in w.log if a[0] == "publish"}
    assert publishers == {"pub/lyra", "pub/vega"}


def test_the_same_community_is_refused_in_either_form(world, capsys):
    lab(world)
    world.session(SRC_URL, "lab", "vega")
    message = (
        f"cannot clone the goal into the same community it is in: lab on {SRC_URL}"
    )
    assert cg.main(["--from", FROM, "--destination", f"{SRC_URL}/:LAB"]) == 1
    assert message in capsys.readouterr().err
    choose(
        world,
        source=chosen("lab", "lab/lyra", [G]),
        destination=chosen("lab", "lab/vega"),
    )
    assert cg.main(["--run", str(RUN), "--plan"]) == 1
    assert "cannot clone the goal into the same community it is in: lab on" in (
        capsys.readouterr().err
    )
    assert world.writes() == []
    assert [a[0] for a, _ in world.log if a[0] not in ("use", "goal-chooser")] == []


def test_the_guide_chooses_both_sides_with_the_goal_chooser():
    import goal_chooser

    schema = goal_chooser.load_schema(
        SKILL_DIR / "reference", "goal_chooser_request_schema.json"
    )
    requests = [
        json.loads(" ".join(line.strip() for line in block.splitlines()))
        for block in re.findall(r"```json\n(.*?)```", GUIDE, re.S)
    ]
    assert [r["call_site"] for r in requests] == [cg.SOURCE_SITE, cg.DESTINATION_SITE]
    for r in requests:
        assert goal_chooser.faults(r, schema, schema) == [], r
    source, destination = requests
    assert source["goals_per_community"] == "exactly_one" and "skill" not in source
    assert destination["goals_per_community"] == "none"
    assert source["communities"] == destination["communities"] == "exactly_one"
    assert not source["new_community"] and not destination["new_community"]
    assert (
        "/symposium run start --skill symposium --short-name clone --pool "
        "--retain-unfinished 1" in FLAT
    )
    for site in (cg.SOURCE_SITE, cg.DESTINATION_SITE):
        assert f"<path>/goal_chooser.{site}.request.json" in FLAT
        assert f"<path>/goal_chooser.{site}.response.json" in FLAT
    assert (
        "goal-chooser capture --skill symposium --call-site symposium.clone.source"
        in FLAT
    )
    assert "goal-chooser response --skill symposium" in FLAT
    commands = re.findall(r"`/symposium clone [^`]*`", FLAT)
    assert len(commands) == 3 and all("--run <path>" in c for c in commands), commands
    assert FLAT.count("<path>/clone-links.csv") >= 3
    before = FLAT.split("## 1. Check the members")[0]
    clone_step = FLAT.split("## 3. Clone")[1].split("## 4.")[0]
    assert "gate --watch" not in before and "gate --watch" in clone_step
    assert "only into another community" in FLAT


@pytest.mark.parametrize("check", [True, False])
@pytest.mark.parametrize(
    "said", ['{"error": "The key is shut."}', "session: s\n! The key is shut."]
)
def test_a_key_that_cannot_be_opened_stops_the_clone(
    tmp_path, monkeypatch, check, said
):
    script = tmp_path / "main.py"
    script.write_text(f"import sys\nprint({said!r})\nsys.exit(4)\n")
    monkeypatch.setattr(cg, "MAIN", script)
    with pytest.raises(cg.Stop) as e:
        cg.run(["sync"], "lab/lyra", check=check)
    assert e.value.code == 2 and str(e.value) == "lab/lyra: The key is shut."
