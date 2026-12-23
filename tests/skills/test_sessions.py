"""The skill's sessions: every agent session's directory is kept under
`~/.symposium/`; `/symposium use` chooses this agent session's current one, kept per agent
process (its PID and start time), and lists them all; `--user-context` names the session of
one command; `/symposium agent-session` reports the agent process; each command finds its
session; the paths a caller gives stay the caller's. On a temporary `~/.symposium/` and an
injected process table, with no server."""

import json
import sys
from pathlib import Path

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))

from agent_process import AgentProcess, Process  # noqa: E402
from sessions import SessionError, Sessions  # noqa: E402


class Table:
    """An injected process table: two agents (pids 200 and 400), each starting a shell."""

    def __init__(self):
        self.rows = {
            1: Process(1, 0, "boot", "init"),
            200: Process(200, 1, "a1", "agent"),
            300: Process(300, 200, "s1", "zsh"),
            400: Process(400, 1, "a2", "agent"),
            500: Process(500, 400, "s2", "bash"),
        }

    def get(self, pid):
        return self.rows.get(pid)


@pytest.fixture
def root(tmp_path) -> Path:
    return tmp_path / "home" / ".symposium"


@pytest.fixture
def caller(tmp_path) -> Path:
    directory = tmp_path / "anywhere"
    directory.mkdir()
    return directory


@pytest.fixture
def table() -> Table:
    return Table()


def agent_session(root, caller, table, shell: int) -> Sessions:
    """The skill as run by one agent session: its commands start in that agent's shell."""
    return Sessions(root, caller, AgentProcess(table, windows=False, start=shell))


MEMBER = {"publish": None, "read": ["*"], "write": ["*"], "manage": []}
ROOT_GRANTS = {"gate": None, "members": None, "export": None, "communities": None}


def session(root: Path, *parts, handle: str, grants=None, url="", server_id="") -> Path:
    """A session as setup, bootstrap or admin-config leaves it: its directory and its context,
    with the access `access` cached. A session under `admin/` is a server-level user's."""
    directory = root.joinpath(*parts)
    (directory / ".symposium").mkdir(parents=True, exist_ok=True)
    server_level = parts[0] == "admin"
    community = parts[1] if len(parts) > 1 and parts[1] != "admin" else None
    context = {
        "community": community,
        "handle": handle,
        "home": None if server_level else community,
        "data-server-url": url,
        "server_id": server_id,
    }
    if grants is not None:
        context["access"] = {"roles": [], "context": {"grants": grants}}
    (directory / ".symposium" / "context.json").write_text(json.dumps(context))
    return directory


def test_setup_and_bootstrap_make_their_sessions_from_their_files(root, caller, table):
    (caller / "community.json").write_text(json.dumps({"community": "demo"}))
    (caller / "lyra.invite").write_text(
        json.dumps({"community": "demo", "handle": "lyra"})
    )
    sessions = agent_session(root, caller, table, 300)
    directory = sessions.place("admin-config", ["--handle", "a"])[0]
    assert directory == root / "admin" / "admin" / "a"
    session(root, "admin", "admin", "a", handle="a", grants=ROOT_GRANTS)
    directory, _, rest = sessions.place(
        "bootstrap", ["--community-file", "community.json"]
    )
    assert directory == root / "admin" / "demo" / "a" and directory.is_dir()
    # the caller's path, and the machine's only server-level user
    assert rest == ["--community-file", str(caller / "community.json"), "--handle", "a"]
    directory, _, rest = sessions.place("setup", ["--invite-file", "lyra.invite"])
    assert directory == root / "member" / "demo" / "lyra" and directory.is_dir()
    assert rest == ["--invite-file", str(caller / "lyra.invite")]
    # a server-level invite: that user's server-wide session; use-community: a community's
    (caller / "ana.invite").write_text(json.dumps({"community": None, "handle": "ana"}))
    directory, _, _ = sessions.place("setup", ["--invite-file", "ana.invite"])
    assert directory == root / "admin" / "admin" / "ana"
    directory, _, rest = sessions.place("use-community", ["demo", "--handle", "ana"])
    assert directory == root / "admin" / "demo" / "ana"
    assert rest == ["demo", "--handle", "ana"]


