# Publishing from a run: for a skill built on this one

A run of a skill built on Symposium, kept as [`RUNS.md`](RUNS.md) sets out, may publish into a
community record. It does so through the `publishing` commands, which this document defines,
and which keep the run's publishing state in `<run>/publishing.json`.

## The run's goal, the anchor of its work

The `ResearchGoal` the run opens in the step `open_goal` is the anchor from which everything the
run published is found. Every artifact names that goal alone in `serves_goals`, so the goal's
graph holds every artifact the run published and every artifact those cite, and nothing else
([`GOAL_GRAPH.md`](GOAL_GRAPH.md)). Other runs, queries and reports reach the run's work through
that graph.

## One community, one goal

- **One community per run.** A run publishes into exactly one community.
- **One goal per run.** The run opens a `ResearchGoal` of its own in that community, with the
  `skill` property set to the skill's name ([the canonical form](../toolchain/tools/CANONICAL.md),
  "skill"), and:
  - **everything it publishes serves that goal alone**: its `serves_goals` names it and nothing
    else;
  - **it supersedes only what it published**: where this run disagrees with another run's
    artifact, its own artifact says so and cites it;
  - **what its artifacts may cite is its output call site's publish level**
    ([`GOAL_ISOLATION.md`](GOAL_ISOLATION.md)), and it publishes for its own goal.

  So runs share a community, each with its own work. `publishing publish` checks each artifact
  against these rules before submitting it, and `publishing finish` runs `check-goal` over the
  whole goal. A run resumed after an interruption carries on its own goal; a new piece of work is
  a new run with a new goal.

## Every submission through `publishing publish`

Every artifact the run publishes, the goal first, goes through `publishing publish`, which names
the member who authors it with `--publisher-handle` and runs Symposium's `publish` in that
member's session in the run's community. Publication is serial: one artifact per call, and an artifact cites only
what the gate has accepted, so the run publishes in layers and releases each layer once what it
cites is in the record (`sync`, then the record copy). `validate` finds first what the gate will
find.

## The gate

