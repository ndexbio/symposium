# The goal chooser

**The goal chooser is a chooser only.** In a dialog with the user it captures, for one call site
of a run ([`RUNS.md`](RUNS.md)) of a skill built on Symposium, or of Symposium itself asking the
record ([`ASK_THE_RECORD.md`](ASK_THE_RECORD.md)), the names of the communities and goals that
call site needs: each community marked existing or to be created, and each goal an existing one. Its one
output is the response file. Everything done with what it captures — creating and joining a
community, opening a goal, reading or publishing — is the calling skill's work, which the calling
skill states in its own prose around that call site.

## The commands

Each takes `--skill <skill> --call-site <call site>`, finds the run's folder through this agent
process's pointer (`run start` writes it), and stops where this process holds no run.

| Command | Who runs it | Does |
|---|---|---|
| `/symposium goal-chooser capture` | the skill, at the call site | validates the saved request; reads each data server this machine holds sessions on once (below), live communities only; records that the call site was captured (`goal_chooser.<call site>.capture.json`: when, the request captured, and the whole list of items); prints the run's folder, the request, the first page of items (`page`, see "Pages"), each `user_provided` name checked against the whole list, any problem found, and the path the response goes to. The agent then holds the dialog below and writes the response |
| `/symposium goal-chooser page --at <key>` | the agent, in the dialog | prints the page that begins at the item keyed `<key>`, cut from the capture record ("Pages"); refuses a key not in the list, and a call site not captured |
| `/symposium goal-chooser page --community <host>/<community> [--at <key>]` | the agent, in a `zero_or_more` dialog's step 3 | prints that community's goals, a page of its pairs cut from the capture record, from the first unless `--at` names one; where it holds no matching goal, an empty page whose `display` says so ("Pages"); refuses a community not captured, and a request whose `goals_per_community` is not `zero_or_more` |
| `/symposium goal-chooser response` | the skill, wherever it needs what was captured | reads a response only where its call site was captured first, on the request as it stands: refuses one written without `capture`, one written before its capture, and one whose request changed since; validates the saved response against the response schema and prints it; prints `{"call_site": "<call site>", "status": "absent"}` where none is saved, and an error naming each fault where the saved file is invalid |
| `/symposium goal-chooser graph [--call-site <c> …] [--type <type>]` | the skill, to read what its read call sites captured | the run's input set ([`GOAL_ISOLATION.md`](GOAL_ISOLATION.md), "The run's data"): reads each call site's response as `response` does, and refuses a call site whose request has `access: "publish"`; syncs each community captured, through its `user_context`; takes its goals — the chosen ones (`goals_scope: chosen`), the current goals carrying the request's `skill` and `goal_filter` (`every`), or the whole community (`none`) — and prints their graphs as one set, from `composite` in the graph module ([`GOAL_GRAPH.md`](GOAL_GRAPH.md), "A run's input set"). Several `--call-site` give one set, each community once. A community to be created holds nothing and adds nothing. What it prints is an index of the set, not its content, read as [`GOAL_GRAPH.md`](GOAL_GRAPH.md), "Reading the set", sets out. Each time it gives a set, it records that it ran, for each call site it read, in `goal_chooser.<call site>.graph.json`: when (`ran_ns`), the call sites read together, the `--type`, the parts and the names of the artifacts in the set. A refused `graph` records nothing |

### What `capture` reads: the data server, never a record copy

`capture` reads no session's copy of the record and runs no `sync`. It runs
`/symposium data eligible` once for each data server this machine holds community sessions on, all
at once, each with every such session there, the request's `access`, and, where the request asks
for goals, `--where skill=<skill>` where the request names one and `--where <k>=<v>` for each
`goal_filter` property. The data server answers in one call:

- each community where one of those sessions holds the `access` asked, once, with the session to
  use there: the community's own user where this machine holds one, a server-level session
  otherwise. `capture` gives it as the `user_context` `/symposium use` lists for that session;
- where the request asks for goals, each community's current goals carrying those properties:
  each goal by its latest version, withdrawn goals left out.

