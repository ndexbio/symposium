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
| `/symposium goal-chooser capture` | the skill, at the call site | validates the saved request; records that the call site was captured (`goal_chooser.<call site>.capture.json`: when, and the request captured); refreshes the roles of this machine's sessions; prints the run's folder, the request, the sessions eligible under `access`, each `user_provided` name checked (with the matching goals of each existing community it names), any problem found, and the path the response goes to. The agent then holds the dialog below, from what `capture` printed, and writes the response |
| `/symposium goal-chooser response` | the skill, wherever it needs what was captured | reads a response only where its call site was captured first, on the request as it stands: refuses one written without `capture`, one written before its capture, and one whose request changed since; validates the saved response against the response schema and prints it; prints `{"call_site": "<call site>", "status": "absent"}` where none is saved, and an error naming each fault where the saved file is invalid |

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
   there carrying `skill`, where the request names one, and every `goal_filter` property; the count is within what the request
   allows. State what is used. A name that matches nothing is reported with the list it was
   checked against; where more names are given than allowed, the user is asked which. Only what is
   still missing is asked below.
2. **The community.** Show the communities where this machine holds a session with the `access`
   asked, as `capture` printed them, under the request's `purpose`; the user chooses one, or names
   a community to be created where `new_community` allows. `preset_communities` are entered
   already; the user keeps or removes each. Sync each existing community chosen
   (`/symposium sync --user-context <user_context>`) before reading its goals.
3. **Goals.** Where `goals_per_community` is `"none"`, this step is skipped and no goal is asked.
   Otherwise, for each existing community chosen, list its goals carrying `skill`, where the
   request names one, and every `goal_filter` property (`/symposium goals --where skill=<skill>
   --where <k>=<v> … --user-context <user_context>`, with no `skill` clause where the request names
   none), each by its latest version, withdrawn goals not listed, by its artifact name with its
   `title` where it carries one, and its date, and the user chooses as many as
   `goals_per_community` allows. Where exactly one goal matches and the request wants exactly one,
   say it is the one used. Where the community holds no matching goal, say so and offer what
   `when_no_matching_goals` names.
4. **Another community**, where `communities` allows more than one, then steps 2 and 3 again.
5. **Write the response** as one JSON object satisfying the response schema to the path `capture`
   printed. Where the user stops, write `{"call_site": "<call site>", "status": "cancelled"}`.

## Request model

What the call site needs.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `call_site` | string | yes | the skill's name for this point, e.g. `interpret.analyses`; names the two files |
| `purpose` | string | yes | one line shown to the user, saying what is being captured |
| `skill` | string | no | the `skill` value of the goals listed; where it is absent, every `ResearchGoal` matching `goal_filter` is listed, of any skill |
| `goal_filter` | object of string → string | when `goals_per_community` is not `"none"` | further goal properties the goals listed must carry, named by the skill, e.g. `{"mode": "analyze"}`; `{}` where nothing beyond `skill`, or nothing at all, narrows the list |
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
| `communities[].user_context` | string | when `new` is false | the session this machine holds there, exactly as Symposium prints it |
| `communities[].goals_scope` | `"chosen"` \| `"every"` \| `"none"` | yes | the goals listed below; every matching goal; or no goals asked (always `none` for a community to be created) |
| `communities[].goals` | array of objects | yes (empty unless `goals_scope` is `chosen`) | each goal chosen, all existing |
| `communities[].goals[].name` | string | yes | the goal's artifact name |
| `communities[].goals[].title` | string | yes | the goal's `title` (an optional property of any artifact, [the canonical form](../toolchain/tools/CANONICAL.md)), or empty where it carries none |
| `communities[].goals[].created` | string | yes | its `created` |
| `communities[].goals[].current` | boolean | yes | false when superseded |

## Worked pairs

**Capturing the analyses an interpretation reads.** Request:

```json
{"call_site": "interpret.analyses", "purpose": "the analyses to interpret",
 "skill": "symposium-metabolomics", "goal_filter": {"mode": "analyze"}, "access": "read",
 "communities": "one_or_more", "new_community": false, "goals_per_community": "one_or_more",
 "when_no_matching_goals": "another community, or a new analyze run",
 "user_provided": {"communities": ["ibd_library"]}}
```

Response:

```json
{"call_site": "interpret.analyses", "status": "captured",
 "communities": [{"community": "ibd_library", "user_context": "ibd_library/qa_member",
   "new": false, "goals_scope": "chosen",
   "goals": [{"name": "qa_member_principal_ibd_surgery_metabolome_goal_v1",
     "title": "How surgery impacts the metabolome, initially and over time",
     "created": "2026-11-21T00:04:10Z", "current": true}]}]}
```

**Capturing the community an analysis publishes to, here one to be created.** Request:

```json
{"call_site": "analyze.output", "purpose": "the library community the analysis publishes to",
 "skill": "symposium-metabolomics", "access": "publish", "communities": "exactly_one",
 "new_community": true, "goals_per_community": "none"}
```

Response:

```json
{"call_site": "analyze.output", "status": "captured",
 "communities": [{"community": "ibd_library_2", "new": true, "goals_scope": "none", "goals": []}]}
```

**Capturing research goals of any skill, for asking the record.** Symposium's own call site,
`symposium.ask` ([`ASK_THE_RECORD.md`](ASK_THE_RECORD.md)), run with `--skill symposium`. The
request names no `skill`, so the goals listed are every `ResearchGoal` in the community, whichever
skill opened it; here the user chose two, opened by two skills, one without a `title`. Request:

```json
{"call_site": "symposium.ask", "purpose": "the research goals your question draws on",
 "goal_filter": {}, "access": "read", "communities": "one_or_more", "new_community": false,
 "goals_per_community": "one_or_more",
 "when_no_matching_goals": "another community, or say the record holds nothing on it",
 "user_provided": {}}
```

Response:

```json
{"call_site": "symposium.ask", "status": "captured",
 "communities": [{"community": "fxr_corpus", "user_context": "fxr_corpus/qa_member",
   "new": false, "goals_scope": "chosen",
   "goals": [{"name": "qa_member_principal_high_fat_bile_acid_fxr_goal_v1",
     "title": "High-fat diet, bile acids and colonic proliferation",
     "created": "2026-11-29T19:52:04Z", "current": true},
    {"name": "qa_member_principal_fxr_colon_evaluation_goal_v1", "title": "",
     "created": "2026-11-30T10:12:41Z", "current": true}]}]}
```
