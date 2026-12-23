"""The single-container harness: one data-server container for a whole test session, shared
by the data server's integration suites and the top-level CLI and skill suites.

`make -C data-server test` builds the image once and sets SYMPOSIUM_DATA_TEST_IMAGE (and
SYMPOSIUM_DATA_TEST_VERSION). A session starts one container (named sdtest-*, removed with its
volume at the end), resets the data before each test that uses it, and never restarts the
container: a test that needs a new start-up restarts only the API process. A starting state
several tests share is built once, saved in the container (save()) and put back before each of
them (restore()).

No test depends on how fast the machine is. The server keeps its production timings, so its
background jobs never act on their own during a test: a test that needs the janitor or the
scrub runs it (sweep(), scrub()) and continues once it has finished. Every wait is for an
event or a state, and MAX_WAIT, the one limit for all of them, only bounds a wait that would
otherwise hang.
"""

from __future__ import annotations

import base64
import functools
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

IMAGE = os.environ.get("SYMPOSIUM_DATA_TEST_IMAGE", "")
VERSION = os.environ.get("SYMPOSIUM_DATA_TEST_VERSION", "")
# The one limit, in seconds, on any wait in any suite: `make test` sets it from
# MAX_PER_TEST_WAIT. Reaching it means something hung; a wait that works ends long before.
MAX_WAIT = float(os.environ.get("SYMPOSIUM_TEST_MAX_WAIT", "120"))
# httpx's request functions, with MAX_WAIT as their timeout in place of httpx's 5 s
HTTP = SimpleNamespace(
    **{
        name: functools.partial(getattr(httpx, name), timeout=MAX_WAIT)
        for name in ("get", "post", "put", "patch", "delete", "request", "stream")
    }
)

# The server's production timings, except two that only pace work already under way: the
# janitor and the scrub never run on their own during a test (sweep() and scrub() run them).
# The test hooks act only while a test has created their file: S3 delete faults (the fault
# file) and a quota (the quota file, set_quota()); the reset before each test removes both.
TEST_ENV = {
    "SYMPOSIUM_SERVER_TEST_HOOKS": "1",
    # an upload's heartbeat, so a test can see one without streaming for a minute
    "SYMPOSIUM_SERVER_HEARTBEAT": "0.2",
    # the streams' heartbeat, which also paces each stream's key and access re-check
    "SYMPOSIUM_SERVER_STREAM_HEARTBEAT": "2",
}

SUPERVISORCTL = ("supervisorctl", "-c", "/tmp/supervisord.conf")

# Run inside the container: empty every data table and the bucket, keeping the root user (bound
# from the key file), its key and role, and its sessions, as a test's root signed in before the
# reset.
RESET = """
import os, psycopg
from symposium_data.runtime import PayloadStore, Settings
settings = Settings()
store = PayloadStore(settings)
with psycopg.connect(settings.database_url) as conn:
    root = conn.execute(
        "SELECT user_id FROM role_assignments WHERE role_id = 'server-root' AND revoked IS NULL"
    ).fetchone()[0]
    conn.execute(
        "TRUNCATE challenges, invites, versions, files, payloads, collections, ports, "
        "api_streams, api_index, api_citations, api_index_position"
    )
    conn.execute("DELETE FROM api_keys WHERE user_id IS DISTINCT FROM %s", (root,))
    conn.execute("DELETE FROM role_assignments WHERE user_id IS DISTINCT FROM %s", (root,))
    conn.execute("DELETE FROM user_keys WHERE user_id <> %s", (root,))
    conn.execute("DELETE FROM users WHERE id <> %s", (root,))
    conn.execute("DELETE FROM communities")
    conn.execute("DELETE FROM retired_communities")
for page in store.s3.get_paginator("list_objects_v2").paginate(Bucket=store.bucket):
    for item in page.get("Contents", []):
        store.s3.delete_object(Bucket=store.bucket, Key=item["Key"])
for upload in store.s3.list_multipart_uploads(Bucket=store.bucket).get("Uploads", []):
    store.s3.abort_multipart_upload(
        Bucket=store.bucket, Key=upload["Key"], UploadId=upload["UploadId"]
    )
for hook in (store.FAULT_FILE, Settings.QUOTA_FILE):
    if os.path.exists(hook):
        os.remove(hook)
"""

