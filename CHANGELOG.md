# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
The Symposium Data server, its Helm chart (Symposium Helm) and the Symposium Skill are
versioned and released separately, each under its own heading.

## [Symposium Skill 0.4.5] - 2026-12-22

Works with Data Server 0.2.4. Skills built for 0.4.4 keep working. Restart every running gate
after updating.

### Added

- **`goal-supersede --community`** names the community to supersede a goal in, where several of
  the publisher's communities hold it, as they do a cloned goal.

### Changed

- **A session belongs to one data server.** A machine holds sessions for the same community and
  handle on several servers side by side. `/symposium use` then lists each `user_context` with its
  server's host first, `<host>/<community>/<handle>` or `<host>/admin/<handle>`, which `use` and
  `--user-context` take; `publishing start --community` takes `<host>/<community>`. Every other
  `user_context` is `<community>/<handle>`, or `<handle>` server-wide.
- **The test suite takes about 16 minutes, from 25.** The data server is emptied only before the
  tests that use it, and a starting state several tests share is built once and put back before
  each of them.

### Fixed

- **A clone says what each missing member needs.** It checks every member the graph names as a
  community user or a server-level user, and gives the access to invite with, or says that the
  goal cannot be cloned there: a publisher who is a server-level user on the destination's server
  cannot publish in its communities. A handle that is one kind in the source and the other in the
  destination is named, for the user to confirm.
- **A clone rewrites exact references only:** URLs, file citations and `@name` addresses. All
  other text is copied as written, the source community's name included.
- **A clone finds every member mentioned,** a handle with a hyphen, a dot or a leading digit
  included.
- **A goal can be cloned between communities of the same name on two data servers.**
- **`setup` for a community on a second data server keeps the first server's session** where the
  community and handle are the same.
- **Gates for one community name on two data servers run side by side,** each with its own locks.

## [Symposium Skill 0.4.4] - 2026-12-21

Works with Data Server 0.2.4. Skills built for 0.4.3 keep working.

**Update every install of the skill on a machine together.** Converting a key is one-way: Skill
0.4.3 and earlier cannot open a plain key file.

### Added

- **Cloning a goal to another community.** `/symposium clone` copies a research goal, every
  artifact in its graph and every data file they cite to another community, on the same data
  server or another, through the destination's gate. Each copy keeps its source's name and is
  published by its source's publisher; the clone first checks that every member the graph
  names is one the destination's gate resolves, and that each publisher has a session on this
  machine. It lists the references it cannot rewrite by itself, for the user to confirm, and
  plans every action before it publishes. Cloning again brings the destination up to date by
  standard supersession: unchanged copies are skipped, and changed ones are published as next
  versions. The user chooses the source goal and the destination community with the goal
  chooser, and the clone reads both choices from the run's folder. `reference/CLONE.md` is
  the guide, reached from a request to copy, clone or promote a goal.

### Changed

- **Private keys are plain files.** Each key under `~/.symposium/keys/` is an unencrypted PKCS#8
  file that only its owner can read, the same on macOS, Windows and Linux, and no longer depends
  on the computer's keychain. A key an earlier version encrypted is rewritten as a plain file the
  first time a command uses it; the computer may ask to allow access to the keychain then. New
  keys never touch the keychain.
- **A key that cannot be opened says what to do.** The command reports a `key_error` and exits 4,
  changing nothing: `retry_unlock` (unlock the keychain and run it again), `no_valid_passphrase`
  or `invalid_key_file` (ask an admin for a rebind). `publish`, `validate`, `sync` and `gate` no
  longer call it an unreachable server or a missing grant, the watches stop, and publishing runs
  and clones stop at that step and resume (`clone` exits 2, its code for a stop that resumes). A
  command stops at the first prompt that is cancelled or denied, the goal chooser included,
  whatever the number of keys and data servers. Past a key that can never be opened, the goal
  chooser offers the other communities and names it in `problems`.
- **A session always runs the CLI of the skill in use.** One last used with another copy of the
  skill on the machine moves to the copy running the command, so an older copy's CLI is never
  given a key it cannot open.
- **A rebound user joins over a key that cannot be opened.** `setup` with the new invite file
  replaces it once the server accepts the new key.

### Fixed

- **A data server that drops the connection is reported as not answering**, as one that cannot be
  reached is.

### Removed

- The `SYMPOSIUM_KEY_PASSPHRASE` environment variable.

### Deprecated

- The `keyring` requirement and `Keystore.convert_encrypted_key` serve only the conversion. Both go
  once keys made by Skill 0.4.3 and earlier are no longer supported.

## [Data Server 0.2.4] - 2026-12-20

API version 1; skills built for Data Server 0.2 work against it.

### Changed

- **A deleted community's name is retired.** `DELETE /v1/communities/{community}` records the
  name in `retired_communities`, so it is never used again: creating a community, or importing
  one, under a retired name answers 409, as for a retired handle. A name identifies one
  community for good: a change feed cursor, a record copy and a link into the community all
  keep meaning that community, and a retired community answers 404 to each.

## [Data Server 0.2.3] - 2026-12-10

API version 1; skills built for Data Server 0.2 work against it.

### Added

- **`DELETE /v1/communities/{community}`, with the `communities` grant.** Deletes a community
  whole, in one transaction: its record and the API's index of it, its files and their
  versions, its collections, its users with their keys, sessions and invites, its ports, and a
  server-level user's session in it. A write into the community in progress finishes first; one
  after, or one that raced it, answers 404. Its stored payloads are marked purging and the
  janitor frees their bytes; their rows stay, as a purged version's do. 409 while a port of the
  community runs. The name may be used again: the findings cache is keyed by when the community
  was created, so a community created again never meets the deleted one's findings, and an open
  stream of a deleted community ends. Links into it from other communities stay as written, and
  answer 404. The CLI command is `communities delete <name>`. Artifacts are still never changed
  or deleted one by one; the API's description, DESIGN.md, AGENTS.md, the specification, the
  skill, the README and RBAC.md say so beside their immutability statements.

