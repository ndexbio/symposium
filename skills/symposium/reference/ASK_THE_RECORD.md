# Asking the record

A question about a topic, a finding or a verdict, asked "from my Symposium data", is answered
from the record: the user chooses the research goals that are the data source, with the
[goal chooser](GOAL_CHOOSER.md); the agent reads only those goals' graphs
([`GOAL_GRAPH.md`](GOAL_GRAPH.md)), from the session's copy of the record; the answer cites what
it uses by address. Asking the record publishes nothing.

## The run

Each question is kept in a run of Symposium's own ([`RUNS.md`](RUNS.md)), under the skill name
`symposium`: `~/.symposium-symposium/runs/ask_<created>/`, its pointers in
`~/.symposium-symposium/current/`. It is a pooled run ([`RUNS.md`](RUNS.md), "Pooled runs"): one
per agent process, reused for every question, kept a day after the last one.

- Every question starts with
  `/symposium run start --skill symposium --short-name ask --pool --retain-unfinished 1`.
- `run.json` holds, beside its base fields, `status` — `asking` while a question is open,
  `answered` once its answer is given — and `question`, the text of the question being answered.
  The run is never finished.
- Each question overwrites the call site's files, so the run keeps the last question and its
  sources.

## The call site `symposium.ask`

Its request, written to the run's folder as `goal_chooser.symposium.ask.request.json`, with
`user_provided` holding the communities and goals the question names:

```json
{"call_site": "symposium.ask", "purpose": "the research goals your question draws on",
 "goal_filter": {}, "access": "read", "communities": "one_or_more", "new_community": false,
 "goals_per_community": "one_or_more",
 "when_no_matching_goals": "another community, or say the record holds nothing on it",
 "user_provided": {}}
```

It names no `skill`, so the goals offered are every research goal in each community chosen,
whichever skill opened it. It is captured with
`/symposium goal-chooser capture --skill symposium --call-site symposium.ask` and read with
`/symposium goal-chooser response --skill symposium --call-site symposium.ask`; `--skill
symposium` makes Symposium the call site's skill and finds the run.

## The goal chooser is the only way the sources are found

Before `capture` has run at `symposium.ask`, nothing in any community is read: no community's
goals are listed, no community is synced, and no record copy is opened. The communities this
machine holds are offered by `capture`, never picked by their names. Where the question, or the
user's answer to a question, names a community or a goal, it goes into the request's
`user_provided`, and `capture` runs all the same: it checks each name and offers what is left to
choose.

## The steps

1. **Say what is asked**, in one line: `Asking the record: <the question in brief>`.
2. **Start the run**, at every question:

   ```
   /symposium run start --skill symposium --short-name ask --pool --retain-unfinished 1
   ```

   It prints the run's folder, `path`. In that folder's `run.json`, set `question` to the question
   and `status` to `asking`, keeping every other field.
3. **Capture the sources**, in this order:
   1. Write the request above, with `user_provided` holding each community and goal the question
      names, to `<path>/goal_chooser.symposium.ask.request.json`.
   2. Run `/symposium goal-chooser capture --skill symposium --call-site symposium.ask`.
   3. Show its page's `display` word for word, and hold the dialog `GOAL_CHOOSER.md` sets out,
      paging with `/symposium goal-chooser page --skill symposium --call-site symposium.ask --at
      <key>` as its "Pages" says: the pages list the research goals of any skill in the user's
      live communities, from the data server, each by its latest version, withdrawn goals left
      out. Only what the question leaves open is asked; where nothing is left to choose, the
      dialog says what is used.
   4. Write the response to `<path>/goal_chooser.symposium.ask.response.json`, after `capture`.
   5. Read what was captured with
      `/symposium goal-chooser response --skill symposium --call-site symposium.ask`; the
      communities and goals it prints are the sources.
4. **State the sources back.** For each community chosen, `/symposium sync --user-context
   <user_context>`; then the sources in one table: community, goal (its artifact name), its
   `skill` (read from the goal in the synced record copy), and its `title` where it carries one.
5. **Read only those goals' graphs.** `symposium.ask` runs at Sealed Read, a goal isolation level
   ([`GOAL_ISOLATION.md`](GOAL_ISOLATION.md)): the level is fixed by the call site, and the
   question decides only which goals are captured. Take the sources' input set with
   `/symposium goal-chooser graph --skill symposium --call-site symposium.ask`, which gives the
   chosen goals' graphs, each artifact by its current version and tagged with its community. Read
   each artifact it lists from that community's session copy of the record, `record/<name>.json`.
   That set is the whole of what the answer draws on; no literature or web search is made. An
   artifact in another community that the set links to (`external_links`) is named as "held in
   `<community>`, not read", unless the link is `in_set`.
6. **Answer** in plain words first. Ground every statement about the research in an artifact,
   cited by its address (`@<name>`, or its data-server location where it is in another
   community); general knowledge may explain or connect, labelled as such, as Sealed Read
   allows. Where the
   artifacts disagree, give both sides. Where the record does not answer the question, say so
   plainly, and say what would answer it. Set `run.json`'s `status` to `answered`.
7. **State the sources table again**, after the answer.
8. **A follow-up** keeps the sources unless the user changes them; a changed source, or a new
   topic, captures the sources again from step 3, which overwrites the call site's files; what
   came from the earlier sources then stops being data ([`GOAL_ISOLATION.md`](GOAL_ISOLATION.md),
   "The run's data").

## What it never does

Asking the record reads only the chosen goals' graphs and publishes nothing: it opens no goal,
submits nothing, and starts no other skill's run.

## What is kept

The last question's text and the call site's files — its request, capture record and response —
in `~/.symposium-symposium/runs/ask_<created>/`, for a day after the last question; every
`run start` deletes free runs past their retention.
