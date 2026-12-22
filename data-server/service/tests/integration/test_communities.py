"""Communities as tenants: explicit creation with a first community admin, slug names
that are unique ignoring case, users homed in one community each, and server-level users that
work in every community."""

import os
import threading

import pytest
from conftest import (
    Owner,
    assert_consistent,
    community_with,
    create_community,
    enroll,
    file_headers,
    init_root,
    psql,
    set_quota,
    steward_of,
    until_sql,
)
from harness import HTTP


@pytest.fixture
def root(server):
    return init_root(server)


def create(server, root, name, steward="steward"):
    return HTTP.post(
        f"{server.url}/v1/communities",
        json={"name": name, "admin": steward},
        headers=root.headers(),
    )


def test_a_server_admin_creates_communities_idempotently(server, root):
    first = create(server, root, "comm1")
    assert first.status_code == 201 and first.json()["created"] is True
    invite = first.json()["admin_invite"]
    assert invite["handle"] == "steward" and invite["community"] == "comm1"
    assert invite["roles"] == [{"role": "community-admin", "collections": None}]
    again = create(server, root, "comm1")
    assert again.status_code == 200 and again.json() == {
        "name": "comm1",
        "created": False,
    }
    create(server, root, "Comm2")

    listed = HTTP.get(f"{server.url}/v1/communities", headers=root.headers()).json()
    assert [c["name"] for c in listed["communities"]] == ["comm1", "Comm2"]
    # the default collections exist from the start
    for collection in ("inbox", "files", "record"):
        r = HTTP.get(
            f"{server.url}/v1/communities/comm1/collections/{collection}/changes",
            headers=root.headers(),
        )
        assert r.status_code == 200, r.text

    no_admin = HTTP.post(
        f"{server.url}/v1/communities", json={"name": "x"}, headers=root.headers()
    )
    assert no_admin.status_code == 422
    assert (
        HTTP.post(f"{server.url}/v1/communities", json={"name": "x", "admin": "a"})
    ).status_code == 401
    lyra = Owner(server, "lyra", community="comm1")
    assert enroll(root.at("comm1"), lyra, "comm1").status_code == 201
    mine = HTTP.post(
        f"{server.url}/v1/communities",
        json={"name": "mine", "admin": "lyra"},
        headers=lyra.headers(),
    )
    assert mine.status_code == 403


@pytest.mark.parametrize(
    "name",
    [
        "x" * 21,
        "my comm",
        "my-comm",
        "comm.1",
        "",
    ],
)
def test_community_names_must_be_slugs(server, root, name):
    assert create(server, root, name).status_code == 400


def test_admin_is_a_privileged_name(server, root):
    for name in ("admin", "Admin"):
        r = create(server, root, name)
        assert r.status_code == 400, name
        assert r.json()["detail"] == "'admin' is a privileged name and not allowed"


def test_any_other_slug_names_a_community_route_words_included(server, root):
    """No server-wide route shares a community's path segment, so every other slug is free."""
    for name in ("status", "users", "invites"):
        assert create(server, root, name).status_code == 201, name
    assert HTTP.get(f"{server.url}/v1/status").json()["mode"] == "operational"


def test_names_are_unique_and_matched_ignoring_case(server, root):
    assert create(server, root, "x" * 20).status_code == 201  # the longest slug
    assert create(server, root, "Comm1").status_code == 201
    clash = create(server, root, "comm1")
    assert clash.status_code == 400 and "already exists" in clash.json()["detail"]

    lyra = Owner(server, "lyra", community="Comm1")
    assert enroll(root.at("Comm1"), lyra, "Comm1").status_code == 201
    lyra.community = "COMM1"  # any case reaches Comm1
    me = HTTP.get(lyra.server.url + "/v1/me", headers=lyra.headers()).json()
    assert me["community"] == "Comm1"

    for path in ("my-comm", "x" * 21, "nowhere"):
        r = HTTP.get(f"{server.url}/v1/communities/{path}", headers=root.headers())
        assert r.status_code == 404, path


