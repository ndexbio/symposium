# Goal isolation levels

A skill built on Symposium works from research goals: it reads the goals the user chooses at its
call sites, and publishes for one goal of its own. An isolation level says how far a run may
reach beyond those goals: which artifacts of a record it may read, which it may cite, and whether
it may look outside the data server. Symposium defines the levels here, once. A skill states, for
each call site, the level it runs at, by name; it restates none of what a level says.

| Level | Kind | Allowed to read or cite | Outside the data server |
|---|---|---|---|
| Sealed Read | read | the graphs of the goals captured at the call site, and the run's own goal's artifacts | not resolved |
| Open Read | read | the same as Sealed Read | resolved |
| Unbounded Read | read | everything in the communities captured at the call site | resolved |
| Bounded Publish | publish | the run's own goal's artifacts only | n/a |
| Captured Publish | publish | the run's own goal's artifacts, and artifacts in the graph of a goal captured at a read call site | n/a |
| Unbounded Publish | publish | any artifact of any goal in a community captured at the run's call sites | n/a |

## Terms

- **The run's own goal** is the goal the run opens with `publishing start`. Its artifacts are those
  whose `serves_goals` names it.
- **A captured goal** is a goal a read call site's response captures. Where a community's
  `goals_scope` is `chosen`, its listed goals are captured; where it is `every`, every goal of that
  community matching the call site's filter is. Where it is `none`, the community is captured but
  no goal in it is: only Unbounded Read reads anything there.
- **A run's input** is the set `/symposium goal-chooser graph --skill <s> --call-site <c> …` gives
  for its read call sites: the graphs of every captured goal, in every community captured, each
  artifact once, tagged with its community; and, for a community captured whole, every artifact
  in it. A run never assembles this set itself, from separate `graph` calls.
- **A goal's graph** is what `graph --goal <goal>` gives from a synced copy of the record
  ([GOAL_GRAPH.md](GOAL_GRAPH.md)): the goal's own artifacts and the artifacts they cite, and
  nothing else. An artifact that only a cited artifact cites is not in the graph.
- **To read** an artifact is to open it in any way: its file in the record copy, `graph`,
  `provenance`, or a file it stores on the data server.
- **To cite** an artifact is to name its address in an artifact the run publishes: in `inputs`,
  `produced_by`, `used_models`, `extracted_from`, or the citation of a Ground.
- **Outside the data server** is any location that is not an address on the data server: a web
  page, a DOI or PMID, a file on another server such as GNPS2, a literature database.

## How a call site states its levels

- **A read call site** — one that captures goals for the run to read — states one read level. It
  governs how the run reads the goals captured there, including whether it follows a location
  outside the data server that their artifacts name.
- **An output call site** — the one that captures the community the run publishes into — states
  one read level and one publish level. The read level governs the run's own work: its own goal's
  artifacts, and whether it may search or fetch outside the data server. The publish level
  governs what its artifacts may cite.

A skill states them in its own prose, where it describes the call site, by the level's name:
"`interpret.analyses` runs at Open Read, a Symposium goal isolation level." It names no path into
Symposium's files; Symposium's own routing leads to this document.

## The run's data

**The input set is the whole of what the run reasons over.** For a call site it is the set
`goal-chooser graph` gives. For a run it is that set for each of its read call sites, plus its
own goal's artifacts, plus, at Open Read, what the run itself fetched from outside the data
server. Nothing else is data for the run.

Whatever else is at hand is not data, however it got there and however relevant it looks:
- the rest of a record copy, which `sync` brings to this machine whole;
- artifacts, files or graphs read earlier in the conversation, for another call site, another
  question or another run;
- another run's folder, its results or its report;
- what a tool printed that the set does not contain, such as a goal listing, `provenance`, or an
  error message naming an artifact.

None of these is read again, cited, or drawn on to answer, weigh or fill a gap.

**When the set changes, what came from the old set stops being data.** This happens when a call
site is captured again (a changed source, a new question), or when a captured goal is
superseded. Conclusions drawn from the old set are drawn again from the new one, not carried
over.

**What the set does not hold is a gap, and is reported as one:** "the chosen goals hold nothing
on …". The run does not reach for something else to close it.

## At every level

- **Before a community is captured, nothing in it is read.** A community becomes readable only
  through a call site, at that call site's level.
