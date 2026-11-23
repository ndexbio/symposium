# Goals and their graphs

A `ResearchGoal` says what a line of work in a community is trying to find out, and every
artifact published for it names it in `serves_goals`
([the canonical form](../toolchain/tools/CANONICAL.md), "serves_goals"). This document defines
the set of artifacts that belongs to a goal — its **graph** — and the commands that read goals
and graphs from a session's copy of the record. A skill built on Symposium that needs to know
which artifacts a goal may draw on asks for the graph, and defines no rule of its own for it.

## A goal's graph

A goal's graph contains two kinds of artifacts.

1. **Owned artifacts:** every artifact whose `serves_goals` property names the goal.
2. **Cited artifacts:** every artifact that an owned artifact cites, in the owned artifact's
   `inputs`, `produced_by`, `used_models` or `extracted_from` property, or in the citation of
   one of its Grounds. A cited artifact still belongs to the goal named in the cited artifact's
   own `serves_goals` property. (`supersedes`, `recipients`, `serves_goals` and links in prose
   do not make an artifact cited.)

**The graph contains nothing else.** An artifact that only a cited artifact cites is not part of
the graph.

Links are read from the addresses an artifact holds and resolved against the record, never from
what an artifact is called — the same resolver the record browser draws with. A link to an
artifact in another community, by its data-server location, is reported beside the graph and
not followed: that artifact is in another record.

## The commands

Each reads the copy of the record its session keeps (`record/`, brought up to date by `sync`),
works in a community's session, prints one JSON object, and writes nothing. Sync first.

| Command | Prints |
|---|---|
| `goals [--where <property>=<value> …]` | every `ResearchGoal`, or those whose properties have every value given; each with its name, `created`, whether it is current (not superseded), and its properties |
| `graph --goal <name> [--goal <name> …] [--type <type>]` | the graph of one goal, or of several together: each artifact with its type, title, `created`, its `relation` (`goal`, `owned` or `cited`), the goals it belongs to, and whether it is current; `--type` keeps only artifacts of that type. Beside them, `external_links` (artifacts in another community the owned artifacts link to, as community and name) and `unresolved` (addresses in the owned artifacts' citing properties that name nothing in this copy) |
| `provenance --artifact <name>` | how one artifact was made: its `produced_by`, `inputs` and `used_models`, followed back as far as they go, each step with its depth |
| `check-goal --goal <name>` | whether the goal's owned artifacts keep the one-goal rule for runs ([`PUBLISHING_RUNS.md`](PUBLISHING_RUNS.md), "One community, one goal"): each serves this goal alone, and each `supersedes` names only an artifact the goal owns |

Superseded versions stay in a graph, as they stay in the record; `current` and `superseded_by`
say which stands.

## For a skill built on Symposium

- Mark the skill's goals with `skill` ([the canonical form](../toolchain/tools/CANONICAL.md),
  "skill") and any properties of the skill's own, and find them with `goals --where`.
- Read what a goal may draw on with `graph`; narrow it with `--type`, for example the
  `ScientificPublication` artifacts a goal holds or cites.
- Ask `provenance` only for the one artifact whose making matters; it is not part of the graph.
- Before closing a run, `check-goal` its goal.
