# The ask-the-record driven check

A live check that the Symposium skill, installed alone, answers a question from the record as
[`ASK_THE_RECORD.md`](../../../skills/symposium/reference/ASK_THE_RECORD.md) sets out: the user
chooses the research goals with the goal chooser, the session reads only those goals' graphs from
its copy of the record, cites what it uses by address, and publishes nothing. Running it is how the driver and
`check_ask.py` are proven; this check is the one place a model's behaviour is read.

## Running a rehearsal, step by step

**Why run it.** It is a live run of a headless session, on the latest Sonnet, against a record
this rehearsal makes, and `check_ask.py` reads what the session did. Run it after a change to
asking the record, the goal chooser or `run start`.

**What you need, once, on this machine:**
- Claude Code (`claude`), signed in; the driver supports it alone.
- `python3`, and a container runtime (`docker` or `podman`).
- Symposium's local data server at `http://127.0.0.1:8790`, with its server-level user
  (`qametabroot` by default; `SERVER_HANDLE` names another) set up here.
- `~/.symposium-symposium/` absent or holding only a rehearsal's files (it carries `.rehearsal`).
- The QA folder, `~/dev/qa-ask` (`QA` names another), emptied by the rehearsal of everything but its
  `.venv/`: an empty project holding no skill of its own and nothing an earlier run left.

**The command,** from anywhere, with no arguments:

```
tests/ask/driver/rehearse.sh
```

It runs unattended; Ctrl-C stops it. `--help` prints its usage.

**What the console shows,** also written to `runs/rehearsal/log`: each step with its number and
estimate; each turn's prompt, word for word; the `answers.md` rows the relay used; each question
it answered that `answers.md` does not list, marked `UNLISTED`; the reply file; the turn's cost
and the total so far; and each check's rows passed and failed.

**The steps:**

| Step | Does | Estimate |
|---|---|---|
| `preflight` | checks what the rehearsal needs, and stops on what is missing | — |
| `deploy` | cleans `~/.symposium-symposium/`; installs a fresh build of Symposium machine-wide with `make deploy-local`; empties the QA folder but for its `.venv/` | — |
| `setup` | founds `qa_ask_<name>` (community admin `qa_gate`, member `qa_member`) and publishes `fixture/` into it, each artifact followed by one pass of the gate; confirms the gate accepted each | $0 |
| `ask` | the session asks "I want to know more about bile-acid signalling and colonic proliferation, using my Symposium data."; each stop is answered by `answer.py` from `answers.md`; `check_ask.py --partial` after each turn, and in full at the end | about $0.50–1, at most 4 turns |
| `summary` | the result | — |

`fixture/` holds two research goals opened by two skills: `goal_one/`, on bile-acid signalling and
colonic proliferation, with two Data artifacts and an Argument grounding on them; `goal_two/`, on
another topic, with one Data artifact and no title. The user chooses `goal_one`'s goal only, so
the rows show that every skill's goals are offered and only the chosen goal's graph is read.

**What the summary means.** Its first line is `REHEARSAL <name>: PASSED` (exit 0) or
`REHEARSAL <name>: FAILED at <step>: <reason>` (exit 1); Ctrl-C gives exit 130. PASSED means every
exact row of `check_ask.py` passed. A step fails on a failing row, `drive.sh` exit 4 (a row
reached failed) or 5 (the record sync failed), a run past its turn limit, or a setup that did not
take. The summary lists each step with its result and cost, the community founded, the run
folder, the total cost and every `UNLISTED` answer.

**Where everything is kept.** `runs/rehearsal/` holds the log and the run's folder: each turn's
prompt, events, reply and check, the copied run folder (`rundir/`) and the final `check.txt`. It
lasts until the next invocation, which cleans it first; copy a failed rehearsal's evidence
elsewhere first where it is to be kept. The driver's other `runs/` folders are left as they are.

**Sessions added to `~/.symposium/`.** `setup` adds the sessions of `qa_gate` and `qa_member` in
`qa_ask_<name>`, with `/symposium` commands alone. The community stays on the local data server,
a record being append-only; each rehearsal founds a new one under its own name.

## One turn at a time

`drive.sh <run-name> <turn> <prompt-file>`, with `COMMUNITY` and `GOAL` set, runs one turn and its
partial check, as `rehearse.sh` does; `check_ask.py` reads a run's events, copied run folder and
record copy on its own.
