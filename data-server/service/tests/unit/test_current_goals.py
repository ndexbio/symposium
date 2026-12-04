"""`symposium_rules.goals.current_goals`, the research goals `POST /v1/memberships` answers at goal
depth: each goal by its latest version, withdrawn goals left out, matched against `where`."""

from symposium_rules.goals import current_goals


def goal(name, created, by="lyra", **header):
    return {
        "artifact": {
            "name": name,
            "type": "ResearchGoal",
            "created": created,
            "published_by": f"@{by}",
            **header,
        },
        "objects": [],
    }


def revises(name, created, old, rationale="revised", **header):
    return goal(
        name,
        created,
        supersedes=[f"@{old}"],
        supersedes_rationale=rationale,
        **header,
    )


def names(goals):
    return [g["name"] for g in goals]


def test_a_goal_is_listed_by_its_latest_version_only():
    docs = [
        goal("g_v1", "2026-01-01T00:00:00Z"),
        revises("g_v2", "2026-01-02T00:00:00Z", "g_v1", title="Second"),
    ]
    [current] = current_goals(docs)
    assert current["name"] == "g_v2"
    assert current["created"] == "2026-01-02T00:00:00Z"
    assert current["properties"]["title"] == "Second"


def test_a_branch_resolves_to_the_latest_created():
    docs = [
        goal("g_v1", "2026-01-01T00:00:00Z"),
        revises("g_v2a", "2026-01-03T00:00:00Z", "g_v1"),
        revises("g_v2b", "2026-01-02T00:00:00Z", "g_v1"),
    ]
    assert names(current_goals(docs)) == ["g_v2a"]


def test_a_goal_withdrawn_by_a_member_is_left_out():
    docs = [
        goal("g_v1", "2026-01-01T00:00:00Z"),
        revises("g_v2", "2026-01-02T00:00:00Z", "g_v1", "Withdrawn by @lyra: done"),
        goal("h_v1", "2026-01-03T00:00:00Z"),
    ]
    assert names(current_goals(docs)) == ["h_v1"]


def test_a_withdrawal_by_a_non_member_is_ignored():
    docs = [
        goal("g_v1", "2026-01-01T00:00:00Z"),
        revises("g_v2", "2026-01-02T00:00:00Z", "g_v1", "Withdrawn by @stranger: no"),
    ]
    assert names(current_goals(docs)) == ["g_v2"]


def test_where_matches_every_property():
    docs = [
        goal("a_v1", "2026-01-01T00:00:00Z", skill="s", mode="survey"),
        goal("b_v1", "2026-01-02T00:00:00Z", skill="s", mode="collect"),
        goal("c_v1", "2026-01-03T00:00:00Z", skill="t", mode="survey"),
    ]
    assert names(current_goals(docs, {"skill": "s", "mode": "survey"})) == ["a_v1"]
    assert names(current_goals(docs, [("mode", "survey")])) == ["a_v1", "c_v1"]
    assert names(current_goals(docs)) == ["a_v1", "b_v1", "c_v1"]


def test_where_is_matched_on_the_latest_version():
    docs = [
        goal("g_v1", "2026-01-01T00:00:00Z", skill="s"),
        revises("g_v2", "2026-01-02T00:00:00Z", "g_v1", skill="t"),
    ]
    assert current_goals(docs, {"skill": "s"}) == []


def test_no_goals_gives_none():
    assert current_goals([]) == []
    other = {
        "artifact": {"name": "n_v1", "type": "NonGroundable", "created": "2026-01-01"},
        "objects": [],
    }
    assert current_goals([other]) == []
