"""The top-level test suite's shared pieces: its lifecycle (`Suite`) and the helpers its tests
use to run the CLI and the skill.

One suite run is one pytest session: setUp creates one directory under /tmp for everything the
run needs (`HOME` and its keystore, the operator's and every test's working directory) and one
data-server container, onboarded the way an operator does it; the tests run
(`tests/symposium-data/`, then `tests/skills/`); tearDown removes the container and its volume
and deletes the directory, failures included. The data server's own suites run on their own
container (`make -C data-server test`); this suite imports their shared harness and port stub.

A test reaches the data server only through the `server`, `cli` or `skill` fixture, directly or
through another fixture, and starts from an empty server (`clean`). A starting state several
tests share is built once and put back before each of them (`state`).
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from harness import IMAGE, MAX_WAIT, TEST_ENV, Server, docker

REPO = Path(__file__).resolve().parents[1]
CLI_DIR = REPO / "tools" / "symposium-data"
# the CLI's Python entry, run with the suite's interpreter, which has the CLI's packages
CLI = CLI_DIR / "cli.py"
SKILL = REPO / "skills" / "symposium" / "scripts" / "main.py"
STAND_IN = Path(__file__).resolve().parent / "stand_in"
#: the exit code of a command whose session's key cannot be opened
KEY_UNUSABLE = 4
ROOT = "demo-admin"  # root, bound from the key file
#: the fixtures that reach the data server: a test that uses one starts from an empty server
SERVER_FIXTURES = {"server", "cli", "skill"}


class Cli:
    """Runs a command line (the CLI, or the skill) the way an agent does, and reads the one
    JSON object it prints."""

    def __init__(self, program: Path, env: dict):
        self.program, self.env = program, env

    def __call__(self, cwd: Path, *args, env: dict | None = None) -> tuple[int, dict]:
        result = subprocess.run(
            [sys.executable, str(self.program), *map(str, args)],
            cwd=cwd,
            env=env or self.env,
            capture_output=True,
            text=True,
            timeout=MAX_WAIT,
        )
        try:
            out = json.loads(result.stdout)
        except ValueError:
            raise AssertionError(
                f"not one JSON object: {result.stdout!r} {result.stderr[-2000:]!r}"
            ) from None
        return result.returncode, out

    def ok(self, cwd: Path, *args) -> dict:
        code, out = self(cwd, *args)
        assert code == 0, out
        return out


class Keychain:
    """What the stand-in keychain (stand_in/keyring) answers, and the log of what it was asked,
    in every process given `env`."""

    PASSPHRASE = "the-keychains-passphrase"
    CANCELLED = {"*": {"error": "User canceled the operation."}}
    MISSING: dict = {"*": None}
    OPENS = {"*": PASSPHRASE}
    #: what the keychain does -> the `key_error` a command reports
    REFUSALS = {"retry_unlock": CANCELLED, "no_valid_passphrase": MISSING}

    def __init__(self, folder: Path, answers: dict | None = None):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.env = {"SYMPOSIUM_TEST_KEYCHAIN": str(folder)}
        self.answer(self.MISSING if answers is None else answers)

    def answer(self, answers: dict):
        """Answer so from now on, with an empty log."""
        (self.folder / "answers.json").write_text(json.dumps(answers))
        (self.folder / "log").write_text("")

    def log(self) -> list:
        return (self.folder / "log").read_text().splitlines()

    def lookups(self) -> list:
        """The accounts looked up, in order."""
        return [line.split()[-1] for line in self.log() if line.startswith("get ")]


def key_files(home: Path, pattern: str = "*") -> list:
    return sorted((home / ".symposium" / "keys").glob(f"*/*/{pattern}.ed25519.pem"))


def encrypt_key(path: Path, passphrase: str = Keychain.PASSPHRASE) -> bytes:
    """Encrypt a plain key file, as Skill 0.4.3 and earlier wrote it. -> its bytes."""
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    data = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(passphrase.encode()),
    )
    path.write_bytes(data)
    return data


def uses_server(test) -> bool:
    """Whether a test (its pytest item) reaches the data server, directly or through another
    fixture."""
    return not SERVER_FIXTURES.isdisjoint(test.fixturenames)


class Suite:
    """Everything one suite run owns, created by `set_up` and removed by `tear_down`."""

    def __init__(self, root: Path):
        self.root = root
        self.home = root / "home"
        self.operator = root / "operator"
        self.server: Server | None = None
        self.saved: set = set()
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            # the CLI command the skill hands its tools: the tools the suite runs directly use
            # the repository's CLI with the suite's interpreter
            "SYMPOSIUM_DATA_CLI": json.dumps([sys.executable, str(CLI)]),
            # no process of a test run reaches the machine's keychain
            "PYTHONPATH": os.pathsep.join(
                filter(None, [str(STAND_IN), os.environ.get("PYTHONPATH")])
            ),
        }
        self.cli = Cli(CLI, self.env)
        self.skill = Cli(SKILL, self.env)

    def set_up(self):
        for directory in (self.home, self.operator):
            directory.mkdir(parents=True)
        if not IMAGE:
            raise RuntimeError(
                "SYMPOSIUM_DATA_TEST_IMAGE is not set; run through the top-level make test"
            )
        self.server = Server(TEST_ENV)
        self.server.start()  # no key: it starts non-operational, as a new server does
        assert self.server.status()["mode"] == "non-operational"
        config = self.cli.ok(
            self.operator,
            "admin-config",
            "--handle",
            ROOT,
            "--data-server-url",
            self.server.url,
        )
        place_root_key(
            self.server, Path(config["public_key_file"]), config["fingerprint"]
        )

    def clean(self, test):
        """Before a test: an empty, operational server where the test uses one, and no skill
        sessions on the suite's machine; root's binding and the keystore stay."""
        if self.server is not None and uses_server(test):
            self.server.reset()
        for sessions in ("admin", "member", "current"):
            shutil.rmtree(self.home / ".symposium" / sessions, ignore_errors=True)

    def state(self, name: str, build) -> Path:
        """The starting state `name`: what the server holds, the suite's home, and a folder of
        the state's own, which this returns. `build(folder)` makes it the first time, on the
        server the test found empty; it is saved once whole. Every test, the first included,
        starts from the saved state put back. The folder has the same path every time, so the
        paths a session records in it hold."""
        folder = self.root / "states" / name
        copies = self.root / "saved" / name
        homes = ((self.home, copies / "home"), (folder, copies / "folder"))
        if name not in self.saved:
            for left in (folder, copies):  # by a build that failed
                shutil.rmtree(left, ignore_errors=True)
            folder.mkdir(parents=True)
            build(folder)
            self.server.save(name)
            for live, copy in homes:
                shutil.copytree(live, copy, symlinks=True)
            self.saved.add(name)
        self.server.restore(name)
        for live, copy in homes:
            shutil.rmtree(live)
            shutil.copytree(copy, live, symlinks=True)
        return folder

    def tear_down(self):
        if self.server is not None:
            self.server.remove()

    def purge(self):
        shutil.rmtree(self.root, ignore_errors=True)


def place_root_key(server: Server, key_file: Path, fingerprint: str):
    """What the operator does with `admin-config`'s file: copy it in, restart the server."""
    docker("cp", str(key_file), f"{server.name}:/apps/{key_file.name}")
    status = server.restarted()
    assert status.get("fingerprint") == fingerprint, status