`publishing start` records where the community's gate runs: on this host, as a handle whose
session holds the `gate` grant (`--gate-handle`), or on another (`--no-gate`). The step
`open_goal` starts it on this host as a background command, as
[Commands that keep running](../SKILL.md#commands-that-keep-running) sets out; one gate decides
for a community of a data server on a machine, and a second stands by. Once publishing is finished, the run stops
the gate it started, and says so; a gate the run did not start is another's, and keeps running.

## Sub-agents publishing side by side

Give each sub-agent its publisher handle, its publishing role and the artifact names it owns. It
builds, validates and publishes its share with `publishing publish`, which at `ready` writes
nothing to `publishing.json`, and returns a file per artifact in the run's folder saying what was
accepted. One sub-agent to a name: two publishing the same name collide, and the second is
refused.

## A unique goal short name

Every publishing run has a goal short name, `goal_short_name_default`: the run's short name, or
another the user gives. No other goal in the community carries it in the goal property the skill
names (`--goal-name-property`), and every artifact name the run publishes carries it as a whole
token, `_<short name>_`.

## The flow at a call site

1. The skill establishes its community: the one community the run publishes to, founded and
   joined where it is new. `--community` takes its name, or `<host>/<community>` where this machine
   holds sessions for that name on two data servers.
2. The skill settles the gate with the user. The gate runs on another host: `--no-gate`. It runs
   on this host: list this machine's handles in the community whose roles hold the gate grant,
   from `/symposium use`; ask the user which; pass `--gate-handle <h>`.
3. The skill runs `/symposium publishing start --skill <skill> --community <community>
   --goal-name-property <property> (--gate-handle <h> | --no-gate) [--goal-short-name <n>]
   [--role-types <file>] [--size-classes <file>]`, with `--role-types` where it publishes types of
   its own ("A skill's own types"), and `--size-classes` where it sizes what it publishes ("Sizing
   what a run publishes"). Where it refuses because the short name is taken, the skill asks the user for another
   and runs it again with `--goal-short-name <n>`.
4. The skill activates each `active_step` in turn, as the Publishing Step Definitions set out,
   until `finished`. Every submission, by the skill or a sub-agent, goes through `/symposium
   publishing publish --skill <skill> --publisher-handle <h> [--role <role>] <artifact.json>`,
   naming the member who authors it. On a later sitting, `publishing status` gives the state and
   the active step.

## A skill's own types

A skill that publishes an artifact type of its own registers it for its run at `publishing start`,
with `--role-types <file>`: a JSON object mapping a publishing role to the types the skill adds to
it, e.g. `{"hypothesize": ["SurveyPlan"]}`. Each role has a charter in `tools/roles/`, and each type
is the skill's own: one the specification or this profile defines is refused. The map is recorded
as `role_types`. Each `publishing publish --role <role>` then passes that role's registered types to
Symposium's `publish` as `--allow-types`, which adds them to the role's `may_publish` for that
submission alone; the charter's other limits, and the gate, are unchanged.

Registering a type never makes it groundable. `may_publish` is the publishing session's own limit,
and the gate does not read it. Groundability is decided as for every artifact
([the canonical form](../toolchain/tools/CANONICAL.md), "Beyond this profile"): a type of a skill's own is
groundable unless its header declares `groundable: false`, and the skill states which where it
defines the type. The gate accepts such a type with a REVIEW finding that the specification and
this profile do not define it.

## Sizing what a run publishes

A skill that passes `--size-classes <file>` to `publishing start` has every artifact the run
publishes sized as [`SIZING.md`](SIZING.md) sets out: each property is classed by the skill's
size-classes file, a part over its limit is stored as a file in the community's `files`
collection and cited from a `<part>_download` Content, and the artifact is rewritten as its thin
form before it is submitted. A narrative's summary is read from the file beside the artifact
file, `<artifact file>` with `.json` replaced by `.summary.md` ([`SIZING.md`](SIZING.md), "The
summary"). `publishing publish` does it, before Symposium's `publish`, and its
result lists what moved as `moved`; `publishing size` says what would move, storing and rewriting
nothing. The file's path is recorded as `size_classes`, and the file is read and checked against
[`size_classes.schema.json`](size_classes.schema.json) at `start` and at every `publish`. A run
started without it publishes each artifact as it is built.

## The state: `publishing.json`

`<run>/publishing.json` is written only by the `publishing` commands, and satisfies
[`publishing_schema.json`](publishing_schema.json): every field below is required, but
`published_goal_name`, which is required once `active_step` is `ready` or `finished`, and
`host`, which is written where the sessions of the community name their data server, and
`role_types`, which is written only where `start` is given `--role-types`, and `size_classes`,
which is written only where `start` is given `--size-classes`; no other field is allowed. A skill's own fields go in `run.json`, as `RUNS.md` sets out.

| Field | Type | Present | Meaning |
|---|---|---|---|
| `skill` | string | always | from `--skill`; the goal must carry it as `skill` |
| `community` | string | always | the community's name, from `--community` |
| `host` | string | where its sessions name their data server | the host and port of the community's data server; every command of the run works there |
| `goal_name_property` | string | always | from `--goal-name-property`; the goal property that carries `goal_short_name_default` |
| `goal_short_name_default` | string | always | `--goal-short-name`, or the run's short name from `run.json`; checked free by `start` |
| `gate_handle` | string or null | always | from `--gate-handle`, validated by `start`; null when the gate runs elsewhere |
| `gate_elsewhere` | boolean | always | true when `start` was given `--no-gate` |
| `role_types` | object: role → list of types | where `start` was given `--role-types` | the types the skill adds to each role for this run ("A skill's own types"); passed as `--allow-types` by `publishing publish --role <role>` |
| `size_classes` | string | where `start` was given `--size-classes` | the size-classes file's full path ("Sizing what a run publishes"); read and checked at every `publishing publish` |
| `published_goal_name` | string | once the gate accepts the goal | the goal's artifact name, recorded by `publishing publish` when the gate accepts the `ResearchGoal` it submitted in the step `open_goal` |
| `finished` | boolean | always | set true by `publishing finish`; set false by `publishing publish` at `finished` |
| `active_step` | `open_goal` \| `ready` \| `finished` | always | the current step the agent must activate; see the Publishing Step Definitions |

## Publishing Step Definitions

`publishing start` sets `active_step` to `open_goal`; the gate's acceptance of the goal, recorded
by `publishing publish`, sets `ready`; `publishing finish` sets `finished`; `publishing publish`
at `finished`, for a change asked for after the run closed, sets `ready` again.

| Name | Order | Description |
|---|---|---|
| `open_goal` | 1 | Where `gate_elsewhere` is false, run `/symposium gate --watch --user-context <community>/<gate_handle>` as a background command, with both values from `publishing.json` (and `<host>/` before them where this machine holds that name on two data servers), and leave it running. Then build the run's `ResearchGoal` (the anchor), carrying `skill`, and `goal_short_name_default` in `goal_name_property`. Submit it with `publishing publish --publisher-handle <h> <goal.json>`, which waits for the gate's decision, for up to 90 seconds. Accepted: `published_goal_name` is recorded and `active_step` becomes `ready`. Rejected: the reply's text, the gate's failures, is printed; fix and resubmit. No decision within the bound: it says so, names the gate that must be watching, and changes nothing; run it again to resume waiting. |
| `ready` | 2 | Where `gate_elsewhere` is false and the gate this run started was stopped at `finished`, start it again as `open_goal` does. Publish artifacts in layers with `publishing publish --publisher-handle <h>`; each cites only what is accepted. When the last is accepted, run `publishing finish --publisher-handle <h>`. |
| `finished` | 3 | `check-goal` has passed; publishing is done. Stop the gate if this run started it. |

## The commands

Each finds the run through this agent process's pointer (`run start`) and its state through
`<run>/publishing.json`, and prints one JSON object to stdout: on success, the object its Output
column gives, exiting 0; on a refusal, the object in [Errors](#errors), exiting 1. `<publishing>`
stands for the full contents of `publishing.json` after the command, and `<step>` for the
description of its `active_step`, as the Publishing Step Definitions give it.

| Command | Does | Output |
|---|---|---|
| `publishing start --community <c> --goal-name-property <p> (--gate-handle <h> \| --no-gate) [--goal-short-name <n>] [--role-types <file>] [--size-classes <file>]` | Takes exactly one gate flag; the skill settles which with the user first ("The flow at a call site", step 2). Takes any session this machine holds in `<c>`; where there is none, it refuses with "no session is established for `<c>` on this machine"; where `<c>` is on two data servers, it refuses with `communities`, the `<host>/<community>` values to choose from. Validates the gate: `--no-gate` sets `gate_elsewhere` true; `--gate-handle` must be a session this machine holds in `<c>` and hold the gate grant, read after refreshing that session's access with `access`; it is recorded. Validates the goal short name (the flag's value, or the run's short name): reading the community's goals as the session it took, after a sync, no goal in `<c>` already carries it in `<p>`; recorded as `goal_short_name_default`. Validates `--role-types`, where given: each role has a charter in `tools/roles/`, and no type is one the specification or this profile defines; recorded as `role_types`. Validates `--size-classes`, where given: the file is readable and satisfies [`size_classes.schema.json`](size_classes.schema.json), and no limit it sets is over `EMBED_REVIEW`; its full path is recorded as `size_classes`. On any failure it refuses, names the failure and writes nothing. Otherwise writes `publishing.json` with `active_step` `open_goal`. Where the file exists, it leaves it unchanged for the same community, gate setting, size classes and role types, and the same short name where `--goal-short-name` is given, and refuses different ones. | `{"publishing": <publishing>, "active_step_description": "<step>"}` |
| `publishing publish --publisher-handle <h> [--role <role>] <artifact.json>` | Accepts the goal at `open_goal` and other artifacts at `ready` or `finished`, and refuses anything else; at `finished` it sets `active_step` to `ready` and `finished` to false. Checks `<h>` holds the publish grant (its access refreshed) and the artifact's name carries `goal_short_name_default` as a whole token, `_<short name>_`. The goal: carries `skill`, and the short name in `goal_name_property`. Every other artifact: keeps the rule in "One community, one goal": `serves_goals` is exactly `published_goal_name`, and `supersedes` names only an artifact the goal owns ([A goal's graph](GOAL_GRAPH.md#a-goals-graph)), the check `check-goal` makes over the whole goal, made here on one artifact against the publisher's record copy before it is submitted. Where `size_classes` is recorded, it syncs and sizes the artifact as [`SIZING.md`](SIZING.md) sets out: it runs Symposium's validator on the artifact as built, stores each part over its limit in `files` as `<publisher>`, and rewrites the artifact file as its thin form; what the rules refuse is refused, and nothing is submitted. Every artifact: each Content whose `location` is a data-server citation is read with `data stat`, and a file in this community's `files` collection stored under another name than `<artifact name>.<content name>`, with or without an extension, is refused ([`SIZING.md`](SIZING.md), "Files"). Then runs Symposium's `publish` as `--user-context <community>/<h>`, with `--allow-types` naming the types `role_types` registers for `<role>`, where it registers any. For the goal, it syncs until the gate decides, for up to 90 seconds: accepted (the goal is in the publisher's record copy), it records `published_goal_name` and sets `ready`; rejected (a reply in the publisher's inbox to this submission of the goal, so a reply to an earlier submission of the same name is not taken for this one), it stays at `open_goal`; no decision within the bound, it refuses and names the gate that must be watching. Run again on a goal still waiting, it resubmits nothing and resumes waiting. At `ready` it writes nothing to `publishing.json`, so sub-agents publish side by side. | Where the run sizes, each result also carries `"moved": [{"part", "file", "citation", "bytes", "limit", "limit_value", "limit_source"}]`. The goal: `{"artifact": "<name>", "decision": "accepted" \| "rejected", "reply": "<the reply's text, listing the gate's failures, when rejected>", "publishing": <publishing>, "active_step_description": "<step>"}`. Any other artifact: `{"artifact": "<name>", "decision": "submitted", "publish_output": "<the text Symposium's publish printed>"}`; its acceptance is read from the record after a `sync`. |
| `publishing size --publisher-handle <h> <artifact.json>` | Where `size_classes` is recorded: reads the artifact, syncs as `<h>` (its read grant checked), runs Symposium's validator on it, and says what `publish` would move to a file, or refuses what the rules refuse ([`SIZING.md`](SIZING.md)). Stores nothing and rewrites nothing. | `{"artifact": "<name>", "would_move": [{"part", "class", "bytes", "limit", "limit_value", "limit_source", "file"}]}` |
| `publishing status` | Reads the state, changing nothing. Used on resuming. | `{"publishing": <publishing>, "active_step_description": "<step>"}` |
| `publishing finish --publisher-handle <h>` | Runs `check-goal` on `published_goal_name`, reading as `<h>` after a sync; where it passes, sets `finished` to true and `active_step` to `finished` in `publishing.json`. | `{"publishing": <publishing>, "active_step_description": "<step>"}` |

| Command | Flag | Required | Meaning |
|---|---|---|---|
| every command | `--skill <skill>` | yes | the skill whose run this is; with this process's pointer (from `run start`) it finds `<run>`; the value the goal must carry as `skill` |
| `start` | `--community <c>` | yes | the one community the run publishes to, `<community>` or `<host>/<community>`; this machine holds a session there |
| `start` | `--goal-name-property <p>` | yes | the goal property, named by the skill, that carries the goal short name (e.g. `short_name`) |
| `start` | `--gate-handle <h>` | one of two | the handle that runs the gate on this host; this machine holds its session in `<c>`, holding the gate grant |
| `start` | `--no-gate` | one of two | the gate runs on another host; sets `gate_elsewhere` true (default false) |
| `start` | `--goal-short-name <n>` | no | the goal short name, where the user gives one other than the run's short name; no goal in `<c>` already carries it |
| `start` | `--size-classes <file>` | no | the skill's size-classes file ("Sizing what a run publishes"); every artifact the run publishes is sized by it |
| `start` | `--role-types <file>` | no | a JSON object mapping a chartered publishing role to the types of the skill's own it adds to that role, for this run ("A skill's own types") |
| `publish` | `--publisher-handle <h>` | yes | the member handle that submits this artifact; it holds the publish grant |
| `publish` | `--role <role>` | no | the publishing role, passed to Symposium's `publish` with the types `role_types` registers for it |
| `publish` | `<artifact.json>` | yes | the artifact file to submit; where the run sizes, rewritten as its thin form |
| `size` | `--publisher-handle <h>` | yes | the member handle whose copy of the record the validator reads |
| `size` | `<artifact.json>` | yes | the artifact file to size, unchanged |
| `finish` | `--publisher-handle <h>` | yes | the member handle whose copy of the record `check-goal` reads |

## Errors

Every refusal but a key's exits 1, changes nothing, and prints `{"error": "<what was refused, and why>",
"active_step": "<active_step, where publishing.json exists>", "active_step_description":
"<step>"}`, with what the refusal names beside them (the goals carrying a taken short name, the
one-goal faults, Symposium's `publish` output, the `check-goal` report).

| Situation | Refused by | What the agent does |
|---|---|---|
| the session's key cannot be opened: exit 4, with `key_error` | any | acts by `key_error` ([SKILL.md](../SKILL.md#a-key-that-cannot-be-opened)); once the key opens, runs the same command again, which goes on from where it stopped |
| no session is established for the community on this machine | `start` | tells the user; once they have joined the community, runs `start` again |
| neither or both gate flags | `start` | settles the gate with the user; runs `start` with exactly one |
| a bad `--gate-handle` | `start` | settles the gate again; runs `start` again |
| the short name is already taken | `start` | asks the user for another; runs `start` with `--goal-short-name` |
| no `publishing.json` | `publish`, `status`, `finish` | runs `start` |
| `--role-types` naming a role with no charter, a type the specification or this profile defines, or no types | `start` | corrects the map; runs `start` again |
| `--size-classes` naming a file that is not readable, breaks its schema, or sets a limit over `EMBED_REVIEW` | `start`, and `publish` where the file has changed since | corrects the file; runs the command again |
| `start` with a different community, gate setting, short name, size classes or role types | `start` | none: a new community is a new run |
| `publish` out of step | `publish` | activates `active_step`, then resubmits |
| no decision on the goal within 90 seconds | `publish` | checks the gate is watching (starts it where `open_goal` says to); runs the same `publish` again to resume waiting |
| a second `ResearchGoal` at `ready` | `publish` | none |
| a bad handle, or a name without the short name | `publish` | corrects it and resubmits |
| the artifact breaks the one-goal rule | `publish` | corrects the artifact |
| `--size-classes` naming a file with a `narrative` rule on a property other than `text` | `start`, and `publish` where the file has changed since | corrects the file; runs the command again |
| sizing refuses the artifact: no rule for its topic, a narrative `text` whose summary file (`<artifact file>.summary.md` in place of `.json`) is missing, blank, over `NARRATIVE_LIMIT` or holds an image, an artifact file not ending in `.json` where its `text` is narrative, a property over its limit that does not move, cited content over `EMBED_REVIEW`, an embedded image, a validator failure as built, or a stored file of the same name with other content | `publish`, `size` | corrects the artifact as the refusal names ([`SIZING.md`](SIZING.md)); a changed artifact already stored is a new `_v<N>` |
| a Content cites a file in this community's `files` collection stored for another artifact or Content (`content`, `stored_name` and `required_name` name it) | `publish` | stores this artifact's own file as `<artifact name>.<content name>.<extension>`, cites it, and runs the same `publish` again |
| a refusal from Symposium's `publish` | `publish` (its output passed through as `publish_output`) | corrects what it names |
| `finish` before `ready`, or `check-goal` fails | `finish` | activates `active_step`, or corrects what `check-goal` names |

## What the skill does, and what Symposium checks

- **The skill** establishes its community (founds and joins it where new); settles the gate and
  passes `--gate-handle` or `--no-gate`; passes `--goal-short-name` where the user gives another
  short name; passes `--role-types` for the types of its own it publishes; passes `--size-classes` with its
  size-classes file, and writes each narrative artifact's summary file beside its artifact file; supplies the other
  flags; builds its goal and artifacts; names the handle that
  publishes each artifact.
- **Symposium** checks the community session, the gate handle, the short name, the role types and
  the size-classes file, in `start`;
  the order of the steps, including the gate's acceptance of the goal before `ready`; at each
  submission, the grant, the short name in the name, the one-goal rule, and, where the run sizes,
  the artifact's size, storing what moves; `check-goal` at the
  end; and keeps the state across sittings.