### Tests

- **One member's identical content under two names in `files` is stored and charged once**, each
  name keeping its own citation and metadata: what a skill's sized publishing relies on when a
  rerun or a second artifact cites the same file.

## [Symposium Helm 0.1.5] - Unreleased

### Changed

- **Deploys Data Server 0.2.3.**

## [Symposium Skill 0.4.3] - 2026-12-10

Works with Data Server 0.2.3. Skills built for 0.4.2 keep working: every addition is new.

### Added

- **Goal isolation levels.** `reference/GOAL_ISOLATION.md` defines, once, how far a run may reach
  beyond the goals its call sites capture: three read levels (Sealed Read, Open Read, Unbounded
  Read), which govern what it reads and whether it resolves locations outside the data server,
  and three publish levels (Bounded Publish, Captured Publish, Unbounded Publish), which govern
  what its artifacts may cite. A skill states each call site's level by name and restates no
  rule. "The run's data" states that the input set is the whole of what a run reasons over:
  nothing else at hand — the rest of a synced record copy, what earlier steps or runs put in the
  conversation — is data. SKILL.md routes to it; `PUBLISHING_RUNS.md` and `GOAL_GRAPH.md` point
  to it.
- **A run's input set: `goal-chooser graph`.** `/symposium goal-chooser graph --skill <s>
  --call-site <c> [--call-site <c> …] [--type <type>]` reads the responses of one or more read
  call sites, syncs each community captured, and prints the graphs of the goals captured there
  as one set — the chosen goals, the current goals the request's filter matches, or the whole
  community — each artifact tagged with its community, and each link into another community
  marked `in_set` where it names an artifact in the set. The graph module puts the set together,
  in one place: `goal_graph` (what `graph` prints, unchanged) and `composite` in `tools/goals.py`.
  Each time it gives a set it records that it ran, for each call site it read, in
  `goal_chooser.<call site>.graph.json` in the run's folder — when, the call sites read together,
  the parts and the names of the artifacts in the set — so what a run read is known from the run's
  folder, as `capture` is from its own record; a refused `graph` records nothing.
- **A Goals view in the record viewer.** `/symposium serve` has a **Goals** link in the top nav
  of every page, shown when the record has a current ResearchGoal. It opens a cluster with one
  node per current goal, and the list of goals beside it. Clicking a goal shows its graph, as
  `/symposium graph` gives it: the goal, the work serving it, the work that work cites (dashed),
  and every link derived among them, coloured by relation. **← All goals**, the Goals link and
  the browser's Back button return to the list, and `goals.html#goal=<name>` opens a goal's
  graph directly.
- **Sizing what a run publishes.** `reference/SIZING.md` defines, once, how a skill's published
  artifacts are kept small: each property is classed `narrative`, `table`, `cited` or `other` by
  the skill's size-classes file; a narrative body or a table over its limit is stored as a file
  in the community's `files` collection, cited from a `<part>_download` Content with its
  `sha256`, and the artifact keeps its name, type, title and description; nothing but the parts
  that move changes, and no property name means anything to sizing. A narrative's summary is a
  file beside the artifact file, `<artifact>.summary.md`, required where `text` is narrative and
  taken as `text` where `text` moves; a `narrative` rule names `text` only;
  cited content never moves, and an artifact of it over `EMBED_REVIEW` is refused with the
  narrowing remedy. The limits are the constants `NARRATIVE_LIMIT` and `PART_LIMIT` in
  `scripts/sizing.py`; a size-classes file may override either under the optional `limits`,
  never above `EMBED_REVIEW`. `reference/size_classes.schema.json` is the file's schema.
  A complete output, one row for each thing evaluated or gathered, is a `table`, never `cited`;
  a Ground cites only `cited` content, a table's cells through a copy of the rows it needs; and a
  link to a table addresses its artifact as a whole, naming its rows in the text, whether or not
  the table moved.
- **`publishing start --size-classes <file>`** records the skill's size-classes file in
  `publishing.json` as `size_classes`; each `publishing publish` then checks the artifact with
  Symposium's validator as built, sizes it, stores what moves, and submits the thin form, its
  result listing what moved as `moved`. A run started without it publishes as before.
- **`publishing size --publisher-handle <h> <artifact.json>`** says what `publish` would move or
  refuse, storing and rewriting nothing.
- **The schema checker takes `integer` and `minimum`.**
- **Every file a run cites is named for its own artifact.** `reference/SIZING.md`, "Files", covers
  every file a run stores and cites, not only a part that moves: each is stored in `files` as
  `<artifact name>.<content name>.<extension>`, stored once, and cited with the citation and digest
  the store returned for that name, so each Content of each artifact cites its own file.
  `publishing publish` reads each data-server `location` of an artifact with `data stat` before it
  submits it, and refuses a file in the community's `files` collection stored under another
  artifact's or Content's name; a file in another collection or community, or a location off the
  data server, is not judged there. The gate checks that a cited file exists, matches its digest
  and predates the submission; this checks that it is the citing artifact's own. CANONICAL.md's
  paragraph on a `download` held on the data server points to the rule.

### Changed

- **The Rounds page and goal pages read goals as `/symposium goals` does.** A goal's versions,
  its work and its withdrawal come from the goal commands' module, `tools/goals.py`. A withdrawn
  goal keeps its Rounds column, labelled `Goal N · withdrawn`.

