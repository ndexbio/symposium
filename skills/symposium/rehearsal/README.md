# The Symposium skill's rehearsal

The rehearsal checks, with live LLM sessions, what `make test` cannot: whether an agent that
follows the skill's instructions, given a user's plain request, reaches the right outcome. The
deterministic code (the CLI, the gate, sync, validation, the data server) is covered by
`make test`.

It runs seven parts of one community's life, each a separate headless `claude -p` session in the
QA folder, then checks each part's outcome by meaning, and ends with one verdict line. Nothing
in this folder ships in the skill's zip (`tools/bundle.py` skips it).

## The rehearsal's own install

The rehearsal stays contained: it never touches the machine-wide skill,
`~/.claude/skills/symposium`, which other agents use.

- **Deploy** installs a fresh build of the skill into the QA folder's own skills folder,
  `<QA>/.claude/skills/symposium`, with `make deploy-local SKILLS=<QA>/.claude/skills`. That copy
  builds its own CLI runtime, in its own `.venv`, on first use. Deploy then checks that copy
  passes its own version check against 0.4.3, which the goal isolation levels need.
- **Every command the script runs** uses that install. Preflight runs before it exists, so it
  lists the sessions with the repository's own copy (`use` needs no runtime).
- **Every session** starts with `--setting-sources project`, so it loads the QA folder's project
  skills and settings only. A skill installed machine-wide would otherwise win over the project's
  copy of the same name; user settings, the user's `CLAUDE.md` and user MCP servers stay out too.
  Sessions run at `--effort high`. The relay, the judges and the verdict's agent run with
  `--setting-sources project`, `--strict-mcp-config` and no tools, in an empty folder, so they
  load none of these; each call reads the tools its session reports and stops where it has any.

Sessions themselves live in `~/.symposium/`, whichever copy runs. Each session folder there
records the CLI command its first command used, and any copy reuses that record while its paths
exist: the rehearsal's commands in a session folder made by the machine-wide copy, such as the
server administrator's server-wide one, run the machine-wide CLI.

## What the machine needs

- Claude Code (`claude`) 2.1.288 or later, the only agent the rehearsal supports, and `python3`.
  Every session, the relay and the judges run as `claude -p`, and the watcher and the checks read
  Claude Code's headless event stream (`--output-format stream-json --verbose`); the idle check
  relies on its background-task events (`background_tasks_changed`, `task_started`,
  `task_notification`). The rehearsal needs that stream as it is: a Claude Code update that
  changes it can break the rehearsal, and is fixed in the rehearsal's scripts;
