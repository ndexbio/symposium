# Working in this repository as an agent

This file orients a coding agent (Claude Code, Codex, Cursor, or any other)
that a user has pointed at the Symposium repository. It is a routing document:
it tells you which of the long documents to read for the task in front of
you, and it records the two things that most often go wrong.

Read this first, then read exactly one of the documents in **Where to go next**.
Do not read all of them; they are long and only one is relevant to any one task.

## What this repository is

Symposium is a specification and toolchain for a **CommunityRecord**: an
append-only graph in which members of a scientific community publish immutable
Artifacts, and every claim is connected to the material it rests on. Nothing is
ever edited or deleted. A correction is a new Artifact that supersedes the old
one, and the old one stays. A server admin may delete a whole community; its
Artifacts are never changed or deleted one by one.

`spec/symposium_specification.md` is the normative document. Everything under
`tools/` is the reference implementation.

## Two things that will bite you

**1. Publication is strictly serial.** `/symposium publish` takes exactly **one**
artifact per call and refuses more. The gate stamps one `created` per artifact
and validates it against the record as it stood at that moment. You cannot cite
something you have not yet had accepted, so artifacts must be published in the
order their addresses require, waiting for the gate to accept each one before
submitting the next.

**2. A machine can hold several sessions.** The skill keeps each agent
session under `~/.symposium/`: `admin/admin/<handle>/` and
`admin/<community>/<handle>/` for a server-level user (made by
`/symposium admin-config`, `setup` with a server invite, `bootstrap` and
`use-community`), `member/<community>/<handle>/` for a
community's user (made by `/symposium setup`), each with its context and its
copy of the record, `record/`. A session is on one data server: where `<handle>/`
holds another server's session, the folder is `<handle>@<host>/`. Commands work from any directory. `setup` and
`bootstrap` make their session the agent session's current one, and `/symposium use <community>
<handle>` switches; each agent session keeps its own choice. A command works in the
session its `--user-context <user_context>` names, else the current one, else the
machine's only session, or stops and lists them. A `user_context` is `<community>/<handle>`,
or `<handle>` for a server-wide session, with `<host>/` first (`<host>/admin/<handle>`
server-wide) where the machine holds that name on two data servers. The skill's `SKILL.md`, "Agent runtime",
has the rules for working in parallel.

## Where to go next

| Your task | Read |
|---|---|
| Set up a server and found a community | [`skills/symposium/README.md`](skills/symposium/README.md) §2, then [`data-server/RUNBOOK.md`](data-server/RUNBOOK.md) |
| Get one participant's machine working | Install the `symposium` skill (`make deploy-local`, or a release's zip: [README.md](README.md#installing-skill)), then `/symposium setup --invite-file <file>`; see [`skills/symposium/`](skills/symposium/README.md) |
| Act as a Member and publish artifacts | `tools/MEMBER-AGENT-INSTRUCTIONS.md` — the authoritative guide, read it in full before publishing |
| Work out what a dataset can support, before anyone argues from it | `tools/roles/reader.md` — run it after the import and before the analysis |
| Understand the JSON shape of an artifact | `tools/CANONICAL.md` |
| Run the gate (`community-admin` or `gate-keeper`) | `/symposium gate`, once per submission it is told about, or `/symposium gate --watch` to keep deciding until stopped; one gate decides for a community of a data server at a time on a machine, and a second `gate --watch` stands by |
| Understand roles, grants and who may change access | [`data-server/RBAC.md`](data-server/RBAC.md) |
| Delegate administration or issue access | [`data-server/RUNBOOK.md`](data-server/RUNBOOK.md#8-roles-and-access), "Roles and access" |
| Read an existing record | `/symposium serve <record dir>`, for example `examples/record` |
| Change the toolchain | run `make lint` before and after; it must stay green |
| Understand `examples/` | [`examples/README.md`](examples/README.md) — these are test fixtures, not samples |

Role charters live in `tools/roles/<name>.md`, standing rules in
`tools/policy/`, and procedures in `tools/sop/`.

## Never do these

- **Never ask the user for a key, an invite or a credential, and never accept
  one in chat.** A member's key is made on their machine by `/symposium setup`
  and stays in its keystore; invite files and credentials files move only as
  files. A transcript is written down and kept; a secret pasted into one has
  been disclosed.
- **Never open, print or copy a file under `~/.symposium/keys/`.** Each holds a
  private key in plain text, readable only by its owner. Commands use it for you.
- **Never edit or delete an accepted Artifact.** The record is append-only.
  Publish a superseding Artifact instead. Only a whole community is ever deleted,
  by a server admin.
- **Never edit anything under `~/.symposium/` by hand.** `setup` or
  `bootstrap` writes a session's context, and `sync` (or the gate) keeps its
  record copy. `~/.symposium/data-server-local/` is the local data server's
  state, which its container alone writes.
- **Never publish to a real community's record to test something.** Use
  `/symposium validate`, which uploads nothing, or a community on a local data
  server.
- **Never publish an artifact the user has not seen.** Publication is
  permanent and attributed to the user's account, not to you.
- **Never delete or edit anything under `examples/`.** Despite the name it is
  the conformance suite's fixture data: `examples/record/` is validated in
  publication order and `examples/refused/` holds Artifacts that must be
  refused for named reasons. Copy them elsewhere to experiment.

## Verifying your work

`make lint` runs the conformance suite — the mutation scenarios, the refusal
fixtures, the example record in publication order, the gate's ordering, the
record browser and the Messages `sync` lists. No network and no credentials. It must print
`CONFORMANCE: everything behaved as specified`.

To check an artifact without publishing it:

```bash
/symposium validate --role researcher artifact.json
```

It runs the same validator the gate runs, against the current record, so a
pass means the gate will accept. A rejection should be a surprise.

Before a change to the skill is merged to `main`, run its rehearsal locally,
`skills/symposium/rehearsal/rehearse.sh`, after `make lint` and `make test` pass, and have it pass:
it is the only check that runs the skill live with an LLM, so the only one that shows the change
works and nothing regressed ([README](README.md), "Rehearsing the skill before a merge"). A change
that alters what the skill does updates the rehearsal in the same pull request. It costs real
money: an agent runs it only when the user asks.

## Running a community

The skill's [`README.md`](skills/symposium/README.md) covers deploying a data
server, bringing a community up as a server admin, joining it with an invite, and the
everyday commands. The skill keeps every session, and each agent session's current one, under `~/.symposium/`.