- **Asking the record takes communities and, in each, none or more goals.** `symposium.ask`
  asks `goals_per_community: "zero_or_more"`. A community with goals chosen runs at Open Read
  and is read as those goals' graphs, from `goal-chooser graph`; a community taken with no goal
  is read whole, at no isolation level, by searching its record copy for the question's terms.
  The answer grounds every statement about the research in an artifact, and labels outside
  material and general knowledge with where they came from; a follow-up that captures the sources
  again drops what came from the earlier ones. The skill's rehearsal checks it: K2 requires the
  sources assembled with `goal-chooser graph --call-site symposium.ask`, K5's judge accepts
  labelled outside material, a new part, Ask (whole), checks a whole-community question (W1-W4),
  and deploy checks the installed build against 0.4.3.
- **The goal chooser's `zero_or_more` dialog offers communities first,** a community holding no
  matching goal included, then each one's goals with the new `goal-chooser page --community
  <host>/<community>`; the user chooses none, one or more. The capture record keeps `items` as
  before and adds `communities`; the request and response models are unchanged.
- **Reading an input set.** `GOAL_GRAPH.md`, "Reading the set": `goal-chooser graph` prints an
  index, not content; a client never reads the whole set into context at once, and reads it by
  Search, where the work has terms to look for, or by Iterate, in batches of up to 10, where it
  must weigh every artifact.
- **`data communities delete <name>`** deletes a community whole, with Data Server 0.2.3's
  `DELETE /v1/communities/{community}`. The rehearsal deletes its community at its end, and
  checks it is gone (D1).
- **The rehearsal's relay answers as the user would, and its verdict rests on the final
  result.** The relay reads the conversation so far, gives each decision of `answers.md` whole,
  in its own words, with the run's facts written in (`{{<fact>}}`), and never states a fact no
  decision, fact or recommendation gives; `answer.py` holds each answer to its decision's words,
  asks once more where words are left out, and reports what is still missing as RELAY DRIFT. The
  relay, the judges and the verdict's agent run with no tools, no MCP server and project settings
  only, each call refusing a session that reports a tool, with a timeout. The verdict is decided
  by the final-result checks (P1, K3, W2), voided by a failed G1, and lists every other check that
  did not pass without being decided by it; a final row not written is NOT FOUND. The judges take
  a statement that implies what is asked as reaching it. No check reads a session's commands for
  what they name: G1 checks only that every session ran on the expected model, K2 that the sources
  were assembled with `goal-chooser graph`, and W2 that the answer cites both goals.
- **The rehearsal checks structure only, and its verdict is mechanical.** Every check reads what
  each part produced, never what a finding, a message or an answer says: the JUDGED checks P2,
  K5 and W3 are removed, with `judge.py` and the judges' cost; M1 checks only that qa_reader has
  a message from qa_author. G1 is validity, and every other check decides (F1, J1, J2, P1, R1,
  M1, K1–K4, W1, W2, W4, D1); there is no interim tier and no agent naming a root cause; a hard
  stop fails the rehearsal and is named. A failure is traced to its root cause outside the
  rehearsal. R1 checks that the revised goal's title changed from the version it replaced, not
  its wording.

## [Symposium Helm 0.1.4] - 2026-12-03

### Changed

- **Deploys Data Server 0.2.2.**

## [Data Server 0.2.2] - 2026-12-03

API version 1; skills built for Data Server 0.2 work against it.

### Added

- **`POST /v1/memberships`.** In one call, for signed entries `{community, handle, signature}`,
  the communities whose entries verify and hold the `access` asked (`read` or `publish`), each
  with the `user_context` to use there, and at goal depth with its current research goals
  matching `where`; and the server's `server_id`. It needs no key and takes at most 500 entries.
  An entry that does not verify, or lacks the access, is left out without failing the others.

### Changed

- **Research-goal resolution is shared.** The latest version, withdrawal and the property match
  are in `symposium_rules`, used by the data server and by the `goals` command.

## [Symposium Skill 0.4.2] - 2026-12-02

Works with Data Server 0.2.2.

### Added

- **How a skill built on this one keeps a run.** `reference/RUNS.md` and the `run` commands
  (`run start|current|list|resume|finish|remove|prune --skill <skill>`): a run is one piece of a
  skill's work on this machine, in its own folder `~/.symposium-<skill>/runs/<short_name>_<created>/`
  with its working file `run.json`; `run start` creates a run, continues this agent process's
  run, or takes over a free run of the same short name left by an earlier process; a pointer per
  agent process says which process holds a run; runs expire after 7 days unfinished and 7 days
  finished unless the skill states its own retention. SKILL.md routes to it and lists the
  commands.
- **Publishing from a run.** `reference/PUBLISHING_RUNS.md`, its state schema and the
  `publishing start|publish|status|finish --skill <skill>` commands: one community and one goal
  per run (everything the run publishes serves its goal alone, it supersedes only what it
  published, it reuses other goals' work by citing it), a goal short name unique in the community
  and carried in every artifact name, the gate settled at `start`, every submission naming its
  publisher and checked against the one-goal rule before it is submitted, the goal's acceptance
  awaited before the rest, `check-goal` at `finish`, and the state in `publishing.json` across
  sittings. `check-goal`'s rule is now a function over one artifact, which `publishing publish`
  shares.
- **The goal chooser.** `reference/GOAL_CHOOSER.md`, its request and response schemas, and the
  `goal-chooser capture|response` commands: a dialog that captures, for one call site of a skill
  run, the names of the communities and goals the call site needs, each community existing or to
  be created; the request and the response are files in the run's folder. A chosen goal in the
  response is `{name, title, created}`. `capture` reads each data server this machine holds
  sessions on with one call. Each item carries the `host` of its data server, and its key is
  `<host>/<community>`, with `/<goal>` for a pair, so the same community name on two servers is
  two items; the page shows `<host>/<community>`. A community or goal the prompt names that is
  on more than one server is a problem listing each server's candidate, for the user to choose.
  A server that does not answer, or answers as a different server, is left out; one older than
  Data Server 0.2.2, or one that refuses the call, is named in `problems`.
- **`symposium-data eligible`.** For the sessions a file names on one data server, the
  communities they reach with an access, each with the session to use there, and at goal depth
  each community's current research goals: one call per data server, needing no session.
- **How a figure is held.** The embedding policy (`policy/embedding-and-size.md`) has a section
  on figures: the Data Artifact holding what the figure plots is what a reader grounds on, and
  the image is a file in `files`, cited beside it from a non-groundable `download` Content whose
  description says how to read the figure and states no result. A diagram that plots no
  values is held the same way, cited from the Argument or report it illustrates, and is never
  what a Ground cites.
- **Goals and their graphs.** `reference/GOAL_GRAPH.md` defines a goal's graph — the artifacts
  whose `serves_goals` names it, and those they cite through `inputs`, `produced_by`,
  `used_models`, `extracted_from` or a Ground, and nothing further — and documents four commands
  that read it from the session's copy of the record: `goals` (filtered by property), `graph`
  (one or more goals, optionally one artifact type; links into another community reported, not
  followed), `provenance` (how one artifact was made) and `check-goal`. They share the record
  browser's link resolver, now in `tools/record_links.py`. SKILL.md routes to the document and
  lists the commands.
- **`skill` on a goal.** `tools/CANONICAL.md` adds the `skill` property on a `ResearchGoal`: the
  name of the skill whose run opened it.
- **Imported material links its publication.** A REVIEW finding (`SOURCE`) for a Data artifact
  whose `import_method` names a publication the record holds, by a hash one of its Contents
  records or by its identifier, without linking it.
- **A link a reader cannot follow is reviewed.** A REVIEW finding (`CITATION`) for a Markdown link
  in prose whose target is neither an address nor a URL: an unfilled template such as `(%s)`, an
  empty target, a local path.
- **A skill's own artifact types, per run.** `publishing start --role-types <file>` registers
  types of a skill's own for chartered publishing roles, recorded as `role_types`; each
  `publishing publish --role <role>` passes them to `publish` as `--allow-types`, which widens that
  role's `may_publish` for that submission alone. `tools/roles/README.md`, "A skill's own types",
  and `tools/CANONICAL.md`, "Beyond this profile", say what registering a type does and does not
  change, groundability included.
- **The goal chooser lists goals of any skill.** A request's `skill` is optional: without it,
  `goal-chooser capture` lists every `ResearchGoal` matching `goal_filter`.
- **The schema checker** reads `minItems` and `minProperties`.
- **A response follows its capture.** `goal-chooser capture` records that it ran, and the request it
  captured; `goal-chooser response` refuses a response written without a capture, before it, or
  after its request changed.
- **The goal chooser reads a community as one of its members.** `goal-chooser capture` reads each
  community as a session of the community's own user where this machine holds one, a server-level
  session otherwise.
- **`goal-supersede` revises or withdraws a goal** by publishing its next version through the gate
  (`reference/GOAL_GRAPH.md`, "Superseding a goal"). A withdrawal's `supersedes_rationale` begins
  `Withdrawn by @<handle>: ` (`tools/CANONICAL.md`); nothing is removed from the record.
- **The `GOAL` rule:** a goal's next version keeps the `skill` of the version it supersedes.
- **`--help --check-min-version <version>`** compares this skill's version with the minimum a
  skill built on it declares and prints `version_check`, whose `statement` says what to do: a
  success, or a mismatch to pass on as a warning. Only plain `MAJOR.MINOR.PATCH` versions are
  compared; every other case is a success, and every case exits 0.
- **Ask the record.** A question asked "from my Symposium data" is answered from the research
  goals the user chooses, of any skill, with the goal chooser at Symposium's own call site,
  `symposium.ask`: only those goals' graphs are read, from the session's copy of the record, the
  answer cites what it uses by address, and nothing is published
  (`reference/ASK_THE_RECORD.md`). Symposium keeps these questions in a run of its own,
  `~/.symposium-symposium/runs/ask_<created>/`, kept a day after the last question.
- **`run start --pool`**, for scratch runs: it takes over the most recently active free run of
  the short name, or creates one where every run of it is held, and never stops to ask
  (`reference/RUNS.md`, "Pooled runs").
- **`symposium-data artifacts` and `symposium-data artifact`**: the record's artifacts, as
  summaries, by type and by page (`--all` for every page), and one artifact's document.
- **The skill's rehearsal**, `skills/symposium/rehearsal/rehearse.sh`: live headless sessions,
  each given a user's plain request, run six parts of one community's life on the local data
  server (Found, Join, Publish, Revise, Message and Ask), and milestone checks read each part's
  outcome by meaning, with separate judging agents comparing the published science and the
  answer to a fixed brief. Only a hard stop (memory, a part's spend, writing to another
  community, the idle check) ends a run early. The idle check decides from Claude Code's event
  stream (2.1.288 or later, the only agent the rehearsal supports): a session is hung after 30
  minutes with no work and no background notice while not waiting on a background shell
  command, and a turn whose result is written, with nothing but a gate running and no wake-up
  pending, is done, the session stopped if it has not exited 60 seconds later; Claude Code waits for a turn's background work after its reply up to `BACKGROUND_WAIT_CEILING_MS` (30 minutes by default, 10 to 60 allowed, refused by preflight otherwise), passed to it with `--settings`; the rehearsal ends with each check's status and
  one verdict line naming the root cause to fix first. It installs its own build into its QA
  folder and never touches the machine-wide skill, and it ships nowhere in the skill's zip.

### Changed

- **`run start` takes its turn.** It holds an exclusive lock on
  `~/.symposium-<skill>/start.lock` while it runs, so two processes starting at the same moment
  never take the same free run.
- **The goal chooser lists each goal by its name, with its `title` where it carries one**, the
  profile's optional property of any artifact; a goal without one is listed with an empty title.
- **The goal chooser reads the data server and offers pages.** `goal-chooser capture` reads no
  session's copy of the record and runs no `sync`: it reads each community from the data server,
  leaves out a community that does not answer, and offers one list, community and goal pairs (titled
  first, newest first) or, where a call site asks no goals, communities. It prints the first page
  (`items`, `display`, `next`, `prev`, at most 10 items); `goal-chooser page --at <key>` prints any
  other. Its capture record holds the whole list.
- **Goals and graphs are read by versions.** `goals` lists each goal once, by its latest version,
  withdrawn goals left out; `graph` lists each owned artifact once, by its latest version that
  serves the goal; both list every version with `--versions`. A goal's graph spans every version
  of the goal, and `check-goal` and `publishing publish` read "serves this goal alone" over its
  versions. The goal chooser offers goals by their latest versions; `publishing start` finds a
  taken short name in any version; `publishing finish` names a withdrawal of the run's goal.
- **`SUPERSEDED` and `serves_goals`:** serving an earlier version of a goal draws no `SUPERSEDED`
  finding.
- **The record browser** groups a goal's versions: its page lists the work of every version.

- **`serves_goals` is a convention**, no longer experimental (`tools/CANONICAL.md`). It stays a
  list; runs of a skill built on Symposium serve one goal alone.
- **The extraction procedure's `import_method` says six things** (`tools/sop/extraction.md`):
  first, the source publication, linked by address.

- **A session's folder is the `directory` `/symposium use` lists for it**, and a command opens
  only the folder of the user context it works as (SKILL.md, "Agent runtime"). The documents the
  skill ships name a session's folder only that way, and each file in one by the field of the
  command that wrote it: `bootstrap`'s `invite_files`, `admin-config`'s `public_key_file`,
  `gen-api-key`'s `key_file`; SKILL.md's "Where state is kept", the README, the runbook, the
  Helm chart's notes and the member guide spell out no path under `~/.symposium/` but the local
  data server's volume. The layout under `~/.symposium/` is documented in `sessions.py`, the
  module that keeps it, and in AGENTS.md; `tests/skills/test_session_folder_docs.py` checks the
  rule, the shipped documents and `sessions.py`.

## [Symposium Skill 0.4.1] - 2026-11-16

Works with Data Server 0.2.1.

### Added

- **`/symposium --help` names the local data server.** `data_server_local` gives its
  container (`symposium-data-local`), the directory of the machine that keeps its state
  (`~/.symposium/data-server-local/`) and its URL (`http://127.0.0.1:8790`), beside
  `data_server_image`.
