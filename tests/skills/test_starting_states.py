"""How the suite's tests start (tests/suite.py): the server is emptied before exactly the tests
that use it, and a saved starting state is put back whole, whatever a test did to it."""

from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest
from suite import SERVER_FIXTURES, Suite, enroll, found_demo, uses_server


# ── which tests start from an emptied server ───────────────────────────────────────────────
class Emptied:
    """A server that counts how often it was emptied."""

    def __init__(self):
        self.times = 0

    def reset(self):
        self.times += 1


@pytest.fixture
def through_another(cli):
    return cli


def test_a_test_reaching_the_server_through_another_fixture_uses_it(
    request, through_another
):
    assert "cli" in request.fixturenames and uses_server(request.node)


def test_a_test_with_no_server_fixture_does_not_use_it(request, suite, tmp_path):
    assert not uses_server(request.node)


@pytest.mark.parametrize("fixture", [None, *sorted(SERVER_FIXTURES)])
def test_only_a_test_that_uses_the_server_empties_it(tmp_path, fixture):
    """The sessions left on the suite's machine go before every test, its keystore never."""
    suite = Suite(tmp_path)
    suite.server = Emptied()
    held = suite.home / ".symposium"
    for folder in ("admin", "member", "current", "keys"):
        (held / folder).mkdir(parents=True)
    names = ["request", "tmp_path", *([fixture] if fixture else [])]
    suite.clean(SimpleNamespace(fixturenames=names))
    assert suite.server.times == (1 if fixture else 0)
    assert [p.name for p in held.iterdir()] == ["keys"]


# ── a saved starting state ─────────────────────────────────────────────────────────────────
def tree(root) -> dict:
    """Every file, folder and link under `root`: its mode, and what it holds."""
    held = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            what = str(path.readlink())
        elif path.is_file():
            what = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            what = "folder"
        held[path.relative_to(root).as_posix()] = (path.lstat().st_mode, what)
    return held


def test_a_state_is_put_back_whole_whatever_a_test_did(suite, server, cli):
    built, ids = [], {}

    def put(lyra, path):
        file = ("put", path, "--collection", "files", "--name", path.name)
        ids[path.name] = cli.ok(lyra, *file)["file_id"]

    def everything(folder) -> tuple:
        return server.contents(), tree(suite.home), tree(folder)

    def build(folder):
        found_demo(cli, server, folder)
        lyra = enroll(cli, folder, "lyra")
        for name in ("kept.csv", "deleted.csv"):
            (folder / name).write_text(f"gene,score\n{name},1\n")
            put(lyra, folder / name)
        built.append(everything(folder))

    folder = suite.state("probe", build)
    contents, home, _ = built[0]
    assert contents["files"] and contents["rows"]["versions"] and home
    # the first test to use a state starts from what is put back, as every later one does
    assert everything(folder) == built[0]

    # rows and files added, changed and deleted, on the server and in both homes
    lyra = folder / "lyra"
    enroll(cli, folder, "vega")
    (folder / "kept.csv").write_text("gene,score\nchanged,2\n")
    (folder / "deleted.csv").unlink()
    (folder / "added.csv").write_text("gene,score\nadded,3\n")
    put(lyra, folder / "added.csv")
    cli.ok(lyra, "version", ids["kept.csv"], folder / "kept.csv")
    cli.ok(lyra, "delete", ids["deleted.csv"])
    cli.ok(folder, "assign", "--handle", "lyra", "--access", "gate-keeper")
    cli.ok(folder, "users", "remove", "--handle", "vega")
    (suite.home / "left-by-a-test").mkdir()
    changed = everything(folder)
    assert all(now != then for now, then in zip(changed, built[0]))
    server.reset()  # and the rest of what the server held

    assert suite.state("probe", build) == folder
    assert everything(folder) == built[0]
    assert len(built) == 1, "a state is built once"
    # the server works on it: the same members sign in with the same keys
    put(lyra, folder / "steward.invite")
    users = cli.ok(folder, "users", "list")["users"]
    assert "lyra" in {u["handle"] for u in users}


def test_a_state_whose_build_fails_is_never_used(suite, server):
    def fails(folder):
        (folder / "part").write_text("")
        raise RuntimeError("half built")

    for _ in range(2):  # not saved, so built again, from an empty folder
        with pytest.raises(RuntimeError, match="half built"):
            suite.state("broken", fails)
    with pytest.raises(AssertionError, match="state 'broken'"):
        server.restore("broken")