def test_two_server_level_users_keep_their_own_sessions(root, caller, table):
    """Root and a server admin on one machine: each opens the same community in a session of
    its own, named with --handle or taken from the current session; neither touches the
    other's."""
    session(root, "admin", "admin", "root", handle="root", grants=ROOT_GRANTS)
    session(root, "admin", "admin", "shawn", handle="shawn", grants=ROOT_GRANTS)
    sessions = agent_session(root, caller, table, 300)
    with pytest.raises(SessionError) as several:
        sessions.place("use-community", ["lab"])
    assert "name one with --handle" in several.value.report["error"]
    assert sessions.place("use-community", ["lab", "--handle", "shawn"])[0] == (
        root / "admin" / "lab" / "shawn"
    )
    session(root, "admin", "lab", "shawn", handle="shawn", grants=ROOT_GRANTS)
    sessions.use(["root"])  # the current session names the user
    directory, _, rest = sessions.place("use-community", ["lab"])
    assert directory == root / "admin" / "lab" / "root"
    assert rest == ["lab", "--handle", "root"]
    assert (root / "admin" / "lab" / "shawn" / ".symposium" / "context.json").exists()
    assert sorted(s.label() for s in sessions.all()) == [
        "lab/shawn",
        "server/root",
        "server/shawn",
    ]


def test_server_level_sessions_move_into_their_users_folders(root, caller, table):
    """A server-level session whose context sits directly in `admin/` or
    `admin/<community>/` moves into its user's folder, with everything beside it."""
    folder = root / "admin"
    (folder / ".symposium").mkdir(parents=True)
    (folder / ".symposium" / "context.json").write_text(
        json.dumps({"community": None, "handle": "root", "home": None})
    )
    (folder / "admin_pub_root.key").write_text("{}")
    (folder / "api-keys").mkdir()
    (folder / "demo" / ".symposium").mkdir(parents=True)
    (folder / "demo" / ".symposium" / "context.json").write_text(
        json.dumps({"community": "demo", "handle": "root", "role": "admin"})
    )
    (folder / "demo" / "demo-lyra.invite").write_text("{}")
    sessions = agent_session(root, caller, table, 300)
    sessions.settle()
    files = sorted(
        p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()
    )
    assert files == [
        "admin/root/.symposium/context.json",
        "admin/root/admin_pub_root.key",
        "demo/root/.symposium/context.json",
        "demo/root/demo-lyra.invite",
    ]
    assert (folder / "admin" / "root" / "api-keys").is_dir()
    sessions.settle()  # and again: nothing moves
    assert sorted(s.label() for s in sessions.all()) == ["demo/root", "server/root"]


def test_an_unusable_file_makes_no_session(root, caller, table):
    (caller / "community.json").write_text(json.dumps({"community": "not ok!"}))
    sessions = agent_session(root, caller, table, 300)
    assert (
        sessions.place("bootstrap", ["--community-file", "community.json"])[0] == caller
    )
    assert sessions.place("setup", ["--invite-file", "missing.invite"])[0] == caller
    assert not root.exists()


def test_with_no_choice_the_machines_only_session_is_used(root, caller, table):
    lyra = session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    directory, chosen, rest = agent_session(root, caller, table, 300).place(
        "sync", ["--watch"]
    )
    assert (directory, chosen.label(), rest) == (lyra, "demo/lyra", ["--watch"])


def test_several_sessions_need_a_choice(root, caller, table):
    session(
        root, "admin", "demo", "demo-admin", handle="demo-admin", grants=ROOT_GRANTS
    )
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    with pytest.raises(SessionError) as several:
        agent_session(root, caller, table, 300).place("sync", [])
    assert "/symposium use <community> <handle>" in several.value.report["error"]
    assert "--user-context <user_context>" in several.value.report["error"]
    assert sorted(s["use"] for s in several.value.report["sessions"]) == [
        "/symposium use demo demo-admin",
        "/symposium use demo lyra",
    ]