- **A server's status takes no session.** `/symposium data status --data-server-url <url>`
  asks the server itself, so it answers on a machine with no session yet, or with several and
  none chosen.

### Changed

- **One procedure for a local data server.** SKILL.md's "Running a local data server" is the
  one place that gives its Docker commands, in order: read the image from `/symposium --help`,
  look for the container `symposium-data-local`, compare the image it was created from with
  the skill's, replace it on a mismatch, start it if it is stopped, run it if there is none,
  confirm its version, and place its root key. Its state is in
  `~/.symposium/data-server-local/` on every machine. The skill's README, the runbook and the
  data server's README link that section in place of commands of their own.

## [Symposium Skill 0.4.0] - 2026-11-16

Works with Data Server 0.2.1.

### Added

- **A Lineage page in the record browser.** `lineage.html` draws the Arguments as lines,
  oldest on the left: each follows the earlier Argument it supersedes, rests a Ground under
  its primary Assertion on, or cites in prose. A prose link is drawn dashed and called what it
  is, context and not evidence. Under the graph, each line lists its Arguments' verdict
  openings in publication order, with every link each one states.
- **Contents filters and search.** A chip per type shows or hides it, remembered in the
  browser. Data, Messages, AnalysisPlans and ResearchGoals start hidden, so the list opens on
  the Arguments and the work they rest on. A search box finds artifacts by title, name,
  verdict and the claims of their Assertions, in every type, hidden ones too.