# Run inside the container, each with a saved state's name: what the server holds, as one state.
# The database is every table but the migrations' own, read from the database itself; the files
# are the bucket's objects, which the store keeps as plain bytes under a key.
STATE = """
import hashlib, json, shutil, subprocess, sys
from pathlib import Path
import psycopg
from psycopg import sql
from symposium_data.runtime import PayloadStore, Settings
settings = Settings()
store = PayloadStore(settings)
folder = Path("/fixtures", sys.argv[1])
MIGRATIONS = "alembic_version"

def tables(conn):
    return [t for (t,) in conn.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> %s "
        "ORDER BY tablename", (MIGRATIONS,))]

def keys():
    pages = store.s3.get_paginator("list_objects_v2").paginate(Bucket=store.bucket)
    return [item["Key"] for page in pages for item in page.get("Contents", [])]
"""
SAVE = (
    STATE
    + """
shutil.rmtree(folder, ignore_errors=True)
(folder / "files").mkdir(parents=True)
subprocess.run(
    ["pg_dump", "--data-only", "--no-owner", "--exclude-table", MIGRATIONS,
     "--file", str(folder / "rows.sql"), "--dbname", settings.database_url], check=True)
held = keys()
for n, key in enumerate(held):
    (folder / "files" / str(n)).write_bytes(store.open_read(key)["Body"].read())
# last, so a state is there only once it is whole
(folder / "files.json").write_text(json.dumps(held))
"""
)
# The rows are emptied and loaded in one transaction: nothing ever reads part of a state.
RESTORE = (
    STATE
    + """
held = json.loads((folder / "files.json").read_text())
for key in keys():
    store.s3.delete_object(Bucket=store.bucket, Key=key)
uploads = store.s3.list_multipart_uploads(Bucket=store.bucket).get("Uploads", [])
for upload in uploads:
    store.s3.abort_multipart_upload(
        Bucket=store.bucket, Key=upload["Key"], UploadId=upload["UploadId"])
for hook in (store.FAULT_FILE, Settings.QUOTA_FILE):
    hook = Path(hook)
    hook.unlink(missing_ok=True)
for n, key in enumerate(held):
    store.put_bytes(key, (folder / "files" / str(n)).read_bytes())
with psycopg.connect(settings.database_url) as conn:
    names = sql.SQL(", ").join(map(sql.Identifier, tables(conn)))
    empty = sql.SQL("TRUNCATE {}").format(names).as_string(conn)
subprocess.run(
    ["psql", "--no-psqlrc", "--quiet", "--set", "ON_ERROR_STOP=1", "--single-transaction",
     "--command", empty, "--file", str(folder / "rows.sql"),
     "--dbname", settings.database_url], check=True, stdout=subprocess.DEVNULL)
"""
)
CONTENTS = (
    STATE
    + """
with psycopg.connect(settings.database_url) as conn:
    rows = {
        t: [row for (row,) in conn.execute(
            sql.SQL("SELECT t::text FROM {} t ORDER BY 1").format(sql.Identifier(t)))]
        for t in tables(conn)
    }
files = {key: hashlib.sha256(store.open_read(key)["Body"].read()).hexdigest() for key in keys()}
print(json.dumps({"rows": rows, "files": files}))
"""
)

# Run inside the container: one pass of a background job (sweep_pending or scrub), with the
# server's own code and settings, exactly as the API process runs it; it prints the job's result.
JOB = """
import sys
from pathlib import Path
from symposium_data.api_keys import ApiKeys, Sealer, key_file_from
from symposium_data.jobs import Jobs
from symposium_data.records import Records
from symposium_data.runtime import Database, PayloadStore, Settings
settings = Settings()
db = Database(settings)
db.open()
keys = ApiKeys(Sealer(key_file_from(Path(settings.path))))
try:
    print(getattr(Jobs(settings, db, PayloadStore(settings), Records(), keys), sys.argv[1])())
finally:
    db.pool.close()
"""


class Output:
    """Every line a process prints, read on a thread as it comes, so a test waits for the line
    it expects rather than guessing when it is written, and the pipe never fills."""

    def __init__(self, stream):
        self.lines, self.ended = [], False
        self.changed = threading.Condition()
        self.reader = threading.Thread(target=self._read, args=(stream,), daemon=True)
        self.reader.start()

    def _read(self, stream):
        for line in stream:
            with self.changed:
                self.lines.append(line)
                self.changed.notify_all()
        with self.changed:
            self.ended = True
            self.changed.notify_all()

    def text(self) -> str:
        with self.changed:
            return "".join(self.lines)

    def wait_for(self, text: str) -> str:
        """Wait until a line holding `text` is printed. -> that line."""

        def found():
            return next((line for line in self.lines if text in line), None)

        with self.changed:
            self.changed.wait_for(lambda: found() or self.ended, timeout=MAX_WAIT)
            line = found()
        assert line, f"never printed {text!r}:\n{self.text()}"
        return line

    def end(self) -> str:
        """Wait for the end of the output, which comes only once every process writing to it
        has exited, its last line written. -> all of it."""
        self.reader.join(MAX_WAIT)
        assert not self.reader.is_alive(), f"the output never ended:\n{self.text()}"
        return self.text()


