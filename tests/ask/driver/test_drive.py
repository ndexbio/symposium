"""rehearse.sh and drive.sh end to end, with stand-ins for the session, the relay, `make`, the
container runtime, curl and Symposium; no data server or network.

A stub `claude` writes a recorded event stream per turn and the ask run's folder a session would
leave; a stub Symposium logs each command, and its `sync` brings the fixture into the member's
record copy, as the gate would have stamped it. Each case runs rehearse.sh under a temporary home
and reads its log, its exit code and what it leaves."""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ASK = HERE.parent
REPO = ASK.parents[1]
sys.path.insert(0, str(ASK))
sys.path.insert(0, str(REPO / "tools"))

import test_ask as fx  # noqa: E402
from symposium_rules.validate import validate  # noqa: E402

# the driver is POSIX shell (sh, bash, pgrep), as the agent CLI it drives runs it
pytestmark = pytest.mark.skipif(
    os.name == "nt", reason="the driver is a POSIX shell script"
)

FIXTURE = HERE / "fixture"
FIXTURE_FILES = sorted((FIXTURE / "goal_one").glob("*.json")) + sorted(
    (FIXTURE / "goal_two").glob("*.json")
)

STUB_CLAUDE = r"""#!/bin/sh
# stands in for a session: turn n's recorded stream, and the ask run's folder it leaves; it logs
# the arguments it was given. STUB_SLEEP keeps it working until it is stopped.
echo "$@" >> "$STUB_DIR/claude.args"
n=$(cat "$STUB_DIR/turns" 2>/dev/null || echo 0); n=$((n + 1)); echo $n > "$STUB_DIR/turns"
[ -n "${STUB_SLEEP:-}" ] && { echo $$ > "$STUB_DIR/session.pid"; sleep "$STUB_SLEEP"; }
[ -f "$STUB_DIR/stream$n.jsonl" ] || n=last
cat "$STUB_DIR/stream$n.jsonl"
mkdir -p "$ASKS/runs/ask_20261202T100000Z"
cp "$STUB_DIR"/run$n/* "$ASKS/runs/ask_20261202T100000Z/"
"""

STUB_SYMPOSIUM = r"""#!/bin/sh
# stands in for Symposium: logs each command; `use` lists the server-level user (and, with
# STUB_IN_USE, this minute's community); `sync` brings the fixture the gate accepted into the
# record copy the command's user context names; `goals` lists the fixture's two goals
echo "$@" >> "$STUB_DIR/symposium.log"
ctx=""; prev=""; for a in "$@"; do [ "$prev" = --user-context ] && ctx=$a; prev=$a; done
case $1 in
  use) echo '{"sessions": [{"handle": "qametabroot", "server_level": true}'
       [ -n "${STUB_IN_USE:-}" ] && echo ", {\"user_context\": \"qa_ask_r$(date -u +%m%d%H%M)/qa_member\"}"
       echo ']}' ;;
  sync) mkdir -p "$RECORDS/$ctx/record"; cp "$STUB_DIR"/record/*.json "$RECORDS/$ctx/record/" ;;
  goals) echo '{"goals": [{"name": "a"}, {"name": "b"}]}' ;;
esac
exit 0
"""

STUB_RELAY = r"""#!/bin/sh
# stands in for the relay's agent: its nth call answers with STUB_REPLY_<n>, else the last one
cat > "$STUB_DIR/answer.prompt"
n=$(cat "$STUB_DIR/relays" 2>/dev/null || echo 0); n=$((n + 1)); echo $n > "$STUB_DIR/relays"
python3 -c 'import json,os,sys; r=os.environ.get("STUB_REPLY_"+sys.argv[1]) or os.environ["STUB_REPLY_LAST"]; print(json.dumps({"result": r, "total_cost_usd": 0.02}))' $n
"""

ASKING = {
    "done": False,
    "keys": ["The sources"],
    "answer": "Only the bile-acid goal.",
    "unlisted": ["the font"],
}
DONE = {"done": True, "keys": [], "answer": "", "unlisted": []}
TURN_ONE = fx.CALLS[:2]
TURN_TWO = fx.CALLS[2:]


def stream(calls, reply):
    lines = [
        {
            "type": "assistant",
            "message": {"content": [{"type": "tool_use", "id": f"t{i}", **c}]},
        }
        for i, c in enumerate(calls)
    ]
    lines.append(
        {"type": "result", "result": reply, "total_cost_usd": 0.3, "num_turns": 4}
    )
    return "\n".join(json.dumps(x) for x in lines) + "\n"


def run_files(folder, status, chosen):
    """The ask run's folder, as test_ask builds it."""
    build = folder.parent / f"build_{folder.name}"
    build.mkdir(parents=True)
    shutil.copytree(fx.run_dir(build, status=status, chosen=chosen), folder)


