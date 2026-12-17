"""Headless container entry for the existing gate. No skill or LLM runtime is involved."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from data_io import DataError, SymposiumData, stop_on_signals


def prepare() -> SymposiumData:
    """Join once from a mounted invite, then reuse the persistent identity on restart."""
    secret_file = os.environ.get("SYMPOSIUM_KEY_PASSPHRASE_FILE")
    if secret_file:
        if os.environ.get("SYMPOSIUM_KEY_PASSPHRASE"):
            raise ValueError(
                "set only one of SYMPOSIUM_KEY_PASSPHRASE and its _FILE variant"
            )
        os.environ["SYMPOSIUM_KEY_PASSPHRASE"] = (
            Path(secret_file).read_text().rstrip("\r\n")
        )
    if not os.environ.get("SYMPOSIUM_KEY_PASSPHRASE"):
        raise ValueError(
            "set SYMPOSIUM_KEY_PASSPHRASE or SYMPOSIUM_KEY_PASSPHRASE_FILE"
        )
    if int(os.environ.get("SYMPOSIUM_POLL", "30")) <= 0:
        raise ValueError("SYMPOSIUM_POLL must be a positive number of seconds")

    command = [sys.executable, str(Path(__file__).parent / "symposium-data" / "cli.py")]
    os.environ["SYMPOSIUM_DATA_CLI"] = json.dumps(command)
    session = Path.home() / "session"
    session.mkdir(parents=True, exist_ok=True)
    os.chdir(session)
    data = SymposiumData(command)
    if not Path(".symposium/context.json").exists():
        invite = os.environ.get("SYMPOSIUM_GATEKEEPER_INVITE_FILE")
        if not invite:
            raise ValueError("first boot needs SYMPOSIUM_GATEKEEPER_INVITE_FILE")
        data.run("context", "set", "--invite-file", invite)
    context = data.context()
    if not context.get("community") or context.get("home") != context["community"]:
        raise ValueError("gatekeeper needs a community user's invite and context")
    # register is idempotent and signs in before reading the invite again. This also
    # resumes setup interrupted after context creation, and allows removing the invite
    # mount after the first successful boot.
    data.run("owner", "register")
    return data


def main() -> int:
    stop_on_signals()
    try:
        data = prepare()
        # Import after validating SYMPOSIUM_POLL: sync reads it at import time.
        from gate import Gate

        return Gate(data=data).watch()
    except (DataError, OSError, ValueError) as e:
        print(f"gatekeeper: {e}", file=sys.stderr, flush=True)
        return 1
    except KeyboardInterrupt:
        print("gatekeeper: stopped", flush=True)
        return 0


if __name__ == "__main__":
    sys.exit(main())