- **A goal that was not captured is not used.** Not its graph, not one of its artifacts, even
  where its name, title or DOI matches what the run needs. To use it, the user captures it at a
  read call site of the run; where the skill has none for it, the run does the work itself, for
  its own goal.
- **A link into another community is not followed.** Where a graph names an artifact held in
  another community, it is reported as "held in `<community>`, not read", unless that artifact is
  itself in the input set (`goal-chooser graph` marks it `in_set`).
- **Where what the run needs is not within its levels, it says so to the user** and does not look
  for it elsewhere.
- **Every artifact the run publishes serves its own goal alone**: `serves_goals` names that goal
  and nothing else ([PUBLISHING_RUNS.md](PUBLISHING_RUNS.md), "One community, one goal").

## Sealed Read

The run reads the set `goal-chooser graph` gives for the call site: the graph of each goal
captured there, in every community captured, and the files those artifacts store on the data
server. At an
output call site, it reads its own goal's artifacts.

It reads nothing else in any community: not the rest of the record copy, not another goal's
graph, not an artifact outside the graph that a graph artifact cites. `provenance` is asked only
for an artifact in a graph the run reads, and an artifact it names outside that graph is not read.

**Outside the data server, nothing is resolved.** A location that leads outside — a URL, a DOI, a
PMID — stays unfollowed. Nothing is searched for, on the web or in a literature database. What
the captured artifacts say is all the evidence the run has; where they do not say enough, the
run says so.

**The agent's own knowledge is never evidence.** It may explain a term or connect what the record
holds, labelled as general knowledge, and is never presented as what the record holds. A skill
whose method allows no such knowledge at all says so as part of its method.

## Open Read

The run reads what Sealed Read allows, and nothing more of any community.

**Outside the data server, locations are resolved** as the skill's work requires: a file is
fetched from its URL, a DOI or PMID is looked up, the literature or the web is searched. What is
found is outside data. It enters the record only as content of an artifact the run publishes for
its own goal, with the location it came from, and is cited there.

Outside data never opens a way into the record. Where a paper the run found is also held by an
artifact of a goal that was not captured, that artifact is not read or cited; the run publishes
its own.

## Unbounded Read

The run reads everything in each community captured at the call site, whatever goal an artifact
serves, and resolves locations outside the data server as Open Read does. A link into a community
that was not captured is still not followed.

## Bounded Publish

The run's artifacts cite only artifacts of its own goal: what it published in this run, and on
resuming, what it published earlier for the same goal. Outside data it uses is published as its
own artifacts first, and cited there.

A run with read call sites uses what they capture, and so states Captured Publish, not this
level.

Two runs on the same question in one community each publish their own artifacts. The same paper
or file may then be held by two goals; that is intended, and keeps each goal's graph whole.

**Listing goals.** To find whether a similar run exists, or whether a short name is free, the run
may list the goals of the community it publishes into, by name and properties (`goals --where
…`). It reads no listed goal's graph. It shows the user what it listed; where the user wants to
build on one, that goal is captured at a read call site, if the skill has one.

## Captured Publish

The run's artifacts cite artifacts of its own goal, and artifacts in the graph of a goal captured
at one of its read call sites.

- **From another community**, an artifact cannot be cited directly: a Ground cites only an address
  in its own record. The run publishes a **link-back copy** in its own community, serving its own
  goal, that holds the content word for word and links back to the source: its community, its
  goal and its address. The copy is made by script and compared with the source before it is
  submitted. The run cites the copy.
- **In the same community**, a captured artifact is cited directly, by its address, or through a
  link-back copy where the skill's method keeps one; for example, a copy of a table the artifact
  holds as a file.

An artifact of a goal that was not captured is not cited, even in the same community and even
where it holds the same paper or table.

Where the run shows that a captured artifact is wrong, its own finding says so and cites it.
Where the artifact belongs to a goal that was not captured, the report names it, and nothing
cites it.

**Listing goals**, as Bounded Publish allows.

## Unbounded Publish

The run's artifacts may cite any artifact of any goal in a community captured at one of its call
sites, its output community included. An artifact in another community is still cited through a
link-back copy in the run's own community, as Captured Publish sets out. Every artifact still
serves the run's own goal alone.