Only live communities are listed. A data server that does not answer, or answers as a different
server than the one its sessions were made on, is left out. One older than Data Server 0.2.2, or
one that refuses the call, is left out and named in `problems` as `<url>: <reason>`. A session
whose key can never be opened is left out too, and `problems` gives the message that says what to
do. A key the keychain refuses to unlock ends the capture: it exits 4 with `key_error`
`retry_unlock` and saves nothing, and the same command runs again once the user is ready to allow
access ([SKILL.md](../SKILL.md#a-key-that-cannot-be-opened)).

### Pages

`capture` makes one list of items, the same way for every call site, and the dialog sees it a page
at a time. Where `goals_per_community` is `zero_or_more`, it also makes a list of community items,
which the dialog sees first; each community's pairs are then paged with `page --community`.

- **Items.** Where the request asks for goals, one item per community and goal pair: its key
  `<host>/<community>/<goal>`, `host` (the host and port of its data server's URL), `community`,
  `user_context` (the session to use there), `goal`, `title` (empty where the goal carries none)
  and `created`. A community holding no matching goal gives no item. Where the request asks for
  none (`goals_per_community: "none"`), one item per live community: its key `<host>/<community>`,
  `host`, `community` and `user_context`. Where it asks `zero_or_more`, both: the pairs, and a
  community item per live community, a community holding no matching goal included. A community
  name means a different community on each data server: the same name on two hosts is two items.
- **Order.** Pairs whose goal carries a `title` first, then the rest; within each, newest `created`
  first, then by community, goal name and host. Communities by name, then host.
- **A page**: `items`, up to 10 items in order, each with the fields above; `display`, the same items
  as Markdown, one line each (`` - `<host>/<community>` — `<goal>`: <title> ``, or
  `` - `<host>/<community>` — `<goal>` `` where the goal carries no title, or
  `` - `<host>/<community>` `` for a community item); `next`, the key of the item that begins the following page, or null on the last;
  `prev`, the key of the item that begins the page before, or null on the first. `capture` prints
  the first page, of the community items where the request asks `zero_or_more`;
  `/symposium goal-chooser page --skill <skill> --call-site <call site> --at <key>` prints any
  other. `page --community <host>/<community>` prints the first page of one community's pairs, and
  `--at <key>` with it any other; where the community holds no matching goal, its page has no
  items, and its `display` says that no goal there carries what the request asks.
- **In the dialog.** Show a page's `display` word for word. Where the user asks for more, run `page
  --at <next>`, or `--at <prev>` to go back, and show that page the same way. The user chooses from
  any page shown, or names a community or goal not yet shown, which is checked against the whole
  list. Each item chosen is written into the response from its record in that page's `items`.

## The flow at a call site

1. The skill writes its request, one JSON object satisfying
   [`goal_chooser_request_schema.json`](goal_chooser_request_schema.json), to
   `<user home>/.symposium-<skill>/runs/<run>/goal_chooser.<call site>.request.json`.
2. The skill runs `/symposium goal-chooser capture --skill <skill> --call-site <call site>`. The
   agent holds the dialog and writes the response, one JSON object satisfying
   [`goal_chooser_response_schema.json`](goal_chooser_response_schema.json), to
   `runs/<run>/goal_chooser.<call site>.response.json`. That file is `capture`'s only result, and it
   is written after `capture` has run, never in its place: `response` reads only a response written
   after its call site's capture, on the request as it was captured. Where nothing is left to
   choose, the dialog says what is used and writes the response at once, after `capture`.
3. Wherever the skill needs a captured community, its user context or a goal — at that call site,
   at a later step, or on resuming — it runs `/symposium goal-chooser response --skill <skill>
   --call-site <call site>` and reads the fields the response schema defines. A saved response
   stands on resuming; a call site reached again because the user changes an answer overwrites
   its two files.

## The dialog

Held by the agent, from what `capture` printed.

1. **What the user's prompt already names (`user_provided`).** `capture` has checked each name
   against the request: the community has a session here with the `access` asked; a goal exists
   there carrying `skill`, where the request names one, and every `goal_filter` property; the
   count is within what the request allows. Names are matched ignoring case, on every data server.
   A community named is printed with its `user_context` and its goals. State what is used. A name
   that matches nothing is reported with the list it was checked against; where more names are
   given than allowed, the user is asked which.

   A name on more than one data server is a problem, `<name> is on more than one data server
   (<host A>, <host B>): ask the user which`, and its entry lists `candidates`: for a community,
   `{host, user_context}` with that host's `goals` where goals are asked; for a goal,
   `{host, user_context, key}`. Show each candidate as `` `<host>/<community>` ``, with its goals
   where goals are asked, and ask the user which one is meant. The one chosen gives that
   community's `user_context` and the goals offered in step 3; a goal the user named is the item
   keyed by its candidate's `key`. Where the user chooses none, drop the name and ask for it as
   for a name that matches nothing. Only what is still missing is asked below.
2. **The items.** Show the first page's `display` word for word, under the request's `purpose`,
   adding nothing that ranks, groups or suggests, and page on as the user asks ("Pages"). The user
   chooses items, or names a community to be created where `new_community` allows.
   `preset_communities` are entered already; the user keeps or removes each. Where
   `goals_per_community` is `zero_or_more`, the items are communities, and the user chooses
   communities here.
3. **Goals.** Where `goals_per_community` is `"none"`, this step is skipped and no goal is asked.
   Where it is `zero_or_more`, for each community chosen, run `page --community
   <host>/<community>` and show its `display` word for word, paging on as the user asks; the user
   chooses none, one or more of its goals, and a goal the prompt named is entered already. Where
   it holds no matching goal, the user may take it with none, or what `when_no_matching_goals`
   names. Otherwise the goals chosen are the pairs chosen, as many per community as
   `goals_per_community` allows. Where exactly one goal matches and the request wants exactly
   one, say it is the one used. Where no item matches, say so and offer what
   `when_no_matching_goals` names.
4. **Another community**, where `communities` allows more than one, then steps 2 and 3 again.
5. **Write the response** as one JSON object satisfying the response schema to the path `capture`
   printed, each chosen community's `user_context`, and each chosen goal's `name` (the item's
   `goal`), `title` and `created`, copied from the chosen items. In a `zero_or_more` dialog, a
   community with goals chosen has `goals_scope` `chosen`, and one with none, `every`. Where the
   user stops, write `{"call_site": "<call site>", "status": "cancelled"}`.

## Request model

What the call site needs.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `call_site` | string | yes | the skill's name for this point, e.g. `review.sources`; names the two files |
| `purpose` | string | yes | one line shown to the user, saying what is being captured |
| `skill` | string | no | the `skill` value of the goals listed; where it is absent, every `ResearchGoal` matching `goal_filter` is listed, of any skill |
| `goal_filter` | object of string → string | when `goals_per_community` is not `"none"` | further goal properties the goals listed must carry, named by the skill, e.g. `{"mode": "survey"}`; `{}` where nothing beyond `skill`, or nothing at all, narrows the list |
| `access` | `"read"` \| `"publish"` | yes | which sessions are offered for an existing community: any session there, or one holding `community-member` ([roles and access](../toolchain/data-server/RBAC.md#roles)) |
| `communities` | `"exactly_one"` \| `"zero_or_one"` \| `"one_or_more"` \| `"zero_or_more"` | yes | how many communities the dialog captures |
| `new_community` | boolean | yes | whether the user may name a community to be created |
| `goals_per_community` | `"none"` \| `"zero_or_one"` \| `"exactly_one"` \| `"one_or_more"` \| `"zero_or_more"` | yes | how many existing goals per community; `none` asks for none; in `zero_or_more`, zero means every goal that matches |
| `preset_communities` | array of strings | no (default `[]`) | communities already entered when the dialog opens; the user may keep or remove them |
| `when_no_matching_goals` | string | no (default `"another community"`) | what to offer where a community chosen holds no goal matching `skill` (where given) and `goal_filter` (used only when goals are asked) |
| `user_provided` | object: `communities` (array of strings), `goals` (array of {`community`, `goal`}), each optional | no (default `{}`) | what the user's prompt already names; checked first, and only what is missing is asked |

## Response model

What the dialog captured.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `call_site` | string | yes | as in the request |
| `status` | `"captured"` \| `"cancelled"` | yes | `cancelled` when the user stops; then only `call_site` and `status` are filled in |
| `communities` | array of objects | yes when `captured` (empty where zero is allowed and none was chosen) | each community captured, in the order chosen |
| `communities[].community` | string | yes | the community's name |
| `communities[].new` | boolean | yes | true when the community is to be created (the user named it) |
| `communities[].user_context` | string | when `new` is false | the session this machine holds there, exactly as Symposium prints it: `field_lab/qa_member`, or `127.0.0.1:8790/field_lab/qa_member` where this machine holds that name on two data servers |
| `communities[].goals_scope` | `"chosen"` \| `"every"` \| `"none"` | yes | the goals listed below; every matching goal; or no goals asked (always `none` for a community to be created) |
| `communities[].goals` | array of objects | yes (empty unless `goals_scope` is `chosen`) | each goal chosen, all existing |
| `communities[].goals[].name` | string | yes | the goal's artifact name |
| `communities[].goals[].title` | string | yes | the goal's `title` (an optional property of any artifact, [the canonical form](../toolchain/tools/CANONICAL.md)), or empty where it carries none |
| `communities[].goals[].created` | string | yes | its `created` |

## Worked pairs

**Capturing the goals a run reads, of one skill and one mode.** Request:

```json
{"call_site": "review.sources", "purpose": "the surveys to review",
 "skill": "example-skill", "goal_filter": {"mode": "survey"}, "access": "read",
 "communities": "one_or_more", "new_community": false, "goals_per_community": "one_or_more",
 "when_no_matching_goals": "another community, or a new survey run",
 "user_provided": {"communities": ["field_lab"]}}
```

Response:

```json
{"call_site": "review.sources", "status": "captured",
 "communities": [{"community": "field_lab", "user_context": "field_lab/qa_member",
   "new": false, "goals_scope": "chosen",
   "goals": [{"name": "qa_member_principal_soil_drought_survey_goal_v1",
     "title": "How drought shapes soil microbial communities, season by season",
     "created": "2026-11-21T00:04:10Z"}]}]}
```

**Capturing the community a run publishes to, here one to be created.** Request:

```json
{"call_site": "survey.output", "purpose": "the community the survey publishes to",
 "skill": "example-skill", "access": "publish", "communities": "exactly_one",
 "new_community": true, "goals_per_community": "none"}
```

Response:

```json
{"call_site": "survey.output", "status": "captured",
 "communities": [{"community": "field_lab_2", "new": true, "goals_scope": "none", "goals": []}]}
```

**Capturing research goals of any skill, for asking the record.** Symposium's own call site,
`symposium.ask` ([`ASK_THE_RECORD.md`](ASK_THE_RECORD.md)), run with `--skill symposium`. The
request names no `skill`, so the goals listed are every `ResearchGoal` in the community, whichever
skill opened it. Here the user chose two goals in `field_lab`, opened by two skills, one without a
`title`, and took `other_lab` with no goal. Request:

```json
{"call_site": "symposium.ask", "purpose": "the research goals your question draws on",
 "goal_filter": {}, "access": "read", "communities": "one_or_more", "new_community": false,
 "goals_per_community": "zero_or_more",
 "when_no_matching_goals": "take it whole, or another community",
 "user_provided": {}}
```

Response:

```json
{"call_site": "symposium.ask", "status": "captured",
 "communities": [{"community": "field_lab", "user_context": "field_lab/qa_member",
   "new": false, "goals_scope": "chosen",
   "goals": [{"name": "qa_member_principal_soil_drought_samples_goal_v1",
     "title": "Soil samples from the drought plots",
     "created": "2026-11-29T19:52:04Z"},
    {"name": "qa_member_principal_soil_drought_review_goal_v1", "title": "",
     "created": "2026-11-30T10:12:41Z"}]},
  {"community": "other_lab", "user_context": "other_lab/reader",
   "new": false, "goals_scope": "every", "goals": []}]}
```
