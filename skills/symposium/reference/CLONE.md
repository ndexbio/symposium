# Cloning a goal to another community

Read this when the user asks to copy, clone or promote a research goal (its corpus, its analysis
or its findings) into another community, on this data server or another. To move a whole
community to a new server, use export and import
([README.md](../README.md#4-backing-up-and-moving-a-community-export-and-import), "Backing up
and moving a community: export and import").

`/symposium clone` copies one research goal, every artifact in its graph and every data file
they cite, from a source community to a destination community. Each copy keeps its source's name
and is published through the destination's gate by the same member who published the source.
Cloning the same goal again brings the destination up to date: unchanged copies are skipped, and
changed ones are published as next versions that supersede them.

## Before you start: choose the source and the destination

The source and the destination are chosen with the goal chooser
([`GOAL_CHOOSER.md`](GOAL_CHOOSER.md)), never typed in: the user picks each from what this
machine's sessions reach, and each name the prompt gives is checked against that list. Nothing
in any community is read before the chooser has run.

1. **Start the run:** `/symposium run start --skill symposium --short-name clone --pool
   --retain-unfinished 1`. It prints the run's folder, `path`.
2. **The source.** Write this request, with `user_provided` holding the community and goal the
   prompt names, to `<path>/goal_chooser.symposium.clone.source.request.json`:

   ```json
   {"call_site": "symposium.clone.source", "purpose": "the research goal to copy",
    "goal_filter": {}, "access": "read", "communities": "exactly_one",
    "new_community": false, "goals_per_community": "exactly_one", "user_provided": {}}
   ```

   Run `/symposium goal-chooser capture --skill symposium --call-site symposium.clone.source`
   and hold the dialog `GOAL_CHOOSER.md` sets out: show each page's `display` word for word,
   page with `/symposium goal-chooser page --skill symposium --call-site
   symposium.clone.source --at <key>` as the user asks, and show the chosen community's goals
   with `page --community <host>/<community>`. Write the response to
   `<path>/goal_chooser.symposium.clone.source.response.json`.
3. **The destination.** Write this request, with `user_provided` holding the community the
   prompt names, to `<path>/goal_chooser.symposium.clone.destination.request.json`:

   ```json
   {"call_site": "symposium.clone.destination",
    "purpose": "the community to copy the goal into", "access": "read",
    "communities": "exactly_one", "new_community": false, "goals_per_community": "none",
    "user_provided": {}}
   ```

   Capture it and hold its dialog the same way, with `--call-site
   symposium.clone.destination`, and write its response to
   `<path>/goal_chooser.symposium.clone.destination.response.json`. A community where this
   machine holds no session is not offered: the user joins it first, with an invite and
   `/symposium setup`, or a server admin opens it with `/symposium use-community`.
4. **Read both back** with `/symposium goal-chooser response --skill symposium --call-site
   <call site>`, and state the source (community, goal, and its title where it has one) and the
   destination (community), one line each. Where the user stops a dialog, stop. Where both are
   the same community, say a goal is cloned only into another community, and ask for the
   destination again.

Every `/symposium clone` command below takes `--run <path>`, and the links CSV is
`<path>/clone-links.csv`. Run from a terminal, `--from <server>:<community>:<goal>
--destination <server>:<community>` takes the place of `--run`.

When the source goal links to artifacts of another goal, clone that goal first, to the same
destination, as a clone of its own: the same steps, choosing that goal as the source. The links
then rewrite to its copies.

## 1. Check the members and the references

Run `/symposium clone --check-links --run <path>` and write stdout to
`<path>/clone-links.csv`.

- **Members missing (exit 1):** show the table word for word: each handle, whether it is a
  community user or a server-level user in the source, where it is named, and what it needs. Then
  stop. A handle is one or the other on a data server, for good, and each row says which case it is:
  - **An invite settles it:** a publisher joins with `community-member:*`, set up on this machine;
    an author, a recipient or a member mentioned joins with `community-observer:`, set up by that
    person. Run this step again once each is in place.
  - **An invite that is for good:** the row of a server-level user of the source says that joining
    makes the handle a community user there for good. Ask the user whether this person will
    administer the destination's server; if so, root invites them as `server-admin` instead.
  - **Nothing settles it:** a publisher who is retired there, or a server-level user there. Tell
    the user the goal cannot be cloned into that community (retired) or to that server
    (server-level).
- **A `members:` line (stderr):** the handle is a community user on one side and a server-level
  user on the other. Show it, and go on once the user confirms it is the same person.
- **Header only:** tell the user in one line, with the number of automatic rewrites from stderr,
  and go on without `--rewrite-url`.
- **Rows:** show them in your reply as a table (original, proposed rewrite, note) and ask the
  user to confirm each or give a correction. Write the confirmed rows to
  `<path>/clone-links.csv`, and pass it as `--rewrite-url` from here on.

The clone rewrites exact references only: URLs, file citations and `@name` addresses. All other
text is copied as written, so a report that names the source community still names it.

## 2. Plan

Run `/symposium clone --plan --run <path>`, with `--rewrite-url <path>/clone-links.csv` when
step 1 wrote rows.

- **Conflicts:** show each with its reason and stop.
- **Supersedes:** show each with what changed and ask the user to confirm them, because a
  supersession is permanent.
- **Creates and skips only:** go on.

## 3. Clone

A gate must be watching the destination before the clone starts: when the user's sessions
include its community admin, a gate-keeper or a server admin
([roles](../toolchain/data-server/RBAC.md#roles)), start `/symposium gate --watch`
there in the background; otherwise ask the user who runs it.

Run `/symposium clone --run <path>`, with `--rewrite-url <path>/clone-links.csv` when step 1
wrote rows, in the background. It publishes one artifact at a time,
as its publisher, and waits for the gate's decision on each. Relay each line. If the gate stops,
start it again; the clone waits up to `--wait-seconds` for the artifact in hand.

## 4. Report

Show the `STATUS` block. Exit 0: report the destination goal's name. Exit 1: show the error and
what it names to fix. Exit 2: show the error, which may be a key that cannot be opened
([SKILL.md](../SKILL.md#a-key-that-cannot-be-opened)); once it is fixed, run step 3 again, and the
clone resumes. Exit 3: show each difference.