# What a line looks like when it says why something failed. supervisord restarts a program
# that dies, so the same line arrives again every few seconds: each is reported once, with a
# count, which is also what tells a one-off apart from a loop.
TROUBLE = re.compile(
    r"FATAL|PANIC|CRIT|ERROR|Permission denied|exited: \S+ \(exit status"
)


def diagnose(log: str, context: int = 1200) -> str:
    """The lines of `log` that say why, each once, then its last `context` characters."""
    counts = {}
    for line in log.splitlines():
        line = line.strip()
        if TROUBLE.search(line):
            counts[line] = counts.get(line, 0) + 1
    said = [
        f"{line}{f'  (x{n})' if n > 1 else ''}" for line, n in list(counts.items())[:25]
    ]
    if len(counts) > 25:
        said.append(f"… and {len(counts) - 25} more")
    heading = "\n".join(said) if said else "(nothing in the log says why)"
    return f"{heading}\n\n--- the last {context} characters ---\n{log[-context:]}"


def docker(*args, check=True, input=None):
    result = subprocess.run(
        ["docker", *args], capture_output=True, text=True, input=input, timeout=MAX_WAIT
    )
    if check and result.returncode != 0:
        raise RuntimeError(f"docker {' '.join(args)}: {result.stderr.strip()[-600:]}")
    return result


class Server:
    """The session's data-server container and the volume holding its state."""

    def __init__(self, env: dict):
        self.env = env
        self.name = f"sdtest-{uuid.uuid4().hex[:10]}"
        self.volume = f"{self.name}-vol"
        self.url = ""

    def start(self, key_file: Path | None = None, image: str | None = None, wait=True):
        """Create the container from `image` (the image under test by default), copy the root
        key file onto its volume when one is given (as an operator places it), and start it.
        Without a key file it starts non-operational, for a suite that onboards it the way an
        operator does."""
        # Docker assigns the host port itself: picking a "free" port first races with
        # anything else that grabs it before the container binds. The host alias lets the
        # server reach a stub a test runs on this machine.
        cmd = ["create", "--name", self.name, "-p", "127.0.0.1::8080"]
        cmd += ["--add-host=host.docker.internal:host-gateway"]
        cmd += ["-v", f"{self.volume}:/apps"]
        for key, value in self.env.items():
            cmd += ["-e", f"{key}={value}"]
        docker(*cmd, image or IMAGE)
        if key_file is not None:
            docker("cp", str(key_file), f"{self.name}:/apps/{key_file.name}")
        docker("start", self.name)
        mapped = docker("port", self.name, "8080").stdout.splitlines()[0].strip()
        self.url = f"http://127.0.0.1:{mapped.rsplit(':', 1)[1]}"
        if wait:
            self.wait()
        return self

    def upgrade(self, wait=True):
        """Replace the container with one of the image under test on the same volume, as an
        operator upgrades a server in place."""
        docker("rm", "-f", self.name, check=False)
        return self.start(wait=wait)

    def wait(self):
        deadline = time.monotonic() + MAX_WAIT
        while time.monotonic() < deadline:
            try:
                r = HTTP.get(self.url + "/v1/status")
                if r.status_code == 200 and r.json().get("s3") == "ok":
                    return r.json()
            except httpx.HTTPError:
                pass
            time.sleep(0.2)
        raise RuntimeError(f"{self.name} never became healthy:\n{self.diagnosis()}")

    def api_status(self) -> str:
        """supervisord's line for the API process: its state and pid."""
        return self.exec(*SUPERVISORCTL, "status", "api-server").stdout.strip()

    def api_pid(self) -> str | None:
        found = re.search(r"\bpid (\d+)", self.api_status())
        return found.group(1) if found else None

    def restart_api(self, signal: str = "TERM"):
        """End the API process only; supervisord starts it again and the container keeps
        running. It first waits for supervisord to count the process as RUNNING (up for its
        first 5 s): one ended before that is a failed start, and after a few supervisord
        gives up on it."""
        deadline = time.monotonic() + MAX_WAIT
        while "RUNNING" not in self.api_status():
            assert time.monotonic() < deadline, (
                f"the API never ran: {self.api_status()}"
            )
            time.sleep(0.2)
        result = self.exec(*SUPERVISORCTL, "signal", signal, "api-server")
        assert result.returncode == 0, result.stdout + result.stderr

    def restarted(self) -> dict:
        """Restart the API and wait until the new process answers. -> its /v1/status. With
        the old pid gone from supervisord's report, the answer is the new process's."""
        old = self.api_pid()
        self.restart_api()
        deadline = time.monotonic() + MAX_WAIT
        while not (self.api_pid() not in (None, old) and self.answering()):
            assert time.monotonic() < deadline, (
                f"the API never answered again ({self.api_status()})"
            )
            time.sleep(0.2)
        return self.status()

    def answering(self) -> bool:
        try:
            return HTTP.get(self.url + "/v1/status").status_code == 200
        except httpx.HTTPError:
            return False

    def status(self) -> dict:
        return HTTP.get(self.url + "/v1/status").json()

    def exec(self, *args, input=None):
        return docker("exec", "-i", self.name, *args, input=input, check=False)

    def logs(self) -> str:
        result = docker("logs", self.name, check=False)
        return result.stdout + result.stderr

    def diagnosis(self, context: int = 1200) -> str:
        """Why the container is not working: the lines that say so, then the tail.

        The tail alone is no use. SeaweedFS prints a heartbeat every 30 seconds while a
        failing program dies in the first one, so whatever went wrong is thousands of lines
        above the end, however much of the end is shown."""
        return diagnose(self.logs(), context)

    def wait_for_log(self, text: str) -> str:
        """Wait until the container's log holds `text`. -> the line that carries it."""
        deadline = time.monotonic() + MAX_WAIT
        while time.monotonic() < deadline:
            line = next((ln for ln in self.logs().splitlines() if text in ln), None)
            if line is not None:
                return line
            time.sleep(0.2)
        raise RuntimeError(f"{self.name} never logged {text!r}:\n{self.diagnosis()}")

    def reset(self):
        """Empty every community, file and payload; root's binding stays."""
        result = self.exec("/opt/venv/bin/python", "-c", RESET)
        assert result.returncode == 0, result.stderr[-2000:]

    def _state(self, code: str, name: str) -> str:
        result = self.exec("/opt/venv/bin/python", "-c", code, name)
        assert result.returncode == 0, f"state {name!r}: {result.stderr[-2000:]}"
        return result.stdout

    def save(self, name: str):
        """Keep every row and file the server holds now, in the container, as `name`."""
        self._state(SAVE, name)

    def restore(self, name: str):
        """Put back exactly what save() kept as `name`, in place of all the server holds."""
        self._state(RESTORE, name)

    def contents(self) -> dict:
        """Every row of every table, and the sha256 of every file, as the server holds them."""
        return json.loads(self._state(CONTENTS, ""))

    def job(self, name: str) -> int:
        """One pass of a background job, run to its end. -> its result."""
        result = self.exec("/opt/venv/bin/python", "-c", JOB, name)
        assert result.returncode == 0, result.stderr[-2000:]
        return int(result.stdout.strip())

    def sweep(self) -> int:
        """One janitor pass. -> how many items still wait for a retry."""
        return self.job("sweep_pending")

    def scrub(self) -> int:
        """One scrub pass. -> how many payloads did not match their digest."""
        return self.job("scrub")

    def remove(self):
        docker("rm", "-f", "-v", self.name, check=False)
        docker("volume", "rm", "-f", self.volume, check=False)


