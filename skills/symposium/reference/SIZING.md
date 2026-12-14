# Sizing what a run publishes: for a skill built on this one

A skill whose run passes `--size-classes <file>` to `publishing start`
([`PUBLISHING_RUNS.md`](PUBLISHING_RUNS.md), "Sizing what a run publishes") has every artifact
the run publishes sized before it is submitted. Each property is classed by the skill's
size-classes file; a part over its limit is stored as a file in the community's `files`
collection and cited from the artifact, which keeps its name, its type, its title, its
description and, for a narrative, a short summary. Nothing but the parts that move changes. This adds to the community's policy on embedding and size
([`embedding-and-size.md`](../toolchain/tools/policy/embedding-and-size.md)), which sets how a
result over the limit is published, and restates none of it.

The limits are constants in [`sizing.py`](../scripts/sizing.py): `NARRATIVE_LIMIT` and
`PART_LIMIT`. `EMBED_REVIEW`, the size at which Symposium's validator asks for review, is defined
in [`validate.py`](../toolchain/tools/symposium_rules/validate.py) and is used here as it is.

## 1. The thin form is the same artifact

- Same name, type and topic. No type is added.
- A part that moves becomes a Content named `<part>_download`. It keeps the part's groundable
  flag; on a type that is not groundable (`Analysis`, `NonGroundable`, `Message`, `ResearchGoal`,
  or a header declaring `groundable: false`) it is `groundable: false`.
- Its `description` states what the file holds: for a table, its rows, its columns and how a row
  is addressed; for a body, that it is the artifact's full text in Markdown.
- Its `location` is the data-server citation the store returned, `symposium-data:<id>@v<n>`, its
  `sha256` the digest the store returned, and its `access_method` how to fetch it.
- The bare name `download` stays reserved for the Contents that carry a source's own location or
  a link back to another artifact.

## 2. Which type fits which content

| Content | Type | Its summary is in |
|---|---|---|
| A table, a file, an input | `Data` | `title` and `description` |
| A narrative: a report, a note | `NonGroundable` | `text` |
| Literature | `ScientificPublication` | `title` and `description` |
| Code that ran | `Analysis` | its `procedure`; the code is `code_download` |

## 3. Classes and limits

Each string property of an artifact is in one class, by the first rule of the size-classes file
that matches its topic and its name. A size is the UTF-8 bytes of one property.

| Class | For | Limit | Over the limit |
|---|---|---|---|
| `narrative` | `text`, the body of an artifact that orients a reader; no other property | `NARRATIVE_LIMIT` | moves to `text_download` (`.md`), and `text` becomes the artifact's summary file ("The summary") |
| `table` | a table: a property with a `<part>_csv` Content; a property without one is measured as `other` | `PART_LIMIT` | moves to `<part>_download` (`.csv`), and its `<part>_csv` Content is removed |
| `cited` | content that exists to be cited, its size set by what the claims use: a copy of the rows a finding turns on, passages, a claim set | none of its own | never moves, because the gate checks a Ground on it to the cell; an artifact over `EMBED_REVIEW` is refused: narrow to the rows or the passages the claims turn on |
| `other` | every other property | `PART_LIMIT` | never moves: refused, to be shortened |

- **Header properties** (`name`, `type`, `title`, `description`, `serves_goals`, `inputs`, …)
  never move and are measured as `other`. `text` is the exception: a `narrative` rule moves it.
- **A complete output is a table.** A table with one row for each thing evaluated or gathered,
  its size set by the data, is classed `table`, never `cited`: narrowing it would drop rows the
  record must hold.
- **Nothing changes but what moves.** A property that does not move, and every Content but a
  moved table's `<part>_csv`, is published exactly as built. No property name has a meaning to
  sizing: a property named `summary`, like any other, is classed by the rules.
- **An image embedded as encoded text** (a `data:` URI, or a long run of base64) is refused in
  every class. A figure is a file, cited beside the table it plots, as the policy on embedding
  and size sets out.

## 4. The summary

- **The summary is a file beside the artifact file, never a property:** the artifact file's name
  with `.json` replaced by `.summary.md`, so `<artifact name>.json` has `<artifact name>.summary.md`.
  It is written when the artifact is built, so that it is there when the user approves the work.