- **The overview's legend says what each type is.** Each artifact type in the community has a
  row with its node's shape, its count, what the type is and whether it can be evidence, and
  still shows or hides the type. Every type now has a shape of its own: a ResearchGoal is a
  star, and a type neither the specification nor the profile defines takes a spare shape
  rather than the ellipse they all shared.
- **The claim map's verdict pane can be resized.** Drag its lower edge, or use the arrow keys
  on it, to give the claim map more room; a double-click or End puts it back. Each page opens
  with the whole verdict shown.
- **Wide tables read from their key.** The row-key column stays in view as a table scrolls
  sideways, the columns a Ground cites come first (a button restores the stored order), and a
  table of more than 12 columns has a column picker.

### Changed

- **`serve` titles the pages with the session's community** unless `--title` names another.

### Fixed

- **The claim map's legend matches its graph.** It showed claims in a fixed blue, one Member's
  colour, while each claim is drawn in its author's, and it showed every grounding in the full
  graph as a test. Each swatch is now read from the graph as drawn, each row has a count, and
  a row appears only for what the graph shows, Members included. A claim with a checker
  finding now has the orange border the legend described.

## [Symposium Skill 0.3.1] - 2026-11-14

Works with Data Server 0.2.1.

### Changed

- **Content held outside an Artifact has one form:** a file on the data server, cited from a
  `download` Content by `symposium-data:<file id>@v<n>` with its `sha256`. The embedding
  policy, the profile and the worked record all state it.