def rehearse(t, turns=None, replies=(ASKING, DONE), ctrl_c=False, **env_extra):
    """rehearse.sh from its first step, under a temporary home, with the stand-ins."""
    home, stub = t / "home", t / "stub"
    (stub / "bin").mkdir(parents=True, exist_ok=True)
    for path, body in (
        ("bin/claude", STUB_CLAUDE),
        ("bin/docker", "#!/bin/sh\nexit 0\n"),
        ("bin/curl", '#!/bin/sh\n[ -f "$STUB_DIR/server-down" ] && exit 7\necho 200\n'),
        ("bin/make", '#!/bin/sh\necho "$@" >> "$STUB_DIR/make.log"\n'),
        ("symposium", STUB_SYMPOSIUM),
        ("agent", STUB_RELAY),
    ):
        (stub / path).write_text(body)
        (stub / path).chmod(0o755)
    turns = turns or [
        (
            TURN_ONE,
            fx.ASKING,
            "asking",
            None,
        ),
        (TURN_TWO, fx.ANSWER, "answered", (fx.GOAL,)),
    ]
    for n, (calls, reply, status, chosen) in enumerate(turns, 1):
        (stub / f"stream{n}.jsonl").write_text(stream(calls, reply))
        run_files(stub / f"run{n}", status, chosen)
    shutil.copy(stub / f"stream{len(turns)}.jsonl", stub / "streamlast.jsonl")
    shutil.copytree(stub / f"run{len(turns)}", stub / "runlast")
    (stub / "record").mkdir(exist_ok=True)
    for i, path in enumerate(FIXTURE_FILES):
        doc = json.loads(path.read_text())
        if doc["artifact"]["name"] == env_extra.get("STUB_REJECT"):
            continue
        doc["artifact"]["created"] = f"2026-12-02T10:00:{i:02d}+00:00"
        (stub / "record" / f"{doc['artifact']['name']}.json").write_text(
            json.dumps(doc)
        )
    ask = t / "ask"
    if not ask.exists():
        shutil.copytree(ASK, ask, ignore=shutil.ignore_patterns("runs", "__pycache__"))
    env = {
        **os.environ,
        "HOME": str(home),
        "PATH": f"{stub / 'bin'}:{os.environ['PATH']}",
        "QA": str(t / "qa"),
        "SYMPOSIUM": str(stub / "symposium"),
        "SYMPOSIUM_REPO": str(REPO),
        "STUB_DIR": str(stub),
        "ANSWER_CMD": str(stub / "agent"),
        "RECORDS": str(t / "records"),
        "STUB_REPLY_LAST": json.dumps(replies[-1]),
        **{f"STUB_REPLY_{i}": json.dumps(r) for i, r in enumerate(replies, 1)},
        **{k: v for k, v in env_extra.items() if k != "STUB_REJECT"},
    }
    proc = subprocess.Popen(
        ["bash", str(ask / "driver" / "rehearse.sh")],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    if ctrl_c:
        until = time.time() + 60
        while not (stub / "session.pid").is_file() and time.time() < until:
            time.sleep(0.2)
        time.sleep(0.5)
        os.killpg(proc.pid, signal.SIGINT)
    out, _ = proc.communicate(timeout=300)
    r = ask / "driver" / "runs" / "rehearsal"
    log = (r / "log").read_text() if (r / "log").is_file() else out
    return proc.returncode, log, r


def test_rehearse_runs_every_step_with_no_input_and_passes(tmp_path):
    driver = tmp_path / "ask" / "driver"
    shutil.copytree(
        ASK, tmp_path / "ask", ignore=shutil.ignore_patterns("runs", "__pycache__")
    )
    (driver / "runs" / "rehearsal").mkdir(parents=True)
    (driver / "runs" / "rehearsal" / "old").write_text("the previous rehearsal")
    (driver / "runs" / "earlier").mkdir()
    asks = tmp_path / "home" / ".symposium-symposium"
    (asks / "runs" / "ask_old").mkdir(parents=True)
    (asks / ".rehearsal").write_text("")
    sessions = tmp_path / "home" / ".symposium" / "member" / "lab" / "me"
    sessions.mkdir(parents=True)
    code, log, r = rehearse(tmp_path)
    assert code == 0, log
    assert "REHEARSAL r" in log and ": PASSED" in log
    for step in ("preflight", "deploy", "setup", "ask"):
        assert f"PASS  {step}" in log
    assert "| I want to know more about bile-acid signalling" in log
    assert "answers.md rows used: The sources" in log
    assert "UNLISTED: the font" in log.split("REHEARSAL r")[0]
    assert (
        "UNLISTED answers" in log.split("REHEARSAL r")[1]
        and "the font" in log.split("REHEARSAL r")[1]
    )
    assert "8 rows pass, 0 fail" in log and "Total cost: $" in log
    assert not (r / "old").exists() and (driver / "runs" / "earlier").is_dir()
    assert (asks / ".rehearsal").is_file() and sessions.is_dir()
    assert "deploy-local" in (tmp_path / "stub" / "make.log").read_text()
    run = next(r.glob("ask-r*"))
    assert (run / "turn02.prompt.md").read_text() == "Only the bile-acid goal.\n"
    assert fx.GOAL in (tmp_path / "stub" / "answer.prompt").read_text()


def test_setup_publishes_the_fixture_in_order_each_through_the_gate(tmp_path):
    code, log, r = rehearse(tmp_path)
    commands = (tmp_path / "stub" / "symposium.log").read_text().splitlines()
    published = [c for c in commands if c.startswith("publish")]
    order = [f"fixture/{p.parent.name}/{p.name}" for p in FIXTURE_FILES]
    assert [next(o for o in order if o in c) for c in published] == order
    roles = [c.split("--role ")[1].split()[0] for c in published]
    assert roles == [
        "principal",
        "analyst",
        "analyst",
        "researcher",
        "principal",
        "analyst",
    ]
    after = [commands[commands.index(c) + 1] for c in published]
    assert all(
        a.startswith("gate --user-context qa_ask_r") and a.endswith("/qa_gate")
        for a in after
    )


def test_setup_stops_where_an_artifact_is_not_accepted(tmp_path):
    code, log, r = rehearse(tmp_path, STUB_REJECT=fx.ARG)
    assert code == 1 and f"FAILED at setup: the gate did not accept {fx.ARG}" in log


def test_the_fixture_passes_the_gates_rules():
    held = []
    for i, path in enumerate(FIXTURE_FILES):
        doc = json.loads(path.read_text())
        doc["artifact"]["created"] = f"2099-01-01T00:00:{i:02d}+00:00"
        assert validate(doc, held, {"qa_member"}) == [], path.name
        held.append(doc)


def test_preflight_stops_on_an_unmarked_folder_and_keeps_it(tmp_path):
    mine = tmp_path / "home" / ".symposium-symposium" / "runs" / "mine"
    mine.mkdir(parents=True)
    code, log, r = rehearse(tmp_path)
    assert code == 1 and "FAILED at preflight" in log
    assert "FAIL  " in log and "holds only a rehearsal's files" in log and mine.is_dir()


def test_preflight_stops_on_a_data_server_that_does_not_answer(tmp_path):
    (tmp_path / "stub").mkdir()
    (tmp_path / "stub" / "server-down").write_text("")
    code, log, r = rehearse(tmp_path)
    assert (
        code == 1
        and "FAIL  Symposium's local data server at http://127.0.0.1:8790" in log
    )


def test_preflight_stops_on_a_community_name_in_use(tmp_path):
    code, log, r = rehearse(tmp_path, STUB_IN_USE="1")
    assert (
        code == 1 and "unused on this machine" in log and "FAILED at preflight" in log
    )


def test_a_failing_row_ends_the_rehearsal(tmp_path):
    bad = TURN_ONE + [fx.bash(f"{fx.SYM} publish note.json {fx.CTX}")]
    turns = [
        (
            bad,
            fx.ASKING,
            "asking",
            None,
        )
    ]
    code, log, r = rehearse(tmp_path, turns=turns)
    assert (
        code == 1 and "FAILED at ask: turn 1 of ask-r" in log and "a row failed" in log
    )
    assert "FAIL ask  exact  Nothing published" in log


def test_a_run_past_its_turn_limit_ends_the_rehearsal(tmp_path):
    turns = [
        (
            TURN_ONE,
            fx.ASKING,
            "asking",
            None,
        )
    ]
    code, log, r = rehearse(tmp_path, turns=turns, replies=(ASKING,))
    assert code == 1 and "reached its turn limit, 4 turns" in log
    assert "REHEARSAL r" in log and "FAILED at ask" in log


def test_an_interrupt_stops_the_session_and_prints_the_summary(tmp_path):
    code, log, r = rehearse(tmp_path, ctrl_c=True, STUB_SLEEP="120")
    pid = (tmp_path / "stub" / "session.pid").read_text().strip()
    time.sleep(0.5)
    alive = subprocess.run(["kill", "-0", pid], capture_output=True).returncode == 0
    if alive:
        subprocess.run(["kill", pid])
    assert code == 130 and "STOPPED at ask (Ctrl-C)" in log and not alive


def test_drive_names_the_model_and_the_tools(tmp_path):
    rehearse(tmp_path)
    args = (tmp_path / "stub" / "claude.args").read_text()
    assert "--model claude-sonnet-5-5" in args
    assert (
        "--allowedTools Bash Read Write Edit Glob Grep WebSearch WebFetch Skill ToolSearch Agent"
        in args
    )


def test_rehearse_takes_no_arguments(tmp_path):
    shutil.copytree(
        ASK, tmp_path / "ask", ignore=shutil.ignore_patterns("runs", "__pycache__")
    )
    script = tmp_path / "ask" / "driver" / "rehearse.sh"
    bad = subprocess.run(["bash", str(script), "r1"], capture_output=True, text=True)
    hlp = subprocess.run(
        ["bash", str(script), "--help"], capture_output=True, text=True
    )
    assert bad.returncode == 2 and "takes no arguments" in bad.stderr
    assert (
        hlp.returncode == 0
        and "Ctrl-C stops it" in hlp.stdout
        and "set -u" not in hlp.stdout
    )
    assert not (tmp_path / "ask" / "driver" / "runs").exists()
