"""The image's unattended gate, against a disposable server; no local gate or LLM."""

import json
import time
import uuid

import pytest
from harness import IMAGE, MAX_WAIT, docker
from skills.test_gate_loop import records, replies, submit
from skills.test_workflow import note
from suite import enroll


def wait_until(check, container):
    deadline = time.monotonic() + MAX_WAIT
    while time.monotonic() < deadline:
        if check():
            return
        if (
            docker("inspect", "-f", "{{.State.Running}}", container).stdout.strip()
            == "false"
        ):
            break
        time.sleep(0.2)
    pytest.fail(docker("logs", container).stdout + docker("logs", container).stderr)


def test_gatekeeper_accepts_rejects_restarts_and_stops(server, cli, root_dir, tmp_path):
    member = enroll(cli, root_dir, "lyra")
    invite = tmp_path / "gate.invite"
    cli.ok(
        root_dir,
        "invite",
        "--handle",
        "gate",
        "--access",
        "gate-keeper",
        "--out",
        invite,
    )
    # Share only the server's network namespace, never its storage or identity.
    payload = json.loads(invite.read_text())
    payload["data-server-url"] = "http://127.0.0.1:8080"
    invite.write_text(json.dumps(payload))
    invite.chmod(0o444)
    passphrase = tmp_path / "passphrase"
    passphrase.write_text("container-test-passphrase\n")
    passphrase.chmod(0o444)
    name = "gate-test-" + uuid.uuid4().hex[:10]
    docker(
        "create",
        "--name",
        name,
        "--network",
        f"container:{server.name}",
        "-v",
        "/apps/gatekeeper",
        "-e",
        "SYMPOSIUM_GATEKEEPER_INVITE_FILE=/tmp/gate.invite",
        "-e",
        "SYMPOSIUM_KEY_PASSPHRASE_FILE=/tmp/passphrase",
        "-e",
        "SYMPOSIUM_POLL=1",
        IMAGE,
        "--gatekeeper",
    )
    try:
        docker("cp", str(invite), f"{name}:/tmp/gate.invite")
        docker("cp", str(passphrase), f"{name}:/tmp/passphrase")
        docker("start", name)
        wait_until(lambda: "watching inbox" in docker("logs", name).stdout, name)
        for service in ("postgres", "seaweed", "data"):
            assert (
                docker(
                    "exec", name, "test", "-e", f"/apps/{service}", check=False
                ).returncode
                == 1
            )
        assert (
            docker("exec", name, "id", "-u", "symposium").stdout.strip()
            == docker(
                "exec",
                name,
                "stat",
                "-c",
                "%u",
                "/apps/gatekeeper/session/.symposium/context.json",
            ).stdout.strip()
        )

        submit(cli, member, note(member, "lyra", "first"))
        wait_until(lambda: len(records(cli, root_dir)) == 1, name)
        bad = note(member, "lyra", "bad")
        artifact = json.loads(bad.read_text())
        artifact["artifact"]["specification_version"] = "unsupported"
        bad.write_text(json.dumps(artifact))
        submit(cli, member, bad)
        wait_until(lambda: len(replies(cli, root_dir)) == 1, name)

        # A consumed invite is no longer needed; the key and record cache survive.
        docker("exec", name, "rm", "/tmp/gate.invite")
        docker("stop", "-t", "10", name)
        assert (
            docker("inspect", "-f", "{{.State.ExitCode}}", name).stdout.strip() == "0"
        )
        docker("start", name)
        submit(cli, member, note(member, "lyra", "second"))
        wait_until(lambda: len(records(cli, root_dir)) == 2, name)
        assert len(replies(cli, root_dir)) == 1
        cli.ok(root_dir, "unassign", "--handle", "gate", "--access", "gate-keeper")
        wait_until(
            lambda: (
                docker("inspect", "-f", "{{.State.Running}}", name).stdout.strip()
                == "false"
            ),
            name,
        )
        assert (
            docker("inspect", "-f", "{{.State.ExitCode}}", name).stdout.strip() == "1"
        )
        logs = docker("logs", name).stdout
        assert "`gate` was unassigned" in logs
        assert logs.count("ACCEPTED ->") == 2
        assert logs.count("reply sent to lyra") == 1
        assert "container-test-passphrase" not in logs
    finally:
        docker("rm", "-f", "-v", name, check=False)


@pytest.mark.parametrize(
    "flags,env,expected",
    [
        (["--gatekeeper", "--api-server"], [], "--gatekeeper runs alone"),
        (["--gatekeeper"], [], "set SYMPOSIUM_KEY_PASSPHRASE"),
        (["--gatekeeper"], ["SYMPOSIUM_KEY_PASSPHRASE=test"], "first boot needs"),
        (
            ["--gatekeeper"],
            ["SYMPOSIUM_KEY_PASSPHRASE=test", "SYMPOSIUM_POLL=0"],
            "SYMPOSIUM_POLL",
        ),
    ],
)
def test_gatekeeper_configuration_errors(server, flags, env, expected):
    args = ["run", "--rm"]
    for value in env:
        args += ["-e", value]
    result = docker(*args, IMAGE, *flags, check=False)
    assert result.returncode in (1, 2), result
    assert expected in result.stdout + result.stderr
    assert "initialising PostgreSQL" not in result.stdout
