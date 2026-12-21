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

## Before you start

Collect two values from the user, one question each, offering your best guess:

- **Source**: `<server>:<community>:<goal>`. `/symposium goals --user-context
  <community>/<handle>` lists the goals.
- **Destination**: `<server>:<community>`.

`/symposium use` must list a session for the source community. A gate must be watching the
destination: when the user's sessions include its community admin, a gate-keeper or a server
admin, start `/symposium gate --watch` there in the background; otherwise ask the user who runs
it.

When the source goal links to artifacts of another goal, clone that goal first, to the same
destination, so the links rewrite to its copies.

## 1. Check the members and the references

Run `/symposium clone --check-links --from <source> --destination <destination>` and write
stdout to `clone-links.csv` in a source session's folder (its `directory` in `/symposium use`).

- **Members missing (exit 1):** show the table of handles and what each needs, and stop. Run
  this step again once the user has put each in place. A retired publisher cannot be put in
  place: tell the user the goal cannot be cloned into that community.
- **Header only:** tell the user in one line, with the number of automatic rewrites from stderr,
  and go on without `--rewrite-url`.
- **Rows:** show them in your reply as a table (original, proposed rewrite, note) and ask the
  user to confirm each or give a correction. Write the confirmed rows to `clone-links.csv`, and
  pass it as `--rewrite-url` from here on.

## 2. Plan

Run `/symposium clone --plan --from <source> --destination <destination>`, with `--rewrite-url
clone-links.csv` when step 1 wrote rows.

- **Conflicts:** show each with its reason and stop.
- **Supersedes:** show each with what changed and ask the user to confirm them, because a
  supersession is permanent.
- **Creates and skips only:** go on.

## 3. Clone

Run `/symposium clone --from <source> --destination <destination>`, with `--rewrite-url
clone-links.csv` when step 1 wrote rows, in the background. It publishes one artifact at a time,
as its publisher, and waits for the gate's decision on each. Relay each line. If the gate stops,
start it again; the clone waits up to `--wait-seconds` for the artifact in hand.

## 4. Report

Show the `STATUS` block. Exit 0: report the destination goal's name. Exit 1: show the error and
what it names to fix. Exit 2: show the error; once it is fixed, run step 3 again, and the clone
resumes. Exit 3: show each difference.