def test_use_switches_this_agent_session_only(root, caller, table):
    root_session = session(
        root, "admin", "demo", "demo-admin", handle="demo-admin", grants=ROOT_GRANTS
    )
    lyra = session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    first = agent_session(root, caller, table, 300)  # agent 200
    second = agent_session(root, caller, table, 500)  # agent 400
    assert first.use(["demo", "lyra"])["directory"] == str(lyra)
    assert second.use(["demo", "demo-admin"])["server_level"] is True
    assert first.place("sync", [])[0] == lyra  # unchanged by the other agent's choice
    assert second.place("gate", [])[0] == root_session
    first.use(["demo", "demo-admin"])
    assert first.place("gate", [])[0] == root_session
    records = sorted(p.name for p in (root / "current").glob("*.json"))
    assert records == ["200.json", "400.json"]


def test_use_with_no_arguments_lists_every_session_and_changes_nothing(
    root, caller, table
):
    session(
        root, "admin", "demo", "demo-admin", handle="demo-admin", grants=ROOT_GRANTS
    )
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    session(root, "admin", "admin", "root", handle="root", grants=ROOT_GRANTS)
    sessions = agent_session(root, caller, table, 300)
    listed = sessions.use([])["sessions"]
    # `user_context` is the value `--user-context` takes: a server-wide one is its handle
    assert sorted(s["user_context"] for s in listed) == [
        "demo/demo-admin",
        "demo/lyra",
        "root",
    ]
    assert not any(s["current"] for s in listed)
    assert not (root / "current").exists()
    sessions.use(["demo", "lyra"])
    current = [s["user_context"] for s in sessions.use([])["sessions"] if s["current"]]
    assert current == ["demo/lyra"]


def test_use_of_a_session_this_machine_does_not_hold_lists_them(root, caller, table):
    session(
        root, "admin", "demo", "demo-admin", handle="demo-admin", grants=ROOT_GRANTS
    )
    sessions = agent_session(root, caller, table, 300)
    with pytest.raises(SessionError) as refused:
        sessions.use(["demo", "nobody"])
    assert (
        refused.value.report["sessions"][0]["use"] == "/symposium use demo demo-admin"
    )
    assert not (root / "current").exists()


def test_user_context_names_the_session_of_one_command(root, caller, table):
    """`--user-context` decides for the command that carries it, over what `use` chose, and
    leaves the agent session's current context as it is."""
    steward = session(
        root, "admin", "demo", "demo-admin", handle="demo-admin", grants=ROOT_GRANTS
    )
    lyra = session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    sessions = agent_session(root, caller, table, 300)
    # with no current context, and with several sessions on the machine
    directory, chosen, rest = sessions.place(
        "sync", ["--watch", "--user-context", "demo/lyra"]
    )
    assert (directory, chosen.label(), rest) == (lyra, "demo/lyra", ["--watch"])
    assert not (root / "current").exists()
    sessions.use(["demo", "lyra"])
    before = (root / "current" / "200.json").read_text()
    directory, chosen, rest = sessions.place(
        "gate", ["--user-context=Demo/demo-admin", "--watch"]
    )
    assert (directory, chosen.label(), rest) == (
        steward,
        "demo/demo-admin",
        ["--watch"],
    )
    assert (root / "current" / "200.json").read_text() == before
    assert (
        sessions.place("sync", [])[0] == lyra
    )  # the next command: the current context


def test_user_context_takes_a_server_wide_session_by_its_handle(root, caller, table):
    wide = session(root, "admin", "admin", "root", handle="root", grants=ROOT_GRANTS)
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    sessions = agent_session(root, caller, table, 300)
    directory, chosen, rest = sessions.place(
        "users", ["list", "--user-context", "root"]
    )
    assert (directory, chosen.user_context(), rest) == (wide, "root", ["list"])
    with pytest.raises(SessionError) as refused:
        sessions.place("publish", ["--user-context", "root"])
    assert "names a server-wide session" in refused.value.report["error"]
    assert [s["user_context"] for s in refused.value.report["sessions"]] == [
        "demo/lyra"
    ]


