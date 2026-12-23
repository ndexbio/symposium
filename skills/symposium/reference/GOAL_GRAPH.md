# Goals and their graphs

A `ResearchGoal` says what a line of work in a community is trying to find out, and every
artifact published for it names it in `serves_goals`
([the canonical form](../toolchain/tools/CANONICAL.md), "serves_goals"). This document defines
the set of artifacts that belongs to a goal — its **graph** — and the commands that read goals
and graphs from a session's copy of the record. A skill built on Symposium that needs to know
which artifacts a goal may draw on asks for the graph, and defines no rule of its own for it.

## A goal's graph

A goal's graph contains two kinds of artifacts.

1. **Owned artifacts:** every artifact whose `serves_goals` property names any version of the
   goal.
2. **Cited artifacts:** every artifact that an owned artifact cites, at the version it cites, in
   the owned artifact's
   `inputs`, `produced_by`, `used_models` or `extracted_from` property, or in the citation of
   one of its Grounds. A cited artifact still belongs to the goal named in the cited artifact's
   own `serves_goals` property. (`supersedes`, `recipients`, `serves_goals` and links in prose
   do not make an artifact cited.)

**The graph contains nothing else.** An artifact that only a cited artifact cites is not part of
the graph.

**Versions.** An artifact's versions are the artifacts of its own type linked to it by
`supersedes`, forwards and backwards; a supersession across types makes no version, and an
artifact superseding several joins their versions. Its latest version is the one no other version
supersedes; where versions branch, the most recently `created` latest version stands for it. Every
artifact keeps the addresses it was published with, and reading resolves its versions: a goal's
graph is the same whichever version of the goal is asked for.

Links are read from the addresses an artifact holds and resolved against the record, never from
what an artifact is called — the same resolver the record browser draws with. A link to an
artifact in another community, by its data-server location, is reported beside the graph and
not followed: that artifact is in another record.

The record browser (`/symposium serve`) draws this graph on its Goals page, one per current
goal, with every link derived among the artifacts in it.

## The commands

Each reads the copy of the record its session keeps (`record/`, brought up to date by `sync`),
works in a community's session, prints one JSON object, and writes nothing. Sync first.

