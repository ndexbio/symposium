"""A skill's runs (`/symposium run …`, reference/RUNS.md): `run start`'s steps — continue this
process's run, take over a free run left by an ended process, stop where several share the short
name or one is held, create a new run otherwise — and expiry, resume, list, finish, remove and
prune. On a temporary home, an injected process table and a controllable clock."""

import datetime
import json
import sys

import pytest
from suite import REPO

sys.path.insert(0, str(REPO / "skills" / "symposium" / "scripts"))

from agent_process import AgentProcess, Process  # noqa: E402
from runs import Runs, command  # noqa: E402

SKILL = "symposium-example"


class Table:
    """Agents 200 and 400, each with a shell; `end` ends one, `restart` reuses a PID."""

    def __init__(self):
        self.rows = {
            1: Process(1, 0, "boot", "init"),
            200: Process(200, 1, "a1", "agent"),
            300: Process(300, 200, "s1", "zsh"),
            400: Process(400, 1, "a2", "agent"),
            500: Process(500, 400, "s2", "bash"),
        }

    def get(self, pid):
        return self.rows.get(pid)

    def end(self, pid):
        self.rows.pop(pid, None)

    def restart(self, pid, started):
        self.rows[pid] = Process(pid, 1, started, "agent")


class Clock:
    def __init__(self):
        self.now = datetime.datetime(
            2026, 11, 22, 12, 0, 0, tzinfo=datetime.timezone.utc
        )

    def __call__(self):
        return self.now

    def advance(self, **delta):
        self.now += datetime.timedelta(**delta)


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


@pytest.fixture
def table():
    return Table()


@pytest.fixture
def clock():
    return Clock()


def runs_of(home, table, clock, shell: int) -> Runs:
    """The skill's runs as seen from one agent process: its commands start in that shell."""
    return Runs(SKILL, home, AgentProcess(table, windows=False, start=shell), clock)


def pointer(home, pid):
    path = home / ".symposium-example" / "current" / f"{pid}.json"
    return json.loads(path.read_text()) if path.is_file() else None


def test_start_creates_the_folder_the_working_file_and_the_pointer(home, table, clock):
    answer = runs_of(home, table, clock, 300).start("ibd_surgery")
    assert answer["action"] == "created"
    assert answer["run"] == "ibd_surgery_20261122T120000Z"
    folder = home / ".symposium-example" / "runs" / answer["run"]
    data = json.loads((folder / "run.json").read_text())
    assert data == {
        "short_name": "ibd_surgery",
        "created": "20261122T120000Z",
        "status": "",
        "finished": False,
        "last_active": "20261122T120000Z",
        "retain_unfinished_days": 7,
        "retain_finished_days": 7,
    }
    assert pointer(home, 200) == {"run": answer["run"], "started": "a1"}


def test_retention_overrides_are_recorded(home, table, clock):
    answer = runs_of(home, table, clock, 300).start("x", 14, 21)
    assert answer["run_json"]["retain_unfinished_days"] == 14
    assert answer["run_json"]["retain_finished_days"] == 21


def test_a_short_name_is_lowercase_words_joined_by_underscores(home, table, clock):
    code, answer = command(
        ["start", "--skill", SKILL, "--short-name", "Bad Name"],
        home,
        AgentProcess(table, windows=False, start=300),
    )
    assert code == 1 and "short-name" in answer["error"]


def test_the_same_short_name_in_the_same_process_continues_its_run(home, table, clock):
    runs = runs_of(home, table, clock, 300)
    first = runs.start("ibd_surgery")
    clock.advance(minutes=5)
    again = runs.start("ibd_surgery")
    assert again["action"] == "continued" and again["run"] == first["run"]
    assert again["run_json"]["last_active"] == "20261122T120500Z"


def test_a_new_short_name_in_the_same_process_is_a_new_run_and_frees_the_first(
    home, table, clock
):
    runs = runs_of(home, table, clock, 300)
    first = runs.start("analysis_one")
    clock.advance(seconds=1)
    second = runs.start("interpretation_one")
    assert second["action"] == "created" and second["run"] != first["run"]
    assert pointer(home, 200)["run"] == second["run"]
    listed = {r["run"]: r["in_use_by"] for r in runs.listing()["runs"]}
    assert listed == {first["run"]: None, second["run"]: 200}


def test_a_later_process_takes_over_a_free_run_and_the_stale_pointer_is_deleted(
    home, table, clock
):
    first = runs_of(home, table, clock, 300).start("ibd_surgery")
    table.end(200)  # the agent process that started the run has ended
    table.end(300)
    taken = runs_of(home, table, clock, 500).start("ibd_surgery")
    assert taken["action"] == "taken_over" and taken["run"] == first["run"]
    assert pointer(home, 200) is None
    assert pointer(home, 400) == {"run": first["run"], "started": "a2"}