@pytest.mark.parametrize(
    "value, said",
    [
        ("demo/nobody", "no session for nobody in demo on this machine"),
        ("nobody", "no session for nobody in the server-wide sessions"),
        ("", "takes <community>/<handle>"),
        ("elsewhere/demo/lyra", "no session for lyra in demo on elsewhere"),
        ("a/b/c/d", "takes <community>/<handle>"),
        ("a b/demo/lyra", "takes <community>/<handle>"),
        ("demo/", "takes <community>/<handle>"),
        ("not a slug/lyra", "takes <community>/<handle>"),
    ],
)
def test_a_user_context_this_machine_does_not_hold_is_refused_with_the_listing(
    root, caller, table, value, said
):
    session(
        root, "admin", "demo", "demo-admin", handle="demo-admin", grants=ROOT_GRANTS
    )
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    sessions = agent_session(root, caller, table, 300)
    with pytest.raises(SessionError) as refused:
        sessions.place("publish", ["a.json", f"--user-context={value}"])
    report = refused.value.report
    assert said in report["error"]
    # the refusal carries every value the option takes
    assert sorted(s["user_context"] for s in report["sessions"]) == [
        "demo/demo-admin",
        "demo/lyra",
    ]
    with pytest.raises(SessionError):  # the option with no value after it
        sessions.place("publish", ["a.json", "--user-context"])


def test_two_sessions_for_one_user_context_are_refused_and_named(root, caller, table):
    as_admin = session(root, "admin", "demo", "lyra", handle="lyra", grants=ROOT_GRANTS)
    as_member = session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    with pytest.raises(SessionError) as refused:
        agent_session(root, caller, table, 300).place(
            "sync", ["--user-context", "demo/lyra"]
        )
    assert "holds 2 sessions for lyra in demo" in refused.value.report["error"]
    assert sorted(s["directory"] for s in refused.value.report["sessions"]) == sorted(
        [str(as_admin), str(as_member)]
    )


# ── one name on two data servers ─────────────────────────────────────────────────────────
URL_A, URL_B = "http://127.0.0.1:8790", "https://b.example.org"
HOST_A, HOST_B = "127.0.0.1:8790", "b.example.org"
IDS = {URL_A: "https://a/id", URL_B: "https://b/id"}


def answers(ids: dict):
    """`/v1/status` of each data server in `ids`; any other does not answer."""

    def status(url):
        if url not in ids:
            raise SessionError({"error": f"the data server at {url} does not answer"})
        return {"server_id": ids[url]}

    return status


def machine(root, caller, table, ids=IDS) -> Sessions:
    sessions = agent_session(root, caller, table, 300)
    sessions.status = answers(ids)
    return sessions


def files(caller, url):
    """An invite for lyra to lab, one for the server admin ana, and lab's community file."""
    spec = {"community": "lab", "data-server-url": url}
    (caller / "lyra.invite").write_text(json.dumps({**spec, "handle": "lyra"}))
    (caller / "ana.invite").write_text(
        json.dumps({"community": None, "handle": "ana", "data-server-url": url})
    )
    (caller / "lab.json").write_text(json.dumps(spec))


@pytest.mark.parametrize(
    "command, rest, parts, handle",
    [
        ("setup", ["--invite-file", "lyra.invite"], ("member", "lab"), "lyra"),
        ("setup", ["--invite-file", "ana.invite"], ("admin", "admin"), "ana"),
        ("bootstrap", ["--community-file", "lab.json"], ("admin", "lab"), "root"),
        ("import", ["--community-file", "lab.json"], ("admin", "lab"), "root"),
        ("use-community", ["lab"], ("admin", "lab"), "root"),
        (
            "admin-config",
            ["--handle", "root", "--data-server-url", URL_B],
            ("admin", "admin"),
            "root",
        ),
    ],
)
def test_one_name_on_two_servers_is_two_sessions(
    root, caller, table, command, rest, parts, handle
):
    """Each command that makes a session makes one per data server: the first server's stays
    as it is, and running the command again finds the one it made."""
    first = session(
        root, *parts, handle, handle=handle, url=URL_A, server_id=IDS[URL_A]
    )
    (first / "record").mkdir()
    (first / "record" / "a_v1.json").write_text("{}")
    if command == "use-community":  # the server-wide session it works as
        wide = {"handle": "root", "url": URL_B, "server_id": IDS[URL_B]}
        session(root, "admin", "admin", "root", **wide)
    before = {p: p.read_bytes() for p in first.rglob("*") if p.is_file()}
    files(caller, URL_B)
    if command in ("bootstrap", "import"):
        rest = [*rest, "--handle", "root"]
    sessions = machine(root, caller, table)
    made, held, _ = sessions.place(command, rest)
    assert made == root.joinpath(*parts, f"{handle}@{HOST_B}") and held is None
    session(
        root, *parts, made.name, handle=handle, url=URL_B, server_id=IDS[URL_B]
    )  # what the command writes there
    again, held, _ = sessions.place(command, rest)
    assert again == made and held.data_server_url == URL_B
    assert {p: p.read_bytes() for p in first.rglob("*") if p.is_file()} == before


