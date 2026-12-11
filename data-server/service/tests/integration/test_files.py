"""Files and versions: streaming, integrity, versions, tombstones, the clock, quota,
purge, the janitor and the scrub."""

import base64
import hashlib
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import pairwise

import pytest
from conftest import (
    EXPIRED,
    assert_consistent,
    community_with,
    psql,
    purge,
    repr_digest,
    set_quota,
)
from harness import HTTP

SIZE = 5 * 1024 * 1024  # 5 MiB, streamed in 1 MiB chunks (below one 8 MiB S3 part)


@pytest.fixture
def demo(server):
    root, owners = community_with(server)
    return server, root, owners


def test_round_trip_with_headers_and_stat(demo):
    _, _, owners = demo
    lyra = owners["lyra"]
    data = b"gene,score\nBST2,0.91\n"
    r = lyra.put("demo", "files", "scores.csv", data, {"produced_by": "@x"}, "text/csv")
    assert r.status_code == 201, r.text
    v1 = r.json()
    assert v1["citation"] == f"symposium-data:{v1['file_id']}@v1"
    assert v1["sha256"] == hashlib.sha256(data).hexdigest() and v1["size"] == len(data)
    assert v1["created_by"] == "lyra" and v1["key_id"]
    assert v1["prev"] is None and v1["next"] is None and v1["latest"] == 1

    got = lyra.get(v1["file_id"], 1)
    assert got.status_code == 200 and got.content == data
    assert got.headers["repr-digest"] == repr_digest(data)
    assert got.headers["x-data-version"] == "1"
    assert got.headers["x-data-deleted"] == "false"
    assert got.headers["content-type"].startswith("text/csv")
    assert 'rel="latest"' in got.headers["link"]
    stat = lyra.stat(v1["file_id"], 1).json()
    assert stat["metadata"] == {"produced_by": "@x"} and stat["integrity"] == "ok"