def test_one_handle_is_an_independent_user_in_each_community(server, root):
    create_community(server, root, "comm1")
    create_community(server, root, "comm2")
    lyra1 = Owner(server, "lyra", community="comm1")
    lyra2 = Owner(server, "lyra", community="comm2")  # another key: a different person
    assert enroll(root.at("comm1"), lyra1, "comm1").status_code == 201
    assert enroll(root.at("comm2"), lyra2, "comm2").status_code == 201

    # each key signs in only to its own community, and each session works only there
    assert Owner(server, "lyra", lyra1.key, "comm2").sign_in().status_code == 401
    assert Owner(server, "lyra", lyra2.key, "comm1").sign_in().status_code == 401
    wrong = HTTP.get(
        f"{server.url}/v1/communities/comm2/collections", headers=lyra1.headers()
    )
    assert wrong.status_code == 403 and "belongs to comm1" in wrong.json()["detail"]
    me = HTTP.get(f"{server.url}/v1/me", headers=lyra1.headers()).json()
    assert me["community"] == "comm1"  # the caller's own community

    fid = lyra1.put("comm1", "files", "a.csv", b"comm1 data").json()["file_id"]
    lyra2.community = "comm2"
    assert lyra2.get(fid).status_code == 404  # not a file of comm2


def test_a_server_level_user_works_in_every_community_and_on_no_roster(server, root):
    create_community(server, root, "comm1")
    create_community(server, root, "comm2")
    me = HTTP.get(f"{server.url}/v1/me", headers=root.headers()).json()
    assert me["community"] is None and me["context"]["community"] is None
    assert {"communities", "delegate"} <= set(me["context"]["grants"])
    for community in ("comm1", "comm2"):
        roster = HTTP.get(
            f"{server.url}/v1/communities/{community}/users", headers=root.headers()
        ).json()
        assert roster["server_users"] == ["demo-admin"]
        assert "demo-admin" not in [r["handle"] for r in roster["users"]]
    clash = root.invite(
        "demo-admin",
        [{"role": "community-member", "collections": ["*"]}],
        community="comm1",
    )
    assert clash.status_code == 409 and "server-level" in clash.json()["detail"]


def test_a_holder_of_communities_writes_without_quota(server, root):
    set_quota(server, 10)
    create_community(server, root, "comm1")
    lyra = Owner(server, "lyra", community="comm1")
    enroll(root.at("comm1"), lyra, "comm1")
    assert lyra.put("comm1", "files", "big.bin", b"x" * 100).status_code == 413
    assert (
        root.at("comm1").put("comm1", "files", "big.bin", b"x" * 100).status_code == 201
    )


# ── deleting a community ────────────────────────────────────────────────────────────────────
def delete(server, caller, name):
    return HTTP.delete(f"{server.url}/v1/communities/{name}", headers=caller.headers())


def stored(owner, community, name, data: bytes) -> dict:
    r = owner.put(community, "files", name, data)
    assert r.status_code == 201, r.text
    return r.json()


def left_in(server, name: str) -> dict:
    """What the database still holds of a community, by table."""
    counts = {
        "communities": f"SELECT count(*) FROM communities WHERE name = '{name}'",
        "collections": f"SELECT count(*) FROM collections WHERE community = '{name}'",
        "files": f"SELECT count(*) FROM files WHERE community = '{name}'",
        "users": f"SELECT count(*) FROM users WHERE home = '{name}'",
        "api_keys": f"SELECT count(*) FROM api_keys WHERE community = '{name}'",
        "invites": f"SELECT count(*) FROM invites WHERE home = '{name}'",
        "ports": f"SELECT count(*) FROM ports WHERE community = '{name}'",
        "api_index_position": (
            f"SELECT count(*) FROM api_index_position WHERE community = '{name}'"
        ),
    }
    return {table: int(psql(server, sql)) for table, sql in counts.items()}