| Command | Prints |
|---|---|
| `goals [--where <property>=<value> …] [--versions]` | each goal once, by its latest version, withdrawn goals left out: its name, `created`, `current`, its `versions` and its properties; `--where` keeps the goals whose latest version has every value given. With `--versions`, every version of every goal, withdrawn ones included, grouped by goal in order: each with its name, the `goal` (its latest version), `created`, `current`, its `supersedes_rationale` (empty for a first version) and its properties; `--where` then tests every version, each match a row |
| `graph --goal <name> [--goal <name> …] [--type <type>] [--versions]` | the graph of one goal, or of several together, from any version of each: the goal by its latest version, with its `versions`; each owned artifact once, by its latest version that serves the goal, the earlier serving versions in its `versions`; each cited artifact at the version cited. Each with its type, title, `created`, its `relation` (`goal`, `owned` or `cited`), the goals it belongs to, `current` and `superseded_by`; `--type` keeps only artifacts of that type. With `--versions`, every version of every owned artifact that serves the goal. Beside them, `external_links` (artifacts in another community the owned artifacts link to, as community and name) and `unresolved` (addresses in the owned artifacts' citing properties that name nothing in this copy) |
| `provenance --artifact <name>` | how one artifact was made: its `produced_by`, `inputs` and `used_models`, followed back as far as they go, each step with its depth |
| `check-goal --goal <name>` | whether the goal's owned artifacts keep the one-goal rule for runs ([`PUBLISHING_RUNS.md`](PUBLISHING_RUNS.md), "One community, one goal"): each serves versions of this goal alone, and each `supersedes` names only an artifact the goal owns |
| `goal-supersede --goal <g> --reason <text> --publisher-handle <h> [--community <c>] (--goal-file <new.json> \| --withdraw)` | publishes the goal's next version, as "Superseding a goal" sets out: `{"goal", "superseding", "withdrawn", "decision": "submitted", "publish_output"}` |

Where an owned artifact's newer version does not serve the goal, the version that serves it is
listed, its `superseded_by` naming the newer one. `current`, `superseded_by` and `versions` are
read from the record, never stored on an artifact.

## Superseding a goal

`goal-supersede` is the one way a goal is revised or withdrawn. Both publish the goal's next
version through the gate, with `supersedes` naming its latest version; the earlier versions are
never changed and nothing is removed from the record. Publishing the next version takes what any
submission takes, the `publish` grant, as publishing role `principal`.

| Use | The next version | What it means |
|---|---|---|
| `--goal-file <new.json>` (revise) | the new `text`, `title` and `description` (the file holds only these, at least one); every other property carried; `supersedes_rationale` the reason | the goal continues under its revised wording |
| `--withdraw` | every property carried; `supersedes_rationale` `Withdrawn by @<publisher handle>: <reason>` | the goal's work ends, and nothing replaces it |

| Property | Set by `goal-supersede` |
|---|---|
| `supersedes` | `["@<latest version>"]` |
| `supersedes_rationale` | from `--reason`: the reason as given for a revision; `Withdrawn by @<publisher handle>: <reason>` for a withdrawal |
| `skill`, and every property of the skill's own (`mode`, `short_name`, …) | carried from the latest version |
| `text`, `title`, `description` | from `--goal-file` when revising; carried when withdrawing |
| `authors` | the publisher |
| `name` | `<publisher handle>_principal_<short name>_goal_v<N+1>`, N the highest version number among the goal's versions |

- **A withdrawn goal** is one whose latest version carries the withdrawal marker
  ([the canonical form](../toolchain/tools/CANONICAL.md), "ResearchGoal"). `goals` leaves it out
  unless `--versions` is given, the goal chooser neither lists nor offers it, and
  `goal-supersede` refuses it: a withdrawal is final. Its versions and the work serving them stay
  in the record, citable, and `graph --goal` reaches them.
- **Before a withdrawal**, tell the user that a new version marks the goal withdrawn, while the
  goal and its work stay in the record.
- **A run whose goal is withdrawn while it publishes** carries on under the authorization it has,
  and `publishing finish` names the withdrawal.
- **A changed question** with a new short name is a new goal, not a version of this one.
- **What `goal-supersede` can supersede.** It reads the short name from the latest version's
  name, so it supersedes only a goal whose latest version is named
  `<handle>_principal_<short name>_goal_v<N>`, `<handle>` being that version's publisher — the
  name every skill built on Symposium gives its goals. A goal named any other way is refused,
  naming the form it needs; its next version is published by hand with `publish`, as
  publishing role `principal`, carrying the same `skill`, and the gate decides it as any other.
- **A goal that several of the publisher's communities hold**, as a cloned goal is, is superseded
  in the one `--community` names: `<community>`, or `<host>/<community>` where two data servers
  hold the name. Without it the command refuses, with `communities`, the values it takes, and the
  `user_contexts` that hold the goal: ask the user which. The other copies stay as they are.
- `goal-supersede` refuses: no such goal, or not a `ResearchGoal`; both modes or neither; a goal
  already withdrawn; a goal with several latest versions, naming them; a goal whose latest version
  is not named as above; a goal file unreadable,
  empty or holding another key; and passes a refusal from `publish` through.

## A run's input set

A run reads what its read call sites captured as one set, which
`/symposium goal-chooser graph --skill <skill> --call-site <c> …` prints
([`GOAL_CHOOSER.md`](GOAL_CHOOSER.md)); [`GOAL_ISOLATION.md`](GOAL_ISOLATION.md), "The run's data",
says it is the whole of what the run reasons over. The graph module puts it together, in one place
(`composite` in `tools/goals.py`), from one part per community captured:

- a community whose goals were captured gives those goals' graph, as `graph` gives several goals
  together;
- a community captured whole gives every artifact in its record copy, with the relation
  `community`.

It prints `parts` (each community: its `key`, `<host>/<community>`, `community`, `user_context`,
`goals_scope` and the `goals` taken, `null` for the whole community), `artifacts` (each as `graph`
gives it, with its `key` and `community`: the same name in two communities stays two artifacts),
`counts` by relation, `external_links` (each with the `key` of the community holding the link, and
`in_set`: true where it names an artifact in the set) and `unresolved` (by community). A run never
puts this set together itself from separate `graph` calls.

**Reading the set.** `goal-chooser graph` prints an index of the set, not its content; each
artifact's content is in its part's record copy, `<directory>/record/<name>.json`. Never read the
whole set into context at once, and read only the files the index names. Read it one of two ways:

- **Search,** where the work has terms to look for, such as a question's entities or a claim's
  subject: search the files the index names for them, and read only those that match.
- **Iterate,** where the work must weigh every artifact, such as an evidence review or a full
  tally: take the index in batches of up to 10 artifacts; read a batch, write what it yields to a
  working file in the run's folder, then take the next. What carries forward is the working file,
  not the artifacts read.

## For a skill built on Symposium

- Mark the skill's goals with `skill` ([the canonical form](../toolchain/tools/CANONICAL.md),
  "skill") and any properties of the skill's own, and find them with `goals --where`.
- State each call site's goal isolation level ([`GOAL_ISOLATION.md`](GOAL_ISOLATION.md)) by
  name, and read what a read call site captured with `goal-chooser graph`, the run's input set
  above; narrow it with `--type`, for example the `ScientificPublication` artifacts the goals hold
  or cite.
- Ask `provenance` only for an artifact the level allows reading, and read nothing it names
  further; it is not part of the graph.
- Before closing a run, `check-goal` its goal.
- A run's own goal is never superseded within the run: `publishing publish` refuses a second
  `ResearchGoal`. A goal is revised or withdrawn with `goal-supersede`, outside any run.