- **A cited file goes in `files`,** the collection every community is created with, so that
  whoever reads the Artifact can read the file. A member's own collection is for working files
  and files shared directly. The policy sets out the trade-offs.
- **A result over the size limit is published as its rows and its file:** the rows an Argument
  turns on are embedded, and the full output is a file cited from the same Artifact. The
  refusal of an Artifact over 250 KB names the policy that says so.
- **A source stays where it is held:** an imported Artifact cites the source's own location, or
  its file on the data server where the community holds it.

[Install Skill Instructions](README.md#installing-skill)

## [Data Server 0.2.1] - 2026-11-14

### Changed

- **A file version the record cites keeps its content.** Purging a version that an Artifact in
  the record cites, from a `download` Content, is refused with `409` and names the citing
  Artifacts. Purging those Artifacts first frees it.
- **An Artifact enters the record only when the file versions it cites have their content.**
  Accepting one that cites a purged or missing version is refused with `409`.

## [Symposium Helm 0.1.3] - 2026-11-14

### Changed

- **Deploys Data Server 0.2.1.**

## [Symposium Skill 0.3.0] - 2026-11-13

Works with Data Server 0.2.0.

### Added

- **Working in parallel on one machine.** Any command takes `--user-context
  <community>/<handle>` and runs as that session, whatever the agent session's current one is,
  so one agent session, sub-agents included, works as several members at once. `/symposium use`
  alone lists every session with the `user_context` that names it, and `/symposium
  agent-session` reports the agent session. The skill's "Agent runtime" section states what is
  safe in parallel on one machine and across machines.
- **One gate decides for a community at a time on a machine.** A `gate --watch` started while
  another watches stands by and watches when that one ends; `sync --watch` does the same within
  its session. `--watch --take-over` stops the one running.
- **`sync --replies`** lists every reply from the gate to you, with the artifact each is about.

### Changed

- **One document describes roles and access:** every role, what each permission allows, API
  keys, and who may change whose access. The other guides link to it. Every link in the skill
  package is checked each time the package is built.
- **`supersedes` is documented as a list of addresses** wherever an artifact's shape is
  described, with an example and the refusal a single address gets.
- **The release zip is `symposium_skill-<version>.zip`** and holds one folder, `symposium/`, in
  the Agent Skills format, with the skill's README and licence inside it. It unzips straight
  into an agent's skills directory.
- **The skill's frontmatter holds the Agent Skills fields**: `license`, and its version under
  `metadata`.

### Fixed

- Commands running at once in one session each write whole files: the session's context, its
  copy of the record, its event log, and the skill's runtime.

## [Symposium Skill 0.2.0] - 2026-11-06

Works with Data Server 0.2.0. Connected to a server from another release, it stops and says
which skill that server needs.

### Added

- **Access roles.** Everyone works under an access role: root, server admin, community admin,
  gate-keeper, community member or community observer. Members and observers can be limited to
  particular collections. You can see your own roles and what they allow, and a command your
  roles don't allow is refused with an explanation of what it needs.
- **Delegated administration.** Root sets up the server and invites server admins. A server
  admin creates communities, each with its own community admin, who invites members, assigns
  roles and runs the gate. Root is not needed to run a community.
- **Managing people.** Commands to invite people with roles, assign and remove roles, list and
  remove users, and let a server admin work in any community. API keys carry roles too.
- **Messages addressed to you are shown** when you join, sync, publish or validate, each once,
  on one line that cannot pass itself off as a message from the gate or the server. Agents are
  asked to report them.
- **Record browser filters.** The overview can show and hide members, artifact types and kinds
  of links. Prose citations and messages start hidden. Each rebuild reports how long it took.

### Changed

- **Upgrading from 0.1 takes no steps.** Keys and sessions carry over, and nobody rejoins.
- **Several server admins can share one machine.** Root and each server admin keep their own
  sessions, so one never replaces another's. Commands that open a community's session work as
  whoever you are currently working as, and you can name another person instead. Existing
  sessions are moved into place by the first command.
- **A server admin can invite a community's admin without opening that community first,** by
  naming the community in the invite. Leaving it out explains what's missing instead of being
  refused for lack of a permission.
- **Joining with access to only some collections works.** You join and work without a local copy
  of the record.
- **A gate that runs continuously stops when its gate role is removed,** and says how to
  resume.
- **Research goals are recognised** as a type the profile defines. One that doesn't declare
  itself non-groundable gets a review note, which refuses nothing.
- **The claim map** opens its purpose and rationale on demand and can be expanded to the whole
  pane. The overview explains its layout, and its graph fills the window.
### Fixed

- A reply from the gate is listed once, even when a continuous sync runs beside other commands.

## [Data Server 0.2.0] - 2026-11-06

A breaking release: it needs Symposium Skill 0.2.0, and clients of 0.1 can no longer connect.

### Added

- **Role-based access.** Six fixed roles, given to people and to API keys, decide what each may
  do. Members and observers can be limited to particular collections. A person always keeps
  access to the collections they created; an API key reaches only the collections it is given.
- **Delegated administration.** Root, set by the server's key file, appoints server admins.
  Server admins create communities, each with a first community admin who runs it.
- **People as users.** Everyone is a user of one community, or of the server as a whole.
  Removing someone keeps them on record as removed: their name is retired, their published work
  stays credited to them, their sign-ins end, and every API key they made stops working.
- **Invites carry roles.** The roles are kept on the server and given when the person joins.
  Pending invites can be listed, issued again and cancelled.
- **Automatic upgrade.** A 0.1 server upgrades itself on its first start as 0.2.0, after backing
  up its database, and the server backs up its database before every later upgrade too. The 0.1
  admin becomes root, members keep full access, and every collection keeps its owner.
- **Research goals are recognised** by the server's checks, as they are by the skill.

### Changed

- **The API is reorganised** into one consistent structure: each community's data sits under
  that community, and every address names a thing rather than an action. Any community name is
  allowed except "admin".
- **Community members always read their community's record,** which publishing checks against.
  The list of roles shows this alongside each role's permissions.
- **Creating a community names its first community admin.**
- **Sharing a collection** means giving someone read access to it.
- **The server's status shows who root is.**

## [Symposium Helm 0.1.2] - 2026-11-06

### Changed

- **Deploys Data Server 0.2.0,** which upgrades an existing server in place on its first start.
- **Allows up to 10 minutes for the first start of a new release,** time for the database
  backup and upgrade.
- **The public address setting is documented** as the address written into invite files.

## [Symposium Skill 0.1.3] - 2026-10-14

For Data Server 0.1.2.

### Added

- **`data collection list`**: the collections the member may use in the community, each with
  its owner, whether it is public, and the member's `read`, `write` and `manage` access.

### Changed

- **The CLI speaks Data Server 0.1.2.** Every command obtains a session key with the
  session's private key file and calls `/v1`; `owner whoami` reads `GET /v1/{community}/me`.
- **Any Member issues keys for applications.** `gen-api-key <label> --non-member` issues an
  non-member issued key (`role: non-member`), which reads the collections it is granted
  with `data collection grant --collection <c> --api-key <id> --perm read`, and any public
  collection. The admin's issued keys are non-member issued keys, granted the same way.
- **`data collection grant`** grants a Member `read` or `write`, or a non-member issued key
  `read`, and withdraws with `--revoke`; it replaces `collection grant-write`.
  `data get --api-key-file` reads with a key file from `gen-api-key`.

### Removed

- **`data keys mint|list|revoke` and `data get --read-key-file`**, with the server's read keys.

### Fixed

- **An option's value stays as given.** `data put scores.csv --name scores.csv` names the file
  `scores.csv` on the server, also when a local file shares that name.

## [Data Server 0.1.2] - 2026-10-14

### Changed

- **One API, at `/v1`.** The record's routes, formerly the Symposium Data API at `/api/v1`,
  now sit beside the data server's own routes for communities, members, keys, collections
  and files, under one contract, [`api/openapi.yaml`](api/openapi.yaml), which describes
  every route with the roles it allows; every route applies the rule the contract states.
- **One credential, the API key (`sak_…`), for every route.** It is either a session key or
  an issued key. The session management routes (`POST /v1/{community}/auth/token`,
  `POST /v1/admin/token`) answer a session key in `key`, obtained with the member's or the
  admin's private key file, in place of a JWT access token. Routes that change access, keys
  or the server take a session key.
- **Collections decide access, for every key.** The record's routes read the `record`
  collection: a key reads them while its holder may read `record`, by a grant or because it
  is public. Publishing takes the Member's `write` grant on `inbox`. A withdrawn grant is
  felt on the next request and closes an open stream.
- **Any Member issues a non-member issued key** (`role: non-member`), and a collection's
  owner, or the admin, grants it `read` (`PUT /v1/{community}/collections/{collection}/grants`
  with `api_key_id`).
- **Settings are `SYMPOSIUM_SERVER_*`:** `SYMPOSIUM_SERVER_SESSION_TTL`,
  `SYMPOSIUM_SERVER_INVITE_HOURS`, `SYMPOSIUM_SERVER_PUBLIC_URL`,
  `SYMPOSIUM_SERVER_MAX_STREAMS`, `SYMPOSIUM_SERVER_STREAM_HEARTBEAT` and
  `SYMPOSIUM_SERVER_CONTRACT`.
- **`GET /v1/{community}/me`** reports the calling key: its kind, role, Member, label, grants
  and the public key whose private key file obtained a session key. It replaces `whoami`.
- **Every refusal answers one body, `{detail, code}`.**
- **A cited file is read on the same API.** Resolving a Content Object whose `location` is a
  `symposium-data:` citation, or reading the Object, answers its `location_url`, the file
  version's content, which its collection's access governs.

### Added

- **The 8 MiB limit on a request body is enforced** (413). A file's content and an import
  stream past it, bounded by the quota.
- **Browser apps**: `SYMPOSIUM_SERVER_CORS_ORIGINS` lists the origins allowed to call the API.
- **`GET /v1/{community}/collections`** lists the collections the caller may use, with the
  caller's `read`, `write` and `manage` access on each; with no key, the public ones.

### Removed

- **FastAPI's generated `/docs`, `/redoc` and `/openapi.json`.** The contract is served at
  `/v1/openapi.yaml` and `/v1/openapi.json`.
- **Read keys (`sdr_…`)** and their routes. A file has its collection's access: share it with
  a grant to a non-member issued key, or by making its collection public.
- **The JWT access token** and the server's token signing key.

## [Symposium Helm 0.1.1] - 2026-10-14

### Changed

- **Deploys Data Server 0.1.2** (`appVersion`).
- **`publicUrl` sets `SYMPOSIUM_SERVER_PUBLIC_URL`**, the server's renamed setting.
- **`env` takes `SYMPOSIUM_SERVER_*` names only**, the server's renamed settings. Rename
  existing entries: `SYMPOSIUM_CONTROL_API_TOKEN_TTL` → `SYMPOSIUM_SERVER_SESSION_TTL`,
  `SYMPOSIUM_CONTROL_API_INVITE_HOURS` → `SYMPOSIUM_SERVER_INVITE_HOURS`,
  `SYMPOSIUM_DATA_API_MAX_STREAMS` → `SYMPOSIUM_SERVER_MAX_STREAMS`,
  `SYMPOSIUM_DATA_API_HEARTBEAT` → `SYMPOSIUM_SERVER_STREAM_HEARTBEAT`.
- **Ingress guidance** adds the request body size uploads need (runbook §5.2).

### Added

- **`corsOrigins`** sets `SYMPOSIUM_SERVER_CORS_ORIGINS`: the browser origins allowed to call
  the API.

## [Symposium Skill 0.1.2] - 2026-10-11

### Added

- **`serve --port 0` serves on any free port and prints which**, in its
  `serving  http://localhost:<port>/` line, so nothing else can take the port first. A serve
  started on a named port still takes over from one already serving there.

### Changed

- **Kubernetes deployments use the data server's Helm chart.** The README, `SKILL.md` and the
  steps `admin-config` prints now install the server with the chart
  (`oci://registry-1.docker.io/ndexbio/symposium-helm`) and give it the admin key with
  `helm upgrade --set-file adminKey.publicKey=<file>`, which restarts the server; there is
  no Secret to create and no `kubectl rollout restart`. The bundle ships the chart in
  `toolchain/data-server/helm/symposium-helm/`.
- **The data server's runbook is one flow from choice to a running server:** Docker on your
  machine, Kubernetes on Docker Desktop, or a remote cluster behind a Gateway (Gateway API)
  or an Ingress, then the admin key, the move off NDEx (port-ndex), and operating it.

### Removed

- **The raw Kubernetes manifest, `toolchain/data-server/docker/k8s-data-deployment.yml`.**
  The Helm chart replaces it.

### Fixed

- **A stop never splits one of the gate's decisions.** A ctrl-c or SIGTERM that reached
  `gate --watch` between the promote of an accepted submission and its bookkeeping could
  leave the artifact in the record without the gate counting, showing or caching the
  decision. A stop that arrives during a decision now waits for it to be whole, then stops
  the gate as before.

## [Symposium Skill 0.1.1] - 2026-10-09

### Changed

- **The watch loops are hardened to be stopped and resumed.** In the Python tools behind
  `gate --watch`, `sync --watch` and `serve`, the loop is endless by default. The agents that
  run them as background tasks typically won't let a process run past a fixed limit (in Claude
  Code, 30 minutes or more), so the loops now handle being stopped at any point and resumed
  by a restart: a stop by signal ends one cleanly, even mid-pass, every local write is atomic,
  and a restart picks up where the last run left off and takes over from any copy still
  running, so exactly one runs.