def test_a_server_admin_deletes_a_community_whole(server, root):
    _, owners = community_with(server, ("lyra",), community="gone")
    lyra = owners["lyra"]
    _, kept = community_with(server, ("vega",), community="kept")
    vega = kept["vega"]
    stored(lyra, "gone", "a.txt", b"gone's bytes")
    stored(lyra, "gone", "b.txt", b"more of gone's bytes")
    keep = stored(vega, "kept", "c.txt", b"kept's bytes")
    app = lyra.issue("app")
    root.at("gone").invite(
        "pending",
        [{"role": "community-member", "collections": ["*"]}],
        community="gone",
    )

    assert delete(server, root, "gone").status_code == 204
    assert (
        psql(server, "SELECT count(*) FROM retired_communities WHERE name = 'gone'")
        == "1"
    )
    assert (
        HTTP.get(
            f"{server.url}/v1/communities/gone", headers=root.headers()
        ).status_code
        == 404
    )
    listed = HTTP.get(f"{server.url}/v1/communities", headers=root.headers()).json()
    assert [c["name"] for c in listed["communities"]] == ["kept"]
    assert not any(left_in(server, "gone").values()), left_in(server, "gone")
    # its users' keys are gone with it
    me = HTTP.get(
        f"{server.url}/v1/me", headers={"Authorization": f"Bearer {app['key']}"}
    )
    assert me.status_code == 401
    # its payloads are purging, and the janitor frees their bytes
    states = (
        "SELECT string_agg(DISTINCT state, ',') FROM payloads WHERE community = 'gone'"
    )
    assert psql(server, states) == "purging"
    assert server.sweep() == 0
    assert psql(server, states) == "purged"
    assert_consistent(server)
    # the other community is untouched
    assert vega.get(keep["file_id"], 1).content == b"kept's bytes"
    assert delete(server, root, "gone").status_code == 404


def test_a_deleted_name_is_retired(server, root):
    _, owners = community_with(server, ("lyra",), community="again")
    stored(owners["lyra"], "again", "a.txt", b"the first community's")
    assert delete(server, root, "again").status_code == 204

    for name in ("again", "AGAIN"):
        refused = create(server, root, name)
        assert refused.status_code == 409, refused.text
        assert "retired" in refused.json()["detail"]
    assert left_in(server, "again")["communities"] == 0
    assert (
        psql(server, "SELECT count(*) FROM retired_communities WHERE name = 'again'")
        == "1"
    )
    # a link into the retired community answers 404
    gone = HTTP.get(
        f"{server.url}/v1/communities/again/collections/files/changes",
        headers=root.headers(),
    )
    assert gone.status_code == 404
    # another name is free as before
    assert create(server, root, "again2").status_code == 201


def test_deleting_takes_communities_and_waits_for_a_port_of_it(server, root):
    steward = steward_of(server, "demo")
    assert delete(server, steward, "demo").status_code == 403
    assert delete(server, root, "nowhere").status_code == 404
    psql(
        server,
        "INSERT INTO ports (community, requested_by, source) "
        "VALUES ('demo', 'root', 'https://source.example.org')",
    )
    refused = delete(server, root, "demo")
    assert refused.status_code == 409 and "port" in refused.json()["detail"]
    assert left_in(server, "demo")["communities"] == 1
    psql(server, "UPDATE ports SET state = 'failed' WHERE community = 'demo'")
    assert delete(server, root, "demo").status_code == 204


def test_an_upload_racing_the_deletion_answers_404(server, root):
    _, owners = community_with(server, ("lyra",), community="race")
    lyra = owners["lyra"]
    data = os.urandom(3 * 1024 * 1024)
    streaming, resume = threading.Event(), threading.Event()

    def body():
        yield data[: 1024 * 1024]
        streaming.set()
        resume.wait(60)
        yield data[1024 * 1024 :]

    answer = {}

    def upload():
        answer["r"] = HTTP.put(
            f"{server.url}/v1/communities/race/collections/files/files/big.bin",
            content=body(),
            headers={**lyra.headers(), **file_headers(data), "If-None-Match": "*"},
        )

    t = threading.Thread(target=upload)
    t.start()
    assert streaming.wait(60)
    # the name is reserved before any bytes stream
    until_sql(
        server,
        "SELECT count(*) FROM files WHERE community = 'race' AND state = 'reserved'",
        "1",
        "the upload's reservation",
    )
    assert delete(server, root, "race").status_code == 204
    resume.set()
    t.join(120)
    assert answer["r"].status_code == 404, answer["r"].text
    assert_consistent(server)