# ── keys and file headers, as the clients make them ─────────────────────────────────────────
class OwnerKey:
    """An owner's Ed25519 key pair, as a member's keystore would hold it."""

    def __init__(self):
        self.private = Ed25519PrivateKey.generate()
        raw = self.private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self.jwk = {
            "kty": "OKP",
            "crv": "Ed25519",
            "x": base64.urlsafe_b64encode(raw).rstrip(b"=").decode(),
        }

    def jwk_text(self) -> str:
        return json.dumps(self.jwk)

    def sign(self, message: str) -> str:
        return (
            base64.urlsafe_b64encode(self.private.sign(message.encode()))
            .rstrip(b"=")
            .decode()
        )


def place_key(directory: Path, handle: str, key: OwnerKey) -> Path:
    """The public key file as `admin-config` writes it: admin_pub_<handle>.key, mode 0644."""
    path = directory / f"admin_pub_{handle}.key"
    path.write_text(key.jwk_text())
    path.chmod(0o644)
    return path


def b64u_json(value) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()


def repr_digest(data: bytes) -> str:
    return "sha-256=:" + base64.b64encode(hashlib.sha256(data).digest()).decode() + ":"


def file_headers(data: bytes, metadata=None) -> dict:
    headers = {
        "Repr-Digest": repr_digest(data),
        "Content-Type": "application/octet-stream",
        # a file is created only where its name holds none
        "If-None-Match": "*",
    }
    if metadata is not None:
        headers["X-Data-Metadata"] = b64u_json(metadata)
    return headers