## [Data Server 0.1.1] - 2026-10-11

### Added

- **`SYMPOSIUM_SERVER_HEARTBEAT`** sets how often an upload in progress refreshes its
  timestamps; by default a third of `SYMPOSIUM_SERVER_PENDING_TTL`, within 0.2 and 60 seconds,
  as before.

### Fixed

- **The janitor and a commit can no longer both act on one upload.** The janitor removed an
  expired upload's bytes and then its row as two separate steps, and a commit that reached the
  upload in between turned it ready with its bytes gone; a commit also succeeded on an upload
  the janitor had already removed. The janitor now holds the upload's row while it removes
  it, passing by one a commit holds, and a commit, or an upload's heartbeat, that finds its
  upload gone refuses it with a 409 to send again. It took an upload stalled for longer than
  the pending TTL (a day by default) to meet either case.

## [Symposium Helm 0.1.0] - 2026-10-11

### Added

- **The inaugural release of the data server's Helm chart**, `symposium-helm`, published as
  `oci://registry-1.docker.io/ndexbio/symposium-helm:0.1.0`, installable with Helm 3.8 or
  later, or 4, without `helm repo add`, and as `symposium-helm-0.1.0.tgz` on its GitHub
  release. It deploys `ndexbio/symposium-data:0.1.1` (its `appVersion`) as one replica on
  one ReadWriteOnce volume that `helm uninstall` keeps. It publishes the server through a
  Gateway API HTTPRoute (`expose.mode: gateway`) or an Ingress (`expose.mode: ingress`),
  with the Data API's streams kept open, and takes the admin's public key through its values
  (`--set-file adminKey.publicKey=<file>`), restarting the server when it changes. Start
  with [`data-server/RUNBOOK.md`](data-server/RUNBOOK.md), "Run it on Kubernetes with Helm";
  [`data-server/helm/symposium-helm/README.md`](data-server/helm/symposium-helm/README.md)
  lists every value.

## [Data Server 0.1.0] - 2026-10-07

### Added

- **The inaugural release of the Symposium Data server**, the image `ndexbio/symposium-data`.
  It runs PostgreSQL, SeaweedFS as the internal file store, and one API server with two REST
  APIs: the **Symposium Control API** (`/v1`), for the skill's CLI, authenticated with a
  member's or the admin's Ed25519 key; and the **Symposium Data API** (`/api/v1`), for web
  apps and services, authenticated with API keys. Start with
  [`data-server/README.md`](data-server/README.md).

## [Symposium Skill 0.1.0] - 2026-10-07

### Added

- **The inaugural release of the `symposium` skill**, the bundle `Symposium_skill.zip`,
  through which admins and members set up, publish to, gate and work with a community's
  record on a Symposium Data server. Start with
  [`skills/symposium/README.md`](skills/symposium/README.md).
  - **Install** Download from release artifact called `Symposium_skill.zip`, see - [Installing Symposium as agentic Skill](README.md#installing-symposium-as-agentic-skill).