- **Every artifact with a `text` its rules class `narrative` has one**, short or long, of at most
  `NARRATIVE_LIMIT`. It is read at every `publish` and `size`. Where it is missing or blank,
  over the limit or holding an image, or where the artifact file does not end in `.json`, the
  artifact is refused, and the refusal names the file.
- Where `text` moves, `text` becomes the summary file's text. Where `text` stays, the file is not
  used and the artifact is published as built.
- **It holds:** the question, linked to the goal; what was found, linked to the findings, the
  claims or the analyses that hold it; how far to trust it; and one line saying that the full
  text is the file behind `text_download` and how to fetch it.

## 5. Links

- **The artifact is checked before anything moves.** Symposium's validator runs on the artifact
  as built, so a link in a body about to become a file is checked while the gate can still see
  it. A failure is refused, and nothing is stored.
- **A Ground cites only `cited` content.** A table's cells are cited through a copy of the rows a
  Ground needs: an artifact of the same goal, classed `cited`, linking back to the table; the
  skill names it.
- **A link to a table addresses its artifact as a whole**, `@<artifact>`, and names the rows it
  means in its text, whether or not the table moved.
- **What moved** is listed in the publish result as `moved`, one entry per part, so the links of
  an artifact built later can be written to match.

## 6. Files

Every file a run stores and cites follows these rules: a part that moves, and every other file
an artifact cites from a Content (a table, a figure, the code an Analysis ran, a user's input
file).

- **Name:** `<artifact name>.<content name>.<extension>`, for example
  `<artifact name>.text_download.md`, or `<artifact name>.<content name>` for a file with no
  extension. Artifact names are unique, so file names are, and each carries the goal short name;
  each Content of each artifact cites its own file.
- **Collection:** `files`, where the record's readers can read it.
- **Metadata:** `{"skill", "goal", "artifact", "content"}`, so `find meta` lists a run's files.
- **Stored once.** Before storing, the name is looked up: stored with the same content, it is
  reused; stored with other content, the artifact is refused, because a changed artifact is a new
  `_v<N>`, which stores its files under its own name. The data server stores identical content
  once within a community whatever its name.
- **Cited as stored:** the Content's `location` and `sha256` are the citation and the digest the
  store returned for that name.
- A copy of each part that moves is written to `<run>/upload/` first.
- **Checked before it is submitted.** `publishing publish` reads each data-server `location` of
  the artifact with `/symposium data stat`; a file in this community's `files` collection stored
  under another name than its artifact's and its Content's is refused. A file in another
  collection or community, or a location off the data server, is not judged here.

## 7. Reading

A part that moved is found as `<part>_download`, and fetched with
`/symposium data get <location> --out <file>`, checked against its `sha256`. A reader accepts
either form of a part, embedded or moved.

## 8. The size-classes file

A JSON file the skill keeps, satisfying [`size_classes.schema.json`](size_classes.schema.json):

```json
{
  "$schema": "symposium-size-classes/1",
  "skill": "<skill name>",
  "limits": { "NARRATIVE_LIMIT": <bytes>, "PART_LIMIT": <bytes> },
  "rules": [
    { "topic": "<topic> | <prefix>_* | *", "property": "<property> | *", "class": "narrative | table | cited | other" }
  ]
}
```

- **Required:** `$schema`, exactly `symposium-size-classes/1`; `skill`; and `rules`, at least one.
- **`limits` is optional, and so is each of its two keys**, an integer of at least 1. A key left
  out takes the constant's value. A limit over `EMBED_REVIEW` is refused. Every refusal and every
  `moved` entry names the limit that applied and whether it came from the file or the constant.
- **The topic** is the artifact's name with `<account>_<role>_<goal short name>_` and `_v<N>`
  taken off.
- **A `narrative` rule names `text`.** A `narrative` rule on any other property, `*` included,
  is refused.
- **Matching:** the rules are read in order and the first that matches wins. `<prefix>_*`
  matches every topic beginning `<prefix>_`; `*` matches anything.
- **An artifact whose topic no rule matches is refused**, so every topic a skill publishes is
  declared.