def test_a_port_is_written_with_an_underscore(root, caller, table):
    session(
        root, "member", "lab", "lyra", handle="lyra", url=URL_B, server_id=IDS[URL_B]
    )
    files(caller, URL_A)
    made = machine(root, caller, table).place(
        "setup", ["--invite-file", "lyra.invite"]
    )[0]
    assert made == root / "member" / "lab" / "lyra@127.0.0.1_8790"


def test_a_moved_or_rebuilt_server_keeps_its_session(root, caller, table):
    lyra = session(
        root, "member", "lab", "lyra", handle="lyra", url=URL_A, server_id=IDS[URL_A]
    )
    setup = ("setup", ["--invite-file", "lyra.invite"])
    # moved: a new URL, and the id the session holds
    files(caller, URL_B)
    moved = machine(root, caller, table, {URL_B: IDS[URL_A]})
    assert moved.place(*setup)[0] == lyra
    # rebuilt: the URL the session holds, and a new id, which is not asked for
    files(caller, URL_A)
    assert machine(root, caller, table, {}).place(*setup)[0] == lyra
    # a server that does not answer cannot be told from the one held: nothing is made
    files(caller, URL_B)
    with pytest.raises(SessionError) as refused:
        machine(root, caller, table, {}).place(*setup)
    assert "does not answer" in refused.value.report["error"]
    assert [p.name for p in (root / "member" / "lab").iterdir()] == ["lyra"]


def test_a_host_that_holds_another_servers_session_is_refused(root, caller, table):
    """Two servers behind one host, by path: the folder is another server's, and stays so."""
    lab = ("member", "lab")
    session(root, *lab, "lyra", handle="lyra", url=URL_A, server_id=IDS[URL_A])
    session(
        root, *lab, f"lyra@{HOST_B}", handle="lyra", url=f"{URL_B}/one", server_id="1"
    )
    files(caller, f"{URL_B}/two")
    sessions = machine(root, caller, table, {f"{URL_B}/two": "2"})
    with pytest.raises(SessionError) as refused:
        sessions.place("setup", ["--invite-file", "lyra.invite"])
    assert f"another data server at {HOST_B}" in refused.value.report["error"]


@pytest.fixture
def two_servers(root):
    """lyra in lab, and root server-wide, on both data servers; vega in lab on one."""
    held = {}
    for url, suffix in ((URL_A, ""), (URL_B, f"@{HOST_B}")):
        on = {"url": url, "server_id": IDS[url]}
        held["lyra", url] = session(
            root, "member", "lab", f"lyra{suffix}", handle="lyra", grants=MEMBER, **on
        )
        held["root", url] = session(
            root, "admin", "admin", f"root{suffix}", handle="root", grants={}, **on
        )
    session(
        root, "member", "lab", "vega", handle="vega", url=URL_A, server_id=IDS[URL_A]
    )
    return held


def test_a_name_on_two_servers_is_qualified(root, caller, table, two_servers):
    sessions = machine(root, caller, table)
    listed = {s["user_context"]: s for s in sessions.use([])["sessions"]}
    assert sorted(listed) == [
        f"{HOST_A}/admin/root",
        f"{HOST_A}/lab/lyra",
        f"{HOST_B}/admin/root",
        f"{HOST_B}/lab/lyra",
        "lab/vega",  # held on one server
    ]
    assert listed["lab/vega"]["use"] == "/symposium use lab vega"
    # each value listed names its own session, for a command and for `use`
    for handle, scope in (("lyra", "lab"), ("root", "admin")):
        for url, host in ((URL_A, HOST_A), (URL_B, HOST_B)):
            value = f"{host}/{scope}/{handle}"
            assert listed[value]["use"] == f"/symposium use {value}"
            directory, chosen, _ = sessions.place("access", ["--user-context", value])
            assert directory == two_servers[handle, url]
            assert chosen.user_context() == chosen.label() == value
            assert sessions.use([value])["directory"] == str(directory)
    assert sessions.use([f"{HOST_A}/lab", "lyra"])["user_context"].startswith(HOST_A)
    # the full form of a name held once
    assert sessions.use([f"{HOST_A}/lab/vega"])["user_context"] == "lab/vega"
    # the short form fits both, and is refused with both listed
    for refuse in (
        lambda: sessions.place("sync", ["--user-context", "lab/lyra"]),
        lambda: sessions.use(["lab", "lyra"]),
    ):
        with pytest.raises(SessionError) as refused:
            refuse()
        report = refused.value.report
        assert "holds 2 sessions for lyra in lab" in report["error"]
        assert [s["user_context"] for s in report["sessions"]] == [
            f"{HOST_A}/lab/lyra",
            f"{HOST_B}/lab/lyra",
        ]