def community_file(
    directory: Path,
    server: Server,
    community: str = "demo",
    handles=(),
    first_admin: str = "steward",
) -> Path:
    path = directory / f"{community}.json"
    path.write_text(
        json.dumps(
            {
                "community": community,
                "admin": first_admin,
                "handles": list(handles),
                "data-server-url": server.url,
            }
        )
    )
    return path


def found_demo(cli: Cli, server: Server, directory: Path) -> Path:
    """Make `directory` root's session for a new `demo` community and invite its first
    community admin, `steward`. -> the directory."""
    spec = community_file(directory, server)
    cli.ok(directory, "context", "set", "--community-file", spec)
    invite = directory / "steward.invite"
    create = ("communities", "create", "--name", "demo", "--admin", "steward")
    cli.ok(directory, *create, "--out", invite)
    return directory


def enroll(
    cli: Cli, root_dir: Path, handle: str, access: str = "community-member:*"
) -> Path:
    """A user, entirely through the CLI: an inviter (root's session for the community, or a
    community admin's) writes its invite file carrying `access`; the user sets its context
    from the file, in its own directory, and joins."""
    invite = root_dir / f"{handle}.invite"
    cli.ok(root_dir, "invite", "--handle", handle, "--access", access, "--out", invite)
    member = root_dir / handle
    member.mkdir()
    cli.ok(member, "context", "set", "--invite-file", invite)
    assert cli.ok(member, "owner", "register")["registered"] is True
    return member


class Actor:
    """One person on their own workstation: a HOME of their own, holding their keystore and
    their skill sessions, where they run the skill. Only invite files move between actors,
    handed over as files (`receive`)."""

    def __init__(self, suite: Suite, home: Path, handle: str):
        self.handle = handle
        self.home = home
        self.work = home / "work"
        self.work.mkdir(parents=True, exist_ok=True)
        self.env = {**suite.env, "HOME": str(home)}
        self.skill = Cli(SKILL, self.env)

    def ok(self, *args) -> dict:
        """A skill command that must succeed. -> its JSON object."""
        return self.skill.ok(self.work, *args)

    def run(self, *args) -> tuple[int, dict]:
        """A skill command that may be refused. -> (exit code, its JSON object)."""
        return self.skill(self.work, *args)

    def report(self, *args) -> tuple[int, str]:
        """A workflow command (publish, validate, sync, gate): its free-text report."""
        result = subprocess.run(
            [sys.executable, str(SKILL), *map(str, args)],
            cwd=self.work,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=MAX_WAIT,
        )
        return result.returncode, result.stdout + result.stderr

    def invite(self, handle: str, *access: str, community: str | None = None) -> Path:
        """Write an invite file for `handle` carrying `access`. -> the file."""
        out = self.work / f"{handle}.invite"
        args = ["invite", "--handle", handle, "--out", out]
        for value in access:
            args += ["--access", value]
        if community is not None:
            args += ["--community", community]
        self.ok(*args)
        return out

    def receive(self, invite: Path) -> Path:
        """An invite handed over out of band: copied onto this actor's machine."""
        copy = self.work / invite.name
        shutil.copyfile(invite, copy)
        return copy

    def join(self, invite: Path) -> dict:
        """`/symposium setup` with an invite received from its inviter."""
        return self.ok("setup", "--invite-file", self.receive(invite))

    def api_key(self, issued: dict) -> str:
        """The value of a key this actor issued, read from its 0600 key file."""
        return json.loads(Path(issued["key_file"]).read_text())["key"]


def load_cli():
    """The CLI's own `main.py`, by its path: the skill's scripts hold a `main` and a
    `port_ndex` module too, so the CLI's siblings are loaded from its own directory."""
    siblings = {name: sys.modules.pop(name, None) for name in ("port_ndex", "keystore")}
    sys.path.insert(0, str(CLI_DIR))
    try:
        spec = importlib.util.spec_from_file_location(
            "symposium_data_cli", CLI_DIR / "main.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(CLI_DIR))
        for name, module in siblings.items():
            if module is not None:
                sys.modules[name] = module
