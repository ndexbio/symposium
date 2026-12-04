"""`POST /v1/memberships`: the communities signed entries reach with an access, each with the
user context to use there, and at goal depth each community's current research goals."""

import json

from conftest import (
    Owner,
    OwnerKey,
    community_with,
    create_community,
    enroll,
    init_root,
)
from harness import HTTP

MEMBER = [{"role": "community-member", "collections": ["*"]}]
OBSERVER = [{"role": "community-observer", "collections": ["*"]}]


def entry(owner, community=None, key=None, handle=None):
    """A signed entry: `<community>|<handle>` signed with the owner's key (or `key`)."""
    community = community or owner.community
    handle = handle or owner.handle
    signature = (key or owner.key).sign(f"{community}|{handle}")
    return {"community": community, "handle": handle, "signature": signature}


def memberships(server, entries, access="read", depth="community", where=None, **extra):
    body = {"access": access, "depth": depth, "entries": entries, **extra}
    if where is not None:
        body["where"] = where
    return HTTP.post(f"{server.url}/v1/memberships", json=body)


def answered(response) -> dict:
    assert response.status_code == 200, response.text
    return {c["community"]: c for c in response.json()["communities"]}


def goal(name, created, owner, title=None, supersedes=None, rationale=None, **props):
    header = {
        "name": name,
        "type": "ResearchGoal",
        "created": created,
        "published_by": f"@{owner.handle}",
        **props,
    }
    if title is not None:
        header["title"] = title
    if supersedes:
        header["supersedes"] = [f"@{supersedes}"]
        header["supersedes_rationale"] = rationale or "revised"
    return {"artifact": header, "objects": []}


def accept(root, owner, community, doc):
    """Into the community's record as the gate puts it there: submitted to `inbox` by its
    member, promoted to `record` by the root, marked a record artifact."""
    name = doc["artifact"]["name"]
    data = json.dumps(doc).encode()
    submitted = owner.put(
        community,
        "inbox",
        f"{name}.json",
        data,
        metadata={"symposium_submission": True},
        content_type="application/json",
    )
    assert submitted.status_code == 201, submitted.text
    at = root.at(community)
    promoted = HTTP.post(
        at.url("/collections/record/files"),
        json={
            "from": f"symposium-data:{submitted.json()['file_id']}@v1",
            "name": f"ResearchGoal_{name}.json",
            "metadata": {"symposium_record": True},
        },
        headers=at.headers(),
    )
    assert promoted.status_code == 201, promoted.text


def status_id(server) -> str:
    return HTTP.get(f"{server.url}/v1/status").json()["server_id"]


# ── who is answered ─────────────────────────────────────────────────────────────────────────
def test_a_member_s_signed_entry_answers_its_community_with_no_key(server):
    _, owners = community_with(server, members=("lyra",))
    lyra = owners["lyra"]
    r = memberships(server, [entry(lyra)])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["server_id"] == status_id(server)
    assert body["communities"] == [{"community": "demo", "user_context": "demo/lyra"}]


def test_two_handles_in_one_community_answer_it_once(server):
    _, owners = community_with(server, members=("lyra", "vega"))
    lyra, vega = owners["lyra"], owners["vega"]
    got = answered(memberships(server, [entry(vega), entry(lyra)]))
    assert got == {"demo": {"community": "demo", "user_context": "demo/vega"}}


def test_entries_for_two_communities_answer_both(server):
    root, owners = community_with(server, members=("lyra",))
    create_community(server, root, "other")
    vega = Owner(server, "vega", community="other")
    assert enroll(root.at("other"), vega, "other").status_code == 201
    got = answered(memberships(server, [entry(owners["lyra"]), entry(vega)]))
    assert set(got) == {"demo", "other"}
    assert got["other"]["user_context"] == "other/vega"


def test_a_server_level_user_reaches_a_community_it_names(server):
    root, _ = community_with(server, members=("lyra",))
    got = answered(memberships(server, [entry(root, community="demo")]))
    assert got == {"demo": {"community": "demo", "user_context": f"demo/{root.handle}"}}


def test_the_community_s_own_user_is_chosen_over_a_server_level_one(server):
    root, owners = community_with(server, members=("lyra",))
    got = answered(
        memberships(server, [entry(root, community="demo"), entry(owners["lyra"])])
    )
    assert got["demo"]["user_context"] == "demo/lyra"


# ── access ──────────────────────────────────────────────────────────────────────────────────
def test_publish_lists_a_member_holding_it_and_never_a_read_only_one(server):
    root, owners = community_with(server, members=("lyra",))
    olive = Owner(server, "olive")
    assert enroll(root.at("demo"), olive, "demo", roles=OBSERVER).status_code == 201

    assert answered(memberships(server, [entry(owners["lyra"])], access="publish")) == {
        "demo": {"community": "demo", "user_context": "demo/lyra"}
    }
    assert answered(memberships(server, [entry(olive)], access="publish")) == {}
    both = memberships(server, [entry(olive), entry(owners["lyra"])], access="publish")
    assert answered(both)["demo"]["user_context"] == "demo/lyra"
    # read: the read-only member and the server-level user are listed
    assert answered(memberships(server, [entry(olive)]))["demo"]["user_context"] == (
        "demo/olive"
    )
    assert "demo" in answered(memberships(server, [entry(root, community="demo")]))