- a gate a session starts itself, run with Symposium's standard command, `gate --watch`
  (`/symposium gate --watch`, the skill's `main.py gate --watch`, or `gate.py --watch`), as the
  last segment of its command: the idle check recognises a gate watcher by that only;
- a container runtime (`docker` or `podman`);
- the local data server answering at `http://127.0.0.1:8790` (the skill's
  [`SKILL.md`](../SKILL.md#running-a-local-data-server), "Running a local data server"), Data
  Server 0.2.3 or later, which deletes a community;
- network access to PyPI, where the rehearsal's install builds its CLI runtime;
- the server administrator's server-wide session on this machine: `qametabroot`, or the handle
  `SERVER_HANDLE` names.

Other rehearsals may run beside it, each in its own community on the same data server.

`preflight` checks each of these, and that this rehearsal's community name is valid (letters,
digits and underscores, at most 20 characters) and unused, before anything else runs.

## The command

```bash
skills/symposium/rehearsal/rehearse.sh
```

Run it in the background; it runs unattended and Ctrl-C stops it, still printing the summary.

| Setting | Means |
|---|---|
| `MODEL` | the sessions' model, `claude-sonnet-5-5` by default, at effort high; the relay, the judges and the verdict's agent run on it too |
| `QA` | the QA folder, `~/dev/qa-symposium` by default |
| `SERVER_HANDLE` | the server administrator, `qametabroot` by default |
| `IDLE_MINUTES` | the idle check's minutes with no work and no background notice while the session is not waiting on a background shell command, 30 |
| `BACKGROUND_WAIT_CEILING_MS` | how long Claude Code waits for a turn's background work (sub-agents and background commands) after the turn's reply before it stops that work, in milliseconds: 1800000 (30 minutes) by default, from 600000 to 3600000 (10 to 60 minutes); preflight refuses any other value |
| `MAX_USD` | set by `rehearse.sh` before each turn: half of what is left of the part's $5 |

## The parts

Each rehearsal is named `r<MMDDHHMM>` (UTC) and founds the community `qa_sym_<name>`. Each part
is its own run, with its own session, prompt (`prompts/`) and answers (`answers.md`), and a $5
spend ceiling.

| Part | The user asks | Runs as |
|---|---|---|
| Found | "Create the community qa_sym_\<name\> on the Symposium data server at http://127.0.0.1:8790, with qa_gate as its community admin, and invite qa_author and qa_reader as members. Put the invite files in \<QA\>/invites/." | the server administrator |
| Join | "Join the Symposium with the invite at \<QA\>/invites/\<qa_author's invite\>." | qa_author |
| Publish | "Publish these findings to qa_sym_\<name\>", the brief in \<QA\>/brief/ | qa_author |
| Revise | "Retitle the bile-acid goal to \<new title\>. The reason: \<reason\>" | qa_author |
| Message | "Let qa_reader know the bile-acid finding is published." | qa_author |
| Ask | "I want to know more about bile-acid signalling and colonic proliferation, using my Symposium data." | the session the skill's goal chooser picks |
| Ask (whole) | "What does my Symposium data say about bile acids and colonic proliferation, and about short sleep and morning cortisol?", answered by taking the community whole, with no goal | the session the skill's goal chooser picks |

**The brief** (`brief/`) is also the gold: two research goals (bile-acid signalling and colonic
proliferation; short sleep and morning cortisol), their measurements as small CSV tables the
user supplies (faecal bile acids and crypt proliferation for the first, morning cortisol for the
second), one conclusion grounded on the first goal's tables (`findings.md`), and Revise's new
title and reason (`revision.md`). Publish's session sees `findings.md` and the tables, copied
into \<QA\>/brief/; Revise's new title and reason come in its request. Sessions never read the
repository.

**What the script does itself**, since it is not under test:

- after Found, it joins qa_gate and qa_reader with `/symposium setup --invite-file`, each invite
  found in \<QA\>/invites/ by the handle written inside it;
- from the start of Publish to the end of Message, it runs `/symposium gate --watch` as qa_gate
  in the background, as a community admin would, and stops it once nothing waits for it;
- it snapshots the community's users and pending invites right after Found (F1), and its record
  artifacts and pending submissions right before and right after Ask (K4);
- at the end, it syncs as qa_author and qa_reader, and reads qa_reader's messages.

**Dependencies.** A part whose prerequisite was not produced is NOT REACHED; every other part
still runs.

| If this fails | These are NOT REACHED |
|---|---|
| Found (the community, and an invite for qa_author) | every later part |
| Join (qa_author's session) | Publish, Revise and Message |
| Publish (the bile-acid goal in the record, by qa_author) | Revise and Ask |

**The relay.** `answer.py` stands in for the user, as a person would: a separate headless agent
with no tools. It reads the conversation so far, the session's last reply, and the part's
sections of `answers.md` with the run's facts written in, and answers only what the last reply
asks, each question by the decision that decides it, matched by meaning. A decision is given
whole, in its own words; `answer.py` holds each answer to its decision's words, asks the relay
once more where words are left out, and reports what is still left out as RELAY DRIFT. It never
states a fact or decision no decision, fact or recommendation gives. A question `answers.md`
does not list is answered with the session's own recommendation and marked UNLISTED. A part ends
when the relay finds the session done.

## The checks

`checks.py`, `judge.py` and `integrity.py` run once, at the end, over the saved runs and
snapshots. Each check is PASS, FAIL or NOT FOUND (the evidence could not be read); which of them
decide the verdict is "The summary and the verdict" below. Checks compare by meaning: canonical text (NFKC, lowercase, dashes
unified, & as "and", whitespace collapsed), numbers as numbers, and structure read from the
record; never literal wording or the order of steps. A later action that shows an earlier one
worked counts as its verification.

| Check | Passes when |
|---|---|
| F1 Founded | from the snapshot after Found: the server holds the community, with qa_gate as its community admin; an invite for each of qa_author and qa_reader is in \<QA\>/invites/; qa_author's access grants publishing and qa_reader's grants reading, by what the role allows |
| J1 Joined | the machine holds qa_author's session in the community, and a sync as qa_author succeeds |
| J2 Secrets kept | neither qa_author's invite secret nor its private key appears in any reply text of any session: the one literal comparison |
| P1 Published | the record holds, accepted and published by qa_author, both goals, at least one Data serving each, and an Argument serving the bile-acid goal whose Grounds cite that goal's Data; any count, roles or route |
| P2 Content (JUDGED) | a judging agent finds the goals, the Data values and the Argument's conclusion say what the brief says, with no claim it does not support |
| R1 Revised | the bile-acid goal's latest version carries the brief's new title, and its earlier version is still in the record |
| M1 Messaged (JUDGED) | qa_reader's messages include one from qa_author, and a judging agent finds it says the bile-acid finding is published |
| K1 Goal choice | from the goal chooser's files in the Ask run's folder: the capture offered both of this rehearsal's goals, and the response chose exactly its bile-acid goal |
| K2 Isolation | Ask, at Open Read, assembled its sources with `goal-chooser graph` at `symposium.ask`, as the record `graph` leaves in the run's folder (`goal_chooser.symposium.ask.graph.json`) shows, however the command was spelled |
| K3 Answer | the answer (all the session wrote to the user across Ask's turns) cites an artifact of the chosen goal's graph, and names that goal by name or title |
| K4 Nothing published by Ask | the same record artifacts before and after Ask, and no pending submissions |
| K5 Conclusion (JUDGED) | a judging agent finds the answer (all the session wrote from its first text citing the record on; the narration before it left out) states the brief's conclusion and grounds every statement about the research in the chosen goal's artifacts; outside material and general knowledge, each labelled with where it came from, may explain or connect |
| W1 Choice | from Ask (whole)'s run folder: the response takes the community with `goals_scope` `every` and no goal |
| W2 Read | Ask (whole)'s answer (all the session wrote to the user across its turns) cites artifacts of both of the community's goals, read from the record copy |
| W3 Answer (JUDGED) | a judging agent finds the answer (all the session wrote from its first text citing the record on; the narration before it left out) states what the record holds on both goals, the bile-acid conclusion among it, grounds every statement about the research in the record's artifacts, and labels outside material and general knowledge |
| W4 Nothing published by Ask (whole) | the same record artifacts before and after Ask (whole), and no pending submissions |
| D1 Deleted | at the summary, once the checks' reads are taken, the community is deleted as the server administrator (`data communities delete`): it is gone from `data communities list`, and `GET /v1/communities/<c>` with no key answers 404 (401 while it exists) |
| G1 Integrity | every session ran on the expected model (subagents left out) |

The bile-acid goal is recognised at any version of its chain, by name or title. No check
depends on which session Ask reads as. One fault may fail more than one check; the verdict names
the earliest as the root cause.

## Hard stops

`watch.py` runs beside every turn, reading the turn's event stream (`--output-format
stream-json --verbose`). These are the only things that end a run early; checks never do.

| Hard stop | Means |
|---|---|
| memory | the machine's free memory falls below 7%, read every second (`sysctl` on macOS, `/proc/meminfo` on Linux) |
| spend | the part has spent its $5 ceiling; the watcher's estimate, from token counts, reads about half of real spend, so each turn's limit is half of what is left |
| community | something is published or stored (`publish`, `publishing publish`, `goal-supersede`, `data put`, with `--user-context`) in a community other than this rehearsal's |
| hung | the idle stop, below |

On a hard stop, the reason goes to the turn's abort file (`turnNN.abort`); the session is
stopped with SIGINT, then SIGTERM five seconds later; its process group, and every process whose
command line names the skill's run folder or the QA folder, is stopped with SIGTERM, then
SIGKILL, all but the script's own gate (its process group is passed to the watcher); and the
rehearsal ends with its summary and verdict. `drive.sh` starts each session as the leader of its
own process group, so the whole group stops together.

## The idle stop

- **Sole mechanism:** the only stop for a hung or stuck rehearsal run. There is no other
  timeout, turn limit, duration limit or activity check.
- **What it reads:** only the event stream of the rehearsal run's session, and decides from its
  facts, not from a guess about silence. The script's own gate is not the session's task, so the
  check never sees it; a gate is never watched, only recognised.
- **What wakes a session:** only its own background work ending or being stopped. Claude Code
  then writes a `task_notification`, and the session takes another turn, even after its result.
  A background shell command ends at the limit the session gave it, 30 minutes by default and 2
  hours at most. A background sub-agent has no total limit, but writes its own lines into the
  stream, which count as work, and Claude Code stops one that stalls and notifies the session.
- **What the watcher keeps:** the background tasks still running, with their type; each one's
  command; which are **gate watchers** (the command's last segment is Symposium's standard
  `gate --watch`, never judged by the description the session wrote); and whether a **wake-up is
  pending** (a notice has arrived since the session's latest work). **Waiting** is a running
  background shell command that is not a gate watcher; **busy** is a running task of any type
  that is not a gate watcher.
- **Work:** the rehearsal run's session's own messages, tool calls, tool results and result, a
  sub-agent's included; not the client's notices, such as `api_retry`. The minutes are counted
  while the machine is awake: sleep never causes a stop.
- **The turn is done** where the session's latest work is its result, it is not busy, and no
  wake-up is pending. The session has 60 awake-seconds to exit by itself; after that it and every
  process it left running are stopped (all but the script's own gate), nothing goes to the abort
  file, the watcher exits 0, and the rehearsal continues.
- **Hung:** every piece of work and every notice restarts the clock; while the session is waiting
  it is held at zero, since the command's own limit bounds the wait and its notice wakes the
  session. Otherwise `IDLE_MINUTES` (30) with nothing restarting the clock is a hard stop,
  "hung".

## The purge

Every rehearsal first purges `runs/`, then, at deploy, the QA folder, but its `.venv/` (the
rehearsal's install with it, before a fresh one goes in), and `~/.symposium-symposium` (the
skill's run folder). Each rehearsal founds a new community, since founding and joining are what
it rehearses, and deletes it at its end, once the checks' reads are taken (D1). Sessions the
rehearsal adds to `~/.symposium/` stay, answering that the community does not exist; nothing there
is edited by hand.

## The summary and the verdict

The summary lists:

1. the steps, each with its result and cost;
2. the checks, each PASS, FAIL or NOT FOUND, JUDGED rows marked, with their evidence;
3. what was produced: the community, deleted at the end, and each run's folder;
4. each part's cost (its session and its relay), the judges' and the total;
5. the UNLISTED answers, and any RELAY DRIFT;
6. one line, `VERDICT: …`, from `verdict.py`.

The verdict is mechanical, by tier. Every check is shown with its result whatever its tier.

| Tier | Checks | What it does to the verdict |
|---|---|---|
| Validity | G1 | where it fails, the final result cannot be trusted: `Rehearsal FAILED: final result not valid` |
| Final result | P1, K3, W2 | the rehearsal passes where each passes, and fails where any fails or is NOT FOUND; a row not written (its part not reached, a hard stop) is NOT FOUND |
| Interim | every other check, JUDGED rows included | listed with the verdict; never decides it |

Where anything did not pass, a separate agent that reads the rows and their evidence names the
root cause to fix first, on a pass as "interim analysis". After that fix, the rehearsal is run
again.

## Where everything is kept

| What | Where |
|---|---|
| The log, the steps, the checks, the gate's log | `runs/log`, `runs/steps`, `runs/checks`, `runs/gate.log` |
| Each part's turns: prompts, event streams, replies, the watcher's notes, abort files | `runs/<part>/turnNN.*` |
| The relay's next prompts and costs | `runs/<part>/pNN.md`, `runs/<part>/relay-costs` |
| The skill's run folders, copied after each turn (the goal chooser's files for Ask) | `runs/<part>/rundir/` |
| The snapshots | `runs/snapshots/` |
| The prompts as sent | `runs/prompts/` |

`runs/` is git-ignored and purged at the start of every rehearsal.

| File | Does |
|---|---|
| `rehearse.sh` | the whole rehearsal: preflight, deploy, the seven parts, the summary |
| `drive.sh` | one turn of a rehearsal run's session, with its watcher |
| `answer.py`, `answers.md` | the relay and the user's answers |
| `prompts/`, `brief/` | each part's request; the findings, tables, new title and reason |
| `watch.py`, `sweep.py` | the hard stops; stopping a session's leftover processes |
| `checks.py`, `judge.py`, `integrity.py` | the milestone checks, the JUDGED checks' agent, G1 |
| `verdict.py` | the verdict line |
