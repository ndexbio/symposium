# Keeping a run

A skill built on Symposium does work that is longer than a conversation and is taken up again
across sittings: it searches, computes, reasons, and may publish. Symposium itself keeps runs too,
under the skill name `symposium`, for asking the record
([`ASK_THE_RECORD.md`](ASK_THE_RECORD.md)). This document says how a run is kept on this machine,
so each skill states only what is its own. A run that publishes into a community also follows
[`PUBLISHING_RUNS.md`](PUBLISHING_RUNS.md).

## The run, and its folder

A **run** is one piece of a skill's work on this machine. It is taken up again across sittings
and across agent processes: a restarted agent, a resumed conversation, and each headless turn are
each a new agent process working the same run.

- **The short name** names exactly one logical run: a few key words, lowercase, joined by
  underscores, derived from the user prompt that triggered the run, or, for a pooled run, a fixed
  name for its kind of scratch work ("Pooled runs"). It is fixed when the run is created and keeps
  its value for the run's life.
- **The folder** is `<user home>/.symposium-<skill>/runs/<short_name>_<created>/`, where `<skill>`
  is the skill's name without its leading `symposium-` and `<created>` is the run's start time in
  UTC as `YYYYMMDDTHHMMSSZ`. `run start` creates it as the run's first action. It is unique on the
  machine and keeps its name for the run's life.
- **What the folder is for.** It is the run's own storage: the skill keeps there any files it
  wants for that run — fetched copies, intermediate tables, drafts, files built for the user. The
  folder belongs to one run, and one agent process holds a run at a time, so what is kept there is
  safe from every other run and session.
- **`run.json`**, the working file, always holds `short_name`, `created`, `status` (the skill's
  own label for where the run stands, shown in the run list), `finished`, `last_active` (updated by
  every `run` command), `retain_unfinished_days` and `retain_finished_days`; and whatever the skill
  says it holds. The main agent is its one writer: a sub-agent returns what it did as a file of its
  own in the run's folder, and the main agent records it. A run resumes by reading `run.json`.
- **A run belongs to the machine it was started on.** Its folder is there and it is resumed
  there.

## Starting a run, and every sitting after

Whenever a skill is about to start a new logical run, its prose generates the short name from the
user's prompt and runs:

```
/symposium run start --skill <skill> --short-name <short_name> [--pool] [--retain-unfinished <days>] [--retain-finished <days>]
```

At the start of every later sitting of the same run, the skill runs `run start` again with the
short name it used for that run earlier in the conversation. `run start` writes this agent
process's pointer, and the goal chooser's commands find the run through it.

**Which run an agent process holds.** The pointer
`<user home>/.symposium-<skill>/current/<pid>.json` holds the run's folder name and the agent
process's `started`, both from `/symposium agent-session`. A pointer is **live** while
`/symposium agent-session <pid>` reports that process running with the same `started`. A run is
**in use** while a live pointer names it. The run's identity is its folder; the pointer says which
process holds it now.

**What `run start` does, in order**, holding an exclusive lock on
`<user home>/.symposium-<skill>/start.lock` through every step, so two processes starting at the
same moment never take the same free run; the lock is released when the command ends or its
process dies:

1. **This process.** It reads `pid` and `started` from `/symposium agent-session`.
2. **Pointers.** It reads every pointer in `current/`, and deletes each stale one: its process has
   ended, or its PID now belongs to another process.
3. **Expired runs.** It deletes every run folder that no live pointer names and whose
   `last_active` is older than its own retention for its state, and reports each run deleted and
   the space freed.
4. **This process's own pointer.** Where this process's pointer is live and names a run whose
   short name is the one given, that is this process's run: it updates `last_active`, prints the
   run and stops. Where it names a run with another short name, this process is moving to a new
   logical run: its pointer is replaced in step 5 or 6, and the run it named becomes free.
5. **A free run of that short name, from an earlier process.** It searches every run's `run.json`
   for that short name, `finished` false, and no live pointer naming the folder:
   - **with `--pool`:** this process takes over the one with the latest `last_active`, its folder
     as it is, under a new pointer; it updates `last_active`, prints the run and stops. Where there
     is none, because every run of that name is held by a live process or none exists, it goes on
     to step 6;
   - **exactly one:** this process takes it over — it writes its pointer naming that folder,
     updates `last_active`, prints the run and stops;
   - **without `--pool`, several:** it prints each (folder, `created`, `status`, `last_active`)
     and stops; the skill asks the user which, then runs `run resume --run <folder>`;
   - **without `--pool`, one held by a live process:** it stops, naming that process; a run is
     held by one process at a time.
6. **A new run.** It creates `runs/<short_name>_<created>/` with `run.json`, writes this process's
   pointer naming it, and prints it.

A finished run is taken up again only with `run resume`; `run start` with a finished run's short
name creates a new run.

## Pooled runs

`--pool` is for scratch runs: ad-hoc, transient work whose run holds nothing worth resuming — a
question's chooser files, a lookup, a preview — where any free run of the short name serves as
well as another. The trade-off it accepts: a run is reused without asking, an earlier sitting's
files in it are overwritten, and two processes never share one. A pool holds at most as many runs
as there have been processes holding one at once, and expiry clears the rest.

Use it with a fixed short name naming the kind of scratch work (`ask`) and a short retention
(`--retain-unfinished 1`). A pooled run is never finished: its skill runs no `run finish` on it
and passes no `--retain-finished`.

A run that holds a piece of work the user returns to across sittings never uses it: there, taking
the most recent free run would resume the wrong work, and the default — stop where several are
free or one is held — is the safeguard.

## How long a run is kept

An unfinished run is kept **7 days** after its last activity, and a finished run **7 days**. A
skill states its own values once and passes them to `run start` with `--retain-unfinished` and
`--retain-finished`; they are recorded in that run's `run.json`. A run is **expired** when no live
pointer names it and its `last_active` is older than its retention for its state. `run start`
deletes the skill's expired runs; a run held by a live process is kept. A finished run's report
file goes with its folder; a report the run published stays in the community's record.

## The commands

Each takes `--skill <skill>`, finds this process's run through its pointer, and prints one JSON
object.

| Command | Does |
|---|---|
| `run start --short-name <n> [--pool] [--retain-unfinished <d>] [--retain-finished <d>]` | the steps above; `--pool` for a scratch run ("Pooled runs") |
| `run current` | the run this process holds, or `{"run": null}` |
| `run list` | every run: short name, folder, `status`, `finished`, the process holding it (or none), `last_active`, size |
| `run resume --run <folder>` | take a named run that no other live process holds, finished or not: write the pointer, update `last_active` |
| `run finish` | set `finished` on this process's run |
| `run remove --run <folder>` | delete a run that no live process holds, when the user asks |
| `run prune` | delete expired runs now |

## What the skill itself states

| The skill says | For example |
|---|---|
| what a run is about, and so what its short names are drawn from | a hypothesis; a dataset and a question |
| what `run.json` holds beyond the fields above | the inputs, the decisions, the sources and their status |
| its `status` labels, what a finished run is, and what choosing one shows | a run whose report the gate has accepted shows that report again |
| its retention, where it differs from 7 and 7 days | 14 days unfinished, 21 finished |
