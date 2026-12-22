"""`/symposium --help --check-min-version <version>` (SKILL.md, "Get Help"): the Symposium skill's
version compared with the minimum a skill built on it declares, and one statement saying what to
do. Compared only where both are plain MAJOR.MINOR.PATCH; every other case is a success; a
mismatch is a warning; every case exits 0. Without the flag, `--help` prints what it does now."""

import importlib.util
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))

MAIN = REPO / "skills" / "symposium" / "scripts" / "main.py"
# the skill's entry point, loaded from its path: another suite's `main` may already be imported
_spec = importlib.util.spec_from_file_location("symposium_skill_main", MAIN)
main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(main)
SKILL_MD = (REPO / "skills" / "symposium" / "SKILL.md").read_text()
SUCCESS = (
    "Version success: the installed Symposium skill is version {x}, which meets the minimum "
    "version {m} this skill requires. Go on."
)
NOT_COMPARED = (
    "Version success: the installed Symposium skill reports version {x} and this skill asks for "
    "{m}; one of them is not a plain MAJOR.MINOR.PATCH version, so they are not compared. Go on."
)
MISMATCH = (
    "Version mismatch: this skill requires the Symposium skill version {m} or later, but the "
    "installed Symposium skill reports version {x}. Tell the user this as a warning, with where "
    "to update it: https://github.com/ndexbio/symposium/releases. Then go on."
)


def run_help(*args):
    out = subprocess.run(
        [sys.executable, str(MAIN), "--help", *args], capture_output=True, text=True
    )
    return out.returncode, json.loads(out.stdout)


@pytest.mark.parametrize(
    "installed, required", [("0.4.2", "0.4.2"), ("0.4.2", "0.3.9")]
)
def test_a_version_at_or_above_the_minimum_succeeds(installed, required):
    check = main.version_check(installed, required)
    assert check == {
        "result": "version success",
        "installed": installed,
        "required": required,
        "compared": True,
        "statement": SUCCESS.format(x=installed, m=required),
    }


@pytest.mark.parametrize(
    "installed, required", [("0.4.1", "0.4.2"), ("0.9.9", "0.10.0")]
)
def test_a_version_below_the_minimum_is_a_mismatch(installed, required):
    check = main.version_check(installed, required)
    assert check["result"] == "version mismatch" and check["compared"] is True
    assert check["statement"] == MISMATCH.format(x=installed, m=required)


@pytest.mark.parametrize(
    "installed, required",
    [
        ("0.0.0-dev", "0.4.2"),
        ("0.4.2", "1.2.3-rc1"),
        ("0.4.2", "v0.4.2"),
        ("0.4.2", "0.4"),
        ("0.4.2", ""),
        (None, "0.4.2"),
    ],
)
def test_a_version_not_plain_semver_is_not_compared_and_succeeds(installed, required):
    check = main.version_check(installed, required)
    assert check["result"] == "version success" and check["compared"] is False
    assert check["statement"] == NOT_COMPARED.format(x=installed, m=required)


def test_installed_version_reads_the_stamped_frontmatter(tmp_path):
    stamped = tmp_path / "SKILL.md"
    stamped.write_text(
        '---\nname: symposium\nmetadata:\n  author: "x"\n  version: "0.4.2"\n---\n# S\n'
    )
    assert main.installed_version(stamped) == "0.4.2"
    bare = tmp_path / "BARE.md"
    bare.write_text("# no frontmatter\n")
    assert main.installed_version(bare) is None
    assert main.installed_version(tmp_path / "missing.md") is None


def test_help_without_the_flag_prints_what_it_does_now():
    code, out = run_help()
    assert code == 0 and "version_check" not in out
    assert set(out) == {
        "usage",
        "instructions",
        "data_server_image",
        "data_server_local",
    }


def test_help_with_the_flag_puts_version_check_first_and_exits_zero():
    code, out = run_help("--check-min-version", "0.4.2")
    assert code == 0 and next(iter(out)) == "version_check"
    check = out["version_check"]
    # the repository's own SKILL.md says 0.0.0-dev: not compared, a success
    assert check["installed"] == "0.0.0-dev" and check["required"] == "0.4.2"
    assert check["result"] == "version success" and check["compared"] is False
    code, out = run_help("--check-min-version")
    assert code == 0 and out["version_check"]["result"] == "version success"
    assert out["version_check"]["compared"] is False


def test_the_flag_reads_both_forms():
    """`--check-min-version <v>` and `--check-min-version=<v>` read alike."""
    spaced = run_help("--check-min-version", "0.4.2")[1]["version_check"]
    joined = run_help("--check-min-version=0.4.2")[1]["version_check"]
    assert spaced == joined and joined["required"] == "0.4.2"
    empty = run_help("--check-min-version=")[1]["version_check"]
    assert empty["result"] == "version success" and empty["compared"] is False


def test_get_help_and_usage_name_the_flag():
    assert "--help [--check-min-version <version>]" in SKILL_MD
    assert "version_check" in SKILL_MD
    assert "--check-min-version" in main.USAGE


def test_clone_is_routed_and_prints_its_own_help():
    """`clone` runs its script with no session: its help names its modes, its members rule and
    its exit codes."""
    assert "|clone|" in main.USAGE
    out = subprocess.run(
        [sys.executable, str(MAIN), "clone", "--help"], capture_output=True, text=True
    )
    assert out.returncode == 0
    for text in (
        "--from <server>:<community>:<goal>",
        "--check-links",
        "--plan",
        "--rewrite-url",
        "--wait-seconds",
        "members:",
        "exit codes:",
        "CLONE.md",
    ):
        assert text in out.stdout, text


@pytest.mark.parametrize("reason", ["retry_unlock", "no_valid_passphrase"])
def test_a_refusal_is_not_given_for_a_key_that_cannot_be_opened(
    tmp_path, monkeypatch, capsys, reason
):
    """The cached access lacks the grant and is read again: when that read fails on the key,
    the key is what is reported."""
    report = {"error": "The key is shut.", "key_error": reason}
    cli = tmp_path / "cli.py"
    cli.write_text(f"import sys\nprint({json.dumps(report)!r})\nsys.exit(4)\n")
    session = SimpleNamespace(label=lambda: "lab/lyra")
    sessions = SimpleNamespace(
        settle=lambda: None,
        place=lambda command, rest: (tmp_path, session, rest),
        refusal=lambda command, s: {"error": "takes the `gate` grant"},
    )
    monkeypatch.setattr(main, "Sessions", lambda: sessions)
    monkeypatch.setattr(
        main,
        "Runtime",
        lambda *a, **k: SimpleNamespace(command=lambda: [sys.executable, str(cli)]),
    )
    assert main.main(["gate"]) == 4
    assert json.loads(capsys.readouterr().out) == {**report, "session": "lab/lyra"}