# ── entries left out ────────────────────────────────────────────────────────────────────────
def test_entries_that_do_not_verify_are_left_out_and_the_rest_answered(server):
    root, owners = community_with(server, members=("lyra", "vega", "rigel"))
    lyra, vega, rigel = owners["lyra"], owners["vega"], owners["rigel"]
    create_community(server, root, "other")
    good = entry(lyra)

    another_key = entry(vega, key=OwnerKey())
    unknown = entry(Owner(server, "nobody"))
    signed_for_a = entry(rigel, community="other")
    presented_as_b = {**signed_for_a, "community": "demo"}
    no_community = entry(lyra, community="nowhere")
    admin_wrong_key = entry(root, community="demo", key=OwnerKey())
    removed = Owner(server, "gone")
    assert enroll(root.at("demo"), removed, "demo").status_code == 201
    removed_entry = entry(removed)
    assert (
        HTTP.delete(root.user_url("gone", "demo"), headers=root.headers()).status_code
        == 200
    )

    r = memberships(
        server,
        [
            another_key,
            unknown,
            presented_as_b,
            no_community,
            admin_wrong_key,
            removed_entry,
            good,
        ],
    )
    assert r.status_code == 200, r.text
    assert r.json()["communities"] == [
        {"community": "demo", "user_context": "demo/lyra"}
    ]


def test_the_old_key_after_a_rotation_is_left_out(server):
    _, owners = community_with(server, members=("lyra",))
    lyra = owners["lyra"]
    old = entry(lyra)
    new_key = OwnerKey()
    nonce = lyra.challenge()
    rotated = HTTP.post(
        f"{server.url}/v1/me/keys",
        json={
            "public_jwk": new_key.jwk,
            "nonce": nonce,
            "signature": new_key.sign(nonce),
        },
        headers=lyra.headers(),
    )
    assert rotated.status_code == 200, rotated.text
    assert answered(memberships(server, [old])) == {}
    assert "demo" in answered(memberships(server, [entry(lyra, key=new_key)]))


def test_the_community_is_answered_as_the_entry_spelled_it(server):
    root = init_root(server)
    create_community(server, root, "Field_Lab")
    lyra = Owner(server, "lyra", community="Field_Lab")
    assert enroll(root.at("Field_Lab"), lyra, "Field_Lab").status_code == 201
    got = answered(memberships(server, [entry(lyra, community="field_lab")]))
    assert got == {
        "field_lab": {"community": "field_lab", "user_context": "field_lab/lyra"}
    }


# ── goals ───────────────────────────────────────────────────────────────────────────────────
def test_goal_depth_lists_current_goals_matching_where(server):
    root, owners = community_with(server, members=("lyra",))
    lyra = owners["lyra"]
    skill = {"skill": "survey-skill"}
    accept(root, lyra, "demo", goal("g_a_v1", "2026-11-01T00:00:00Z", lyra, **skill))
    accept(
        root,
        lyra,
        "demo",
        goal(
            "g_a_v2",
            "2026-11-02T00:00:00Z",
            lyra,
            title="Drought and soil",
            supersedes="g_a_v1",
            **skill,
        ),
    )
    accept(root, lyra, "demo", goal("g_b_v1", "2026-11-03T00:00:00Z", lyra, **skill))
    accept(
        root,
        lyra,
        "demo",
        goal(
            "g_b_v2",
            "2026-11-04T00:00:00Z",
            lyra,
            supersedes="g_b_v1",
            rationale="Withdrawn by @lyra: out of scope",
            **skill,
        ),
    )
    accept(
        root,
        lyra,
        "demo",
        goal("g_c_v1", "2026-11-05T00:00:00Z", lyra, skill="another-skill"),
    )

    community = memberships(server, [entry(lyra)])
    assert "goals" not in answered(community)["demo"]

    got = answered(memberships(server, [entry(lyra)], depth="goal", where=skill))
    assert got["demo"]["goals"] == [
        {
            "name": "g_a_v2",
            "title": "Drought and soil",
            "created": "2026-11-02T00:00:00Z",
        }
    ]
    everything = answered(memberships(server, [entry(lyra)], depth="goal"))
    assert [g["name"] for g in everything["demo"]["goals"]] == ["g_a_v2", "g_c_v1"]
    assert everything["demo"]["goals"][1]["title"] == ""


# ── requests that do not fit ────────────────────────────────────────────────────────────────
def test_a_request_that_does_not_fit_answers_400(server):
    _, owners = community_with(server, members=("lyra",))
    one = [entry(owners["lyra"])]
    url = f"{server.url}/v1/memberships"
    for body in (
        {"depth": "community", "entries": one},
        {"access": "write", "depth": "community", "entries": one},
        {"access": "read", "depth": "community", "entries": one * 501},
        {"access": "read", "depth": "community", "entries": [{"community": "demo"}]},
        {"access": "read", "depth": "community", "entries": []},
    ):
        r = HTTP.post(url, json=body)
        assert r.status_code == 400, (body, r.text)
        assert "detail" in r.json()
    # no body at all, and a body that is not JSON
    for content in (b"", b"not json"):
        r = HTTP.post(
            url, content=content, headers={"Content-Type": "application/json"}
        )
        assert r.status_code == 400, (content, r.text)
        assert "detail" in r.json()