def test_the_current_session_is_the_one_chosen_among_two_servers(
    root, caller, table, two_servers
):
    sessions = machine(root, caller, table)
    for url, host in ((URL_B, HOST_B), (URL_A, HOST_A)):
        sessions.use([f"{host}/lab/lyra"])
        assert sessions.place("sync", [])[0] == two_servers["lyra", url]
        current = [s for s in sessions.use([])["sessions"] if s["current"]]
        assert [s["user_context"] for s in current] == [f"{host}/lab/lyra"]


def test_use_community_works_on_the_current_sessions_server(
    root, caller, table, two_servers
):
    sessions = machine(root, caller, table)
    with pytest.raises(SessionError) as refused:
        sessions.place("use-community", ["pub", "--handle", "root"])
    assert "server-wide on several data servers" in refused.value.report["error"]
    for url, host in ((URL_A, HOST_A), (URL_B, HOST_B)):
        sessions.use([f"{host}/admin/root"])
        assert sessions.server_wide("root").data_server_url == url
    assert sessions.server_wide("nobody") is None


@pytest.mark.parametrize(
    "command, rest",
    [
        ("setup", ["--invite-file", "lyra.invite"]),
        ("bootstrap", ["--community-file", "community.json"]),
        ("use-community", ["demo"]),
        ("import", ["--community-file", "community.json"]),
        ("admin-config", ["--handle", "a"]),
    ],
)
def test_a_command_that_names_its_own_session_takes_no_user_context(
    root, caller, table, command, rest
):
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    sessions = agent_session(root, caller, table, 300)
    with pytest.raises(SessionError) as refused:
        sessions.place(command, [*rest, "--user-context", "demo/lyra"])
    assert f"`{command}` names its own session" in refused.value.report["error"]
    with pytest.raises(SessionError) as refused:
        sessions.use(["--user-context", "demo/lyra"])
    assert "`use` names its own session" in refused.value.report["error"]


def test_agent_session_reports_the_agent_process(root, caller, table):
    sessions = agent_session(root, caller, table, 300)
    assert sessions.agent_session([]) == {"pid": 200, "started": "a1"}
    assert sessions.agent_session(["400"]) == {
        "pid": 400,
        "started": "a2",
        "running": True,
    }
    del table.rows[400]  # that agent session ends
    assert sessions.agent_session(["400"]) == {
        "pid": 400,
        "started": None,
        "running": False,
    }
    with pytest.raises(SessionError):
        sessions.agent_session(["not-a-pid"])


def test_a_record_being_written_survives_another_agent_sessions_clean_up(
    root, caller, table
):
    """A record is removed only once it reads whole and its process has ended."""
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    (root / "current").mkdir(parents=True)
    (root / "current" / "400.json").write_text('{"community": "demo", "hand')
    agent_session(root, caller, table, 300).use(["demo", "lyra"])
    assert sorted(p.name for p in (root / "current").iterdir()) == [
        "200.json",
        "400.json",
    ]


def test_no_session_names_setup_and_admin_config(root, caller, table):
    with pytest.raises(SessionError) as missing:
        agent_session(root, caller, table, 300).place("users", ["list"])
    error = missing.value.report["error"]
    assert "/symposium setup --invite-file" in error
    assert "/symposium admin-config" in error