def test_a_reused_pid_is_a_new_process_and_its_old_pointer_is_stale(home, table, clock):
    first = runs_of(home, table, clock, 300).start("ibd_surgery")
    table.restart(200, "a1-later")  # PID 200 now belongs to a new process
    taken = runs_of(home, table, clock, 300).start("ibd_surgery")
    assert taken["action"] == "taken_over" and taken["run"] == first["run"]
    assert pointer(home, 200) == {"run": first["run"], "started": "a1-later"}


def test_several_free_runs_with_the_short_name_stop_and_are_listed(home, table, clock):
    a = runs_of(home, table, clock, 300)
    first = a.start("ibd_surgery")
    clock.advance(seconds=1)
    b = runs_of(home, table, clock, 500)
    b.start("other")
    # the second agent finished nothing; give it a second ibd_surgery run by name collision
    second = b.runs / "ibd_surgery_20261122T120001Z"
    second.mkdir()
    (second / "run.json").write_text(
        json.dumps({**first["run_json"], "created": "20261122T120001Z"})
    )
    table.end(200)
    table.end(300)
    code, answer = command(
        ["start", "--skill", SKILL, "--short-name", "ibd_surgery"],
        home,
        AgentProcess(table, windows=False, start=500),
        clock,
    )
    assert code == 1 and "several free runs" in answer["error"]
    assert {c["run"] for c in answer["candidates"]} == {first["run"], second.name}


def test_a_run_held_by_a_live_process_stops_another_from_starting_it(
    home, table, clock
):
    runs_of(home, table, clock, 300).start("ibd_surgery")
    code, answer = command(
        ["start", "--skill", SKILL, "--short-name", "ibd_surgery"],
        home,
        AgentProcess(table, windows=False, start=500),
    )
    assert code == 1 and "held by agent process 200" in answer["error"]


def test_a_finished_run_is_not_taken_over_by_start(home, table, clock):
    runs = runs_of(home, table, clock, 300)
    first = runs.start("ibd_surgery")
    runs.finish()
    table.end(200)
    table.end(300)
    clock.advance(seconds=1)
    again = runs_of(home, table, clock, 500).start("ibd_surgery")
    assert again["action"] == "created" and again["run"] != first["run"]


def test_expired_runs_are_deleted_at_start_and_others_kept(home, table, clock):
    a = runs_of(home, table, clock, 300)
    unfinished = a.start("old_unfinished")
    clock.advance(seconds=1)
    finished = a.start("old_finished")
    a.finish()
    clock.advance(seconds=1)
    kept_long = a.start("kept_long", 30, 30)
    clock.advance(seconds=1)
    held = runs_of(home, table, clock, 500).start("held_by_a2")
    table.end(200)
    table.end(300)
    clock.advance(days=8)
    answer = runs_of(home, table, clock, 500).start("held_by_a2")
    removed = {r["run"] for r in answer["pruned"]["removed"]}
    assert removed == {unfinished["run"], finished["run"]}
    assert answer["pruned"]["freed_bytes"] > 0
    left = {r["run"] for r in runs_of(home, table, clock, 500).listing()["runs"]}
    assert left == {kept_long["run"], held["run"]}


def test_resume_takes_a_named_free_run_and_refuses_a_held_one(home, table, clock):
    first = runs_of(home, table, clock, 300).start("ibd_surgery")
    code, answer = command(
        ["resume", "--skill", SKILL, "--run", first["run"]],
        home,
        AgentProcess(table, windows=False, start=500),
    )
    assert code == 1 and "held by agent process 200" in answer["error"]
    table.end(200)
    table.end(300)
    answer = runs_of(home, table, clock, 500).resume(first["run"])
    assert answer["run"] == first["run"] and answer["in_use_by"] == 400


def test_current_list_finish_and_remove(home, table, clock):
    runs = runs_of(home, table, clock, 300)
    assert runs.current_run() == {"run": None}
    first = runs.start("ibd_surgery")
    assert runs.current_run()["run"] == first["run"]
    listed = runs.listing()["runs"]
    assert listed[0]["in_use_by"] == 200 and listed[0]["bytes"] > 0
    assert runs.finish()["finished"] is True
    code, answer = command(
        ["remove", "--skill", SKILL, "--run", first["run"]],
        home,
        AgentProcess(table, windows=False, start=300),
    )
    assert code == 1 and "held by" in answer["error"]
    table.end(200)
    table.end(300)
    removed = runs_of(home, table, clock, 500).remove(first["run"])
    assert removed["removed"][0]["run"] == first["run"]
    assert runs_of(home, table, clock, 500).listing() == {"runs": []}


def test_prune_deletes_expired_runs_now(home, table, clock):
    runs_of(home, table, clock, 300).start("old")
    table.end(200)
    table.end(300)
    clock.advance(days=8)
    pruned = runs_of(home, table, clock, 500).prune()
    assert [r["run"] for r in pruned["removed"]] == ["old_20261122T120000Z"]


def test_the_skills_directory_drops_the_symposium_prefix(home, table, clock):
    runs_of(home, table, clock, 300).start("x")
    assert (home / ".symposium-example" / "runs").is_dir()
