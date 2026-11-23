# Publishing from a run: for a skill built on this one

A run of a skill built on Symposium, kept as [`RUNS.md`](RUNS.md) sets out, may publish into a
community record. This document says how such a run publishes. Everything about communities,
goals and publishing that a run needs is defined here.

## One community, one goal

- **One community per run.** A run publishes into exactly one community.
- **One goal per run.** The run opens a `ResearchGoal` of its own in that community, with the
  `skill` property set to the skill's name ([the canonical form](../toolchain/tools/CANONICAL.md),
  "skill"), and:
  - **everything it publishes serves that goal alone**: its `serves_goals` names it and nothing
    else;
  - **it supersedes only what it published**: where this run disagrees with another run's
    artifact, its own artifact says so and cites it;
  - **it reuses another goal's work only by citing it**, and publishes for its own goal.

  So runs share a community, each with its own work, and a run's artifacts are found from its
  goal ([`GOAL_GRAPH.md`](GOAL_GRAPH.md)). Before closing, `check-goal` the run's goal. A run
  resumed after an interruption carries on its own goal; a new piece of work is a new run with a
  new goal.
- **Artifact names per each goal must be unique across all artifacts in the community.** A skill
  that builds its artifact names from a token records it in `publishing.json` as `name_token`,
  starting as the run's short name. Before opening its goal, the skill checks that no goal in the
  community carries that token in the goal property the skill names (`goals --where
  <property>=<token>`); where one does, the user gives another token, and `name_token` records it.
  The run's short name keeps its value.

## `publishing.json`

A file of its own in the run's folder, beside `run.json`, defined here alone. It holds:

```json
{"community": "<the community the run publishes to>",
 "goal": "<the run's goal's artifact name, once opened>",
 "name_token": "<the token in the run's artifact names>",
 "user_contexts": {"<part the run plays>": "<user_context, exactly as /symposium use printed it>"}}
```

The skill names its parts (for example `publisher` and `gate`) and adds any field of its own. The
main agent is its one writer. A publishing run resumes by reading `run.json`, as `RUNS.md` sets out, and
`publishing.json`, then syncing and taking what has been accepted from the record itself.

## Who a command runs as

**Every command a run issues names the user context it runs as**, with `--user-context`. That is
the one way a run chooses who acts, so the run works whatever the agent session's current context
is, and several runs and sub-agents work side by side.

- **A value comes from the listing `/symposium use` prints**, where each entry gives it as
  `user_context`. Record it in `publishing.json` against the part it plays, and pass it back as it
  was printed.
- **Read `session` in each command's report** to confirm it ran as the context you named.
- **Where a command is refused for a context this machine does not hold**, the refusal carries the
  listing. Correct `publishing.json` from it and tell the user what changed.
- **The agent session's current context stays as it is for the whole run.** `setup`, `bootstrap`
  and `use-community` each make their session the agent session's current one; the run carries on,
  because each of its commands names its own. A `use` by one sub-agent would change the current
  context for all of them, so the run's sub-agents name theirs with `--user-context` too.

## The gate, for the whole of publishing

Before a run's first submission, start `gate --watch` as a background command, under a user
context that holds the `gate` grant, and leave it running as
[Commands that keep running](../SKILL.md#commands-that-keep-running) sets out. One gate decides for
a community on a machine: where another is already watching, yours stands by and watches from the
moment that one ends, so start yours without looking for another.

- **Which context**: from the listing, the contexts in the publishing community whose roles are
  `community-admin` or `gate-keeper` ([roles and access](../toolchain/data-server/RBAC.md#roles)).
  One: use it, and record it. Several: ask the user, as a pick list. None: the gate runs from
  another machine; say so, publish, and wait for its decisions.
- **A community's gate runs from one machine.** Where the user says it already runs elsewhere,
  start none here.
- **Validate before submitting.** What the gate will find, `validate` finds first.
- **Read each decision by the artifact's name.** Accepted, the artifact is in the publishing
  context's copy of the record after a `sync`. Rejected, it is among the replies `sync --replies`
  lists, each with the artifact it is about.
- **An artifact cites only what the gate has accepted**, so a run publishes in layers and releases
  each layer once what it cites is in the record.
- **Stop the gate when publishing is done.** Once the run's last artifact is accepted and nothing
  it submitted waits for a decision, stop the gate it started, and say so. A gate the run did not
  start is another's, and keeps running.

## Sub-agents publishing side by side

Give each sub-agent the user context it publishes as, exactly as recorded, the publishing role,
and the artifact names it owns. It builds, validates and publishes its share in order, and returns
a file per artifact in the run's folder saying what was accepted. One sub-agent to a name: two
publishing the same name collide, and the second is refused.

## What the skill itself states

| The skill says | For example |
|---|---|
| which goal properties of its own mark its goals, beside `skill`, so `goals --where` finds them | a mode; the name token |
| which parts the run plays, each needing a user context | a publisher and a gate; a reader of another community; a team of members |
| how its artifact names are built from the name token | `<account>_<role>_<name token>_<topic>_v<N>` |