def test_a_command_is_refused_where_its_grant_is_not_held(root, caller, table):
    session(
        root, "admin", "demo", "demo-admin", handle="demo-admin", grants=ROOT_GRANTS
    )
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    sessions = agent_session(root, caller, table, 300)
    sessions.use(["demo", "lyra"])
    _, lyra, _ = sessions.place("invite", ["--handle", "vega"])
    refused = sessions.refusal("invite", lyra)
    assert "`members` or `delegate`" in refused["error"]
    assert [s["use"] for s in refused["sessions"]] == ["/symposium use demo demo-admin"]
    assert sessions.refusal("publish", lyra) is None
    assert sessions.refusal("users", lyra) is None  # any member reads it
    sessions.use(["demo", "demo-admin"])
    _, root_session, _ = sessions.place("gate", [])
    assert sessions.refusal("gate", root_session) is None
    assert "`publish`" in sessions.refusal("publish", root_session)["error"]


def test_with_nothing_cached_the_server_decides(root, caller, table):
    session(root, "member", "demo", "lyra", handle="lyra")
    sessions = agent_session(root, caller, table, 300)
    _, lyra, _ = sessions.place("invite", [])
    assert sessions.refusal("invite", lyra) is None


def test_a_server_wide_session_runs_server_commands_and_no_community_ones(
    root, caller, table
):
    server = session(
        root, "admin", "admin", "demo-admin", handle="demo-admin", grants=ROOT_GRANTS
    )
    sessions = agent_session(root, caller, table, 300)
    assert sessions.use(["demo-admin"])["use"] == "/symposium use demo-admin"
    assert sessions.place("invite", ["--handle", "ana"])[0] == server
    with pytest.raises(SessionError) as refused:
        sessions.place("gate", [])
    assert "/symposium use-community <community>" in refused.value.report["error"]


def test_a_reused_pid_is_a_new_agent_session(root, caller, table):
    session(
        root, "admin", "demo", "demo-admin", handle="demo-admin", grants=ROOT_GRANTS
    )
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    agent_session(root, caller, table, 300).use(["demo", "lyra"])
    # agent 200 ends, and a new process gets its PID: it has not chosen anything
    table.rows[200] = Process(200, 1, "a9", "agent")
    with pytest.raises(SessionError):
        agent_session(root, caller, table, 300).place("sync", [])


def test_records_of_ended_agent_processes_are_purged(root, caller, table):
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    agent_session(root, caller, table, 500).use(["demo", "lyra"])  # agent 400
    del table.rows[400], table.rows[500]  # agent 400 ends
    agent_session(root, caller, table, 300).use(["demo", "lyra"])  # agent 200 records
    assert sorted(p.name for p in (root / "current").glob("*.json")) == ["200.json"]


def test_the_callers_paths_are_resolved_and_nothing_else(root, caller, table):
    session(root, "member", "demo", "lyra", handle="lyra", grants=MEMBER)
    (caller / "note.json").write_text("{}")
    (caller / "lyra").mkdir()  # a directory named like a handle is not a path argument
    sessions = agent_session(root, caller, table, 300)
    assert sessions.place("publish", ["--role", "researcher", "note.json"])[2] == [
        "--role",
        "researcher",
        str(caller / "note.json"),
    ]
    assert sessions.resolve("users", ["remove", "--handle", "lyra"]) == [
        "remove",
        "--handle",
        "lyra",
    ]
    assert sessions.place("data", ["get", "x", "--out", "copy.bin"])[2] == [
        "get",
        "x",
        "--out",
        str(caller / "copy.bin"),
    ]
    # an issued key's file, read with no session context, is the caller's path too
    (caller / "dashboard.key").write_text("{}")
    assert sessions.place(
        "data", ["get", "x", "--out", "copy.bin", "--api-key-file", "dashboard.key"]
    )[2] == [
        "get",
        "x",
        "--out",
        str(caller / "copy.bin"),
        "--api-key-file",
        str(caller / "dashboard.key"),
    ]
    # an option's value names something on the server, even when a local file shares its name
    (caller / "scores.csv").write_text("gene,score\n")
    assert sessions.place(
        "data", ["put", "scores.csv", "--collection", "lab", "--name", "scores.csv"]
    )[2] == [
        "put",
        str(caller / "scores.csv"),
        "--collection",
        "lab",
        "--name",
        "scores.csv",
    ]
    assert sessions.place(
        "data", ["collection", "set-public", "--public", "--collection", "scores.csv"]
    )[2] == ["collection", "set-public", "--public", "--collection", "scores.csv"]
