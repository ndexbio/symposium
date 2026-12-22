"""The suites' stand-in for the `keyring` package: no test reaches the machine's own keychain.

It answers from the directory SYMPOSIUM_TEST_KEYCHAIN names (`Keychain` in tests/suite.py):
`answers.json` maps an account to its passphrase, to null (no entry), or to {"error": "<text>"}
(the keychain did not answer), `*` standing for every other account. Each import and each lookup
adds a line to `log`, across every process that shares the directory. With no directory named,
a lookup fails: a test that means to open an encrypted key says how it opens."""

import json
import os
from pathlib import Path

FOLDER = os.environ.get("SYMPOSIUM_TEST_KEYCHAIN")


class KeyringError(Exception):
    pass


def _log(line: str):
    if FOLDER:
        with open(Path(FOLDER) / "log", "a") as fh:
            fh.write(line + "\n")


_log("import")


def get_password(service: str, account: str):
    folder = os.environ.get("SYMPOSIUM_TEST_KEYCHAIN")
    if not folder:
        raise KeyringError("this test gave no keychain")
    with open(Path(folder) / "log", "a") as fh:
        fh.write(f"get {service} {account}\n")
    answers = json.loads((Path(folder) / "answers.json").read_text())
    answer = answers.get(account, answers.get("*"))
    if isinstance(answer, dict):
        raise KeyringError(answer["error"])
    return answer