def test_a_streamed_upload_round_trips_verified(demo):
    _, _, owners = demo
    lyra = owners["lyra"]
    block = os.urandom(1024 * 1024)
    sha = hashlib.sha256()
    for i in range(SIZE // len(block)):
        sha.update(block[i % 7 :] + block[: i % 7])
    digest = sha.digest()

    def body():
        for i in range(SIZE // len(block)):
            yield block[i % 7 :] + block[: i % 7]

    headers = {
        **lyra.headers(),
        "If-None-Match": "*",
        "Repr-Digest": "sha-256=:" + base64.b64encode(digest).decode() + ":",
        "X-Data-Size": str(SIZE),
    }
    r = HTTP.put(
        f"{lyra.server.url}/v1/communities/demo/collections/files/files/big.bin",
        content=body(),
        headers=headers,
    )
    assert r.status_code == 201, r.text
    assert r.json()["size"] == SIZE

    down = hashlib.sha256()
    size = 0
    with HTTP.stream(
        "GET",
        f"{lyra.server.url}/v1/communities/demo/files/{r.json()['file_id']}/versions/1",
        headers=lyra.headers(),
    ) as resp:
        assert resp.status_code == 200
        for chunk in resp.iter_bytes(1024 * 1024):
            down.update(chunk)
            size += len(chunk)
    assert size == SIZE and down.digest() == digest


def test_digest_mismatch_leaves_no_payload_row_or_object(demo):
    server, _, owners = demo
    lyra = owners["lyra"]
    before = psql(server, "SELECT count(*) FROM payloads")
    data = os.urandom(12 * 1024 * 1024)  # large enough to use a multipart upload
    r = HTTP.put(
        f"{server.url}/v1/communities/demo/collections/files/files/bad.bin",
        content=data,
        headers={
            **lyra.headers(),
            "If-None-Match": "*",
            "Repr-Digest": repr_digest(b"something else"),
        },
    )
    assert r.status_code == 400
    assert psql(server, "SELECT count(*) FROM payloads") == before
    assert psql(server, "SELECT count(*) FROM files WHERE name = 'bad.bin'") == "0"
    assert_consistent(server)


def test_identical_content_is_stored_once(demo):
    server, _, owners = demo
    data = b"same bytes"
    a = owners["lyra"].put("demo", "files", "a.txt", data).json()
    b = owners["vega"].put("demo", "files", "b.txt", data).json()
    assert a["sha256"] == b["sha256"] and a["file_id"] != b["file_id"]
    assert (
        psql(server, f"SELECT count(*) FROM payloads WHERE sha256 = '{a['sha256']}'")
        == "1"
    )
    assert_consistent(server)


def test_one_members_identical_content_under_two_names_is_charged_once(server):
    # what a skill's sized publishing relies on: a rerun, or a second artifact citing the same
    # file, stores no second copy and spends no more quota, and each name keeps its own record
    set_quota(server, 1000)
    _, owners = community_with(server, ("lyra",))
    lyra = owners["lyra"]
    data = os.urandom(400)
    a = lyra.put("demo", "files", "run_a.part.csv", data, {"artifact": "a"})
    b = lyra.put("demo", "files", "run_b.part.csv", data, {"artifact": "b"})
    assert a.status_code == 201 and b.status_code == 201, b.text
    a, b = a.json(), b.json()
    assert a["sha256"] == b["sha256"]
    assert a["citation"] != b["citation"]
    assert (a["name"], b["name"]) == ("run_a.part.csv", "run_b.part.csv")
    assert lyra.stat(a["file_id"], 1).json()["metadata"] == {"artifact": "a"}
    assert lyra.stat(b["file_id"], 1).json()["metadata"] == {"artifact": "b"}
    assert lyra.get(b["file_id"], 1).content == data
    assert (
        psql(server, f"SELECT count(*) FROM payloads WHERE sha256 = '{a['sha256']}'")
        == "1"
    )
    # charged once: 400 + 500 fits the quota, where 400 + 400 + 500 would not
    assert lyra.put("demo", "files", "c.bin", os.urandom(500)).status_code == 201
    assert lyra.put("demo", "files", "d.bin", os.urandom(200)).status_code == 413
    assert_consistent(server)


def test_versions_links_and_metadata_rules(demo):
    _, _, owners = demo
    lyra = owners["lyra"]
    v1 = lyra.put("demo", "files", "notes.txt", b"one", {"a": 1}).json()
    fid = v1["file_id"]
    v2 = lyra.version(fid, metadata={"b": 2}).json()  # metadata only
    assert (
        v2["version"] == 2
        and v2["sha256"] == v1["sha256"]
        and v2["metadata"] == {"b": 2}
    )
    v3 = lyra.version(fid, data=b"three").json()  # content only keeps the metadata
    assert (
        v3["metadata"] == {"b": 2}
        and v3["sha256"] == hashlib.sha256(b"three").hexdigest()
    )

    links = [(v["version"], v["prev"], v["next"]) for v in _versions(lyra, fid)]
    assert links == [(1, None, 2), (2, 1, 3), (3, 2, None)]
    assert lyra.get(fid, 1).content == b"one"
    assert lyra.get(fid, "latest").headers["x-data-version"] == "3"


def _versions(owner, fid):
    r = HTTP.get(
        f"{owner.server.url}/v1/communities/demo/files/{fid}/versions",
        headers=owner.headers(),
    )
    assert r.status_code == 200, r.text
    return r.json()["versions"]


def test_tombstones_keep_every_version_readable(demo):
    _, _, owners = demo
    lyra = owners["lyra"]
    fid = lyra.put("demo", "files", "withdrawn.txt", b"v1").json()["file_id"]
    lyra.version(fid, data=b"v2")

    tomb = lyra.delete(fid, reason="withdrawn")
    assert tomb.status_code == 200, tomb.text
    tomb = tomb.json()
    assert tomb["version"] == 3 and tomb["deleted"] and tomb["reason"] == "withdrawn"
    assert tomb["sha256"] == hashlib.sha256(b"v2").hexdigest()

    latest = lyra.stat(fid, "latest").json()
    assert latest["version"] == 2 and latest["file_deleted"] is True
    tomb_read = lyra.get(fid, 3)
    assert tomb_read.content == b"v2" and tomb_read.headers["x-data-deleted"] == "true"
    assert lyra.get(fid, 1).content == b"v1"
    assert lyra.delete(fid).status_code == 409

    revived = lyra.version(fid, data=b"v4").json()
    assert revived["version"] == 4 and revived["file_deleted"] is False
    assert lyra.stat(fid, "latest").json()["version"] == 4


def test_only_the_creator_or_admin_changes_a_file(demo):
    _, root, owners = demo
    fid = owners["lyra"].put("demo", "files", "mine.txt", b"lyra's").json()["file_id"]
    vega = owners["vega"]
    assert vega.version(fid, data=b"overwrite").status_code == 403
    assert vega.version(fid, metadata={"x": 1}).status_code == 403
    assert vega.delete(fid).status_code == 403
    assert vega.get(fid).content == b"lyra's"  # still readable by members
    assert root.version(fid, metadata={"reviewed": True}).status_code == 201


def test_errors(demo):
    server, _, owners = demo
    lyra = owners["lyra"]
    assert lyra.put("demo", "files", "dup.txt", b"x").status_code == 201
    assert lyra.put("demo", "files", "dup.txt", b"y").status_code == 412
    assert lyra.put("demo", "nope", "a.txt", b"x").status_code == 404
    assert (
        lyra.put("demo", "record", "a.txt", b"x").status_code == 403
    )  # read-only for members
    # `..` is no file name: the path it makes is no file's (it names the collection)
    assert lyra.put("demo", "files", "..", b"x").status_code in (400, 404, 405)
    missing = "00000000-0000-0000-0000-000000000000"
    assert lyra.stat(missing, 1).status_code == 404
    fid = lyra.put("demo", "files", "f.txt", b"x").json()["file_id"]
    assert lyra.stat(fid, 9).status_code == 404
    assert (
        HTTP.get(f"{server.url}/v1/communities/demo/files/{fid}/versions/1").status_code
        == 401
    )


def test_inbox_takes_marked_submissions_and_replies_only(demo):
    """`inbox` holds submissions (publish) and the gate's replies (gate): a submission is
    private to its submitter and the gate, a reply to its recipients."""
    _, root, owners = demo
    lyra, vega, rigel = owners["lyra"], owners["vega"], owners["rigel"]
    assert lyra.put("demo", "inbox", "plain.json", b"{}").status_code == 403
    fid = lyra.put(
        "demo", "inbox", "sub.json", b"{}", {"symposium_submission": True}
    ).json()["file_id"]
    assert vega.get(fid).status_code == 403
    assert root.get(fid).status_code == 200
    assert (
        lyra.put(
            "demo", "inbox", "fake.json", b"{}", {"symposium_reply": True}
        ).status_code
        == 403
    )
    reply = root.put(
        "demo",
        "inbox",
        "reply.json",
        b"{}",
        {"symposium_reply": True, "recipients": ["vega"]},
    ).json()
    assert vega.get(reply["file_id"]).status_code == 200
    assert rigel.get(reply["file_id"]).status_code == 403


def test_twenty_concurrent_writers_get_a_gap_free_increasing_clock(demo):
    server, _, owners = demo
    lyra = owners["lyra"]
    lyra.headers()  # sign in once, before the threads start
    start = int(
        psql(
            server,
            "SELECT seq FROM collections WHERE community='demo' AND name='files'",
        )
    )
    lock = threading.Lock()
    results = []

    def write(i):
        r = lyra.put("demo", "files", f"c{i}.txt", f"concurrent {i}".encode())
        with lock:
            results.append(r)

    with ThreadPoolExecutor(20) as pool:
        list(pool.map(write, range(20)))
    assert all(r.status_code == 201 for r in results), [r.text for r in results]
    by_seq = sorted((r.json() for r in results), key=lambda v: v["seq"])
    assert [v["seq"] for v in by_seq] == list(range(start + 1, start + 21))
    created = [datetime.fromisoformat(v["created"]) for v in by_seq]
    assert all(a < b for a, b in pairwise(created))


def test_range_requests_return_206(demo):
    _, _, owners = demo
    lyra = owners["lyra"]
    data = bytes(range(256)) * 100
    fid = lyra.put("demo", "files", "range.bin", data).json()["file_id"]
    r = lyra.get(fid, 1, headers={"Range": "bytes=100-199"})
    assert r.status_code == 206
    assert r.content == data[100:200]
    assert r.headers["content-range"] == f"bytes 100-199/{len(data)}"
    assert r.headers["repr-digest"] == repr_digest(data)


def test_suspect_versions_are_flagged(demo):
    server, root, owners = demo
    lyra = owners["lyra"]
    early = lyra.put("demo", "files", "early.txt", b"before").json()
    # suspicion starts after the instant: the early version, created at it, is not suspect
    flagged = HTTP.patch(
        root.user_url("lyra", "demo"),
        json={"suspect_after": early["created"]},
        headers=root.headers(),
    )
    assert flagged.status_code == 200, flagged.text
    late = lyra.put("demo", "files", "late.txt", b"after").json()
    assert lyra.stat(early["file_id"], 1).json()["suspect"] is False
    assert late["suspect"] is True


def test_quota_refuses_with_413(server):
    set_quota(server, 1000)
    _, owners = community_with(server, ("lyra",))
    lyra = owners["lyra"]
    assert lyra.put("demo", "files", "a.bin", os.urandom(600)).status_code == 201
    assert lyra.put("demo", "files", "b.bin", os.urandom(600)).status_code == 413
    assert_consistent(server)


def test_purge_answers_410_and_frees_bytes_when_unshared(demo):
    server, root, owners = demo
    lyra = owners["lyra"]
    v1 = lyra.put("demo", "files", "secret.txt", b"to be purged", {"k": 1}).json()
    fid = v1["file_id"]
    lyra.version(fid, metadata={"k": 2})  # v2 shares v1's payload

    first = purge(root, fid, 1)
    assert first.status_code == 200, first.text
    assert first.json() == {"purged": v1["citation"], "bytes_freed": False}
    gone = lyra.get(fid, 1)
    assert gone.status_code == 410 and gone.json()["metadata"] == {"k": 1}
    assert lyra.get(fid, 2).content == b"to be purged"  # still shared, still served

    second = purge(root, fid, 2)
    assert second.status_code == 200 and second.json()["bytes_freed"] is True
    assert lyra.get(fid, 2).status_code == 410
    assert lyra.stat(fid, 2).json()["purged"] is True
    assert purge(root, fid, 9).status_code == 404
    assert purge(lyra, fid, 2).status_code == 403  # needs `manage` on the collection
    assert_consistent(server)


def test_janitor_sweeps_stale_pending_payloads(server):
    community_with(server, ("lyra",))
    psql(
        server,
        "INSERT INTO payloads (id, state, s3_key, first_owner, created) VALUES "
        "('11111111-1111-1111-1111-111111111111', 'pending', 'payloads/stale', 'lyra', "
        f"{EXPIRED})",
    )
    assert server.sweep() == 0
    assert psql(server, "SELECT count(*) FROM payloads WHERE state = 'pending'") == "0"


def test_scrub_flags_corrupted_content(server):
    _, owners = community_with(server, ("lyra",))
    lyra = owners["lyra"]
    bad = lyra.put("demo", "files", "rot.bin", b"original bytes").json()
    good = lyra.put("demo", "files", "fine.bin", b"untouched bytes").json()
    key = psql(
        server,
        "SELECT p.s3_key FROM payloads p JOIN versions v ON v.payload_id = p.id "
        f"WHERE v.file_id = '{bad['file_id']}'",
    )
    server.exec(
        "/opt/venv/bin/python",
        "-c",
        "from symposium_data.runtime import Settings, PayloadStore;"
        f"PayloadStore(Settings()).put_bytes('{key}', b'bit rot')",
    )
    assert server.scrub() == 1
    assert lyra.stat(bad["file_id"], 1).json()["integrity"] == "mismatch"
    assert lyra.stat(good["file_id"], 1).json()["integrity"] == "ok"
