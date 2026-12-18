# Core

> **Draft.** Normative when adopted. Restates version 1.0. The only
> intended changes of meaning are those listed in [`README.md`](README.md). See [`README.md`](README.md) for how rules
> are written and for the vocabulary changed from version 1.0. Example files
> for the rules are listed in [`rules-index.md`](rules-index.md).

## Glossary

Each term is defined in the section named.

| Term | Meaning | Section |
| --- | --- | --- |
| Collection | Any set of Artifacts kept together | 1 |
| Manifest | An Artifact that describes a collection: its members and their names, its publishers and the profiles it declares | 1 |
| Publisher | A party that publishes Artifacts | 1 |
| Artifact | A data structure published by a publisher | 3 |
| Property | A named value on an Artifact, an Object or a relationship | 2 |
| Object | A named, typed part of an Artifact | 4 |
| Relationship | A directed link between two Objects of one Artifact | 4 |
| Address | A string by which an Artifact refers to a publisher, to another Artifact or to content of an Artifact | 6 |
| Cite | To use an address in an Artifact to refer to a publisher, an Artifact or content of an Artifact | 6 |
| Content Object | An Object that declares citable content and how to address it | 7 |
| Schema reference | The part of an address after `#`, addressing content at a finer grain | 7 |
| Groundable | Declared by its publisher to be citable as evidence | 7 |
| Extracted | Said of an Argument whose reasoning is read out of another Artifact | `types.md`, Argument |
| Binding | In a citing Artifact, the tie of a short name to a digest of the Artifact it names | 6 |
| Imported | Said of an Artifact that renders a source which already existed before it was rendered as an Artifact | 8 |
| Submission | An Artifact prepared for publication and not yet published | 3 |

## 1. Collection, Manifest and publisher

A **collection** is any set of **Artifacts** kept together: a folder, a shared
drive, a repository. The word names no structure of its own. It stands for
whatever container a medium provides, and this specification places no
requirement on how many collections there are or where Artifacts are stored.
An Artifact may belong to several collections, or to none.

A **publisher** is a party that publishes Artifacts. A publisher may represent
a person, an AI agent, a laboratory or another organization; this
specification sets no restriction.

A **Manifest** is an Artifact that describes a collection. It names the
Artifacts that belong to the collection, lists the publishers, and declares
the profiles that apply (`profiles.md`). The Manifest is where a collection's
namespace and its roster of publishers are held.

A collection holds no definitive representation of any fact, entity or
concept. It holds only Artifacts.

- **MAN-1** · MAY · checkable (Artifact) — A collection may have a Manifest.
  None is required.
  - *Intent:* sharing a folder can be the whole act of publication.
- **MAN-2** · MUST · checkable (Artifact) — A Manifest names each Artifact
  that belongs to its collection, lists the collection's publishers, and
  declares the profiles that apply to the collection.
- **MAN-3** · MAY · checkable (Artifact) — A Manifest may give, for a member,
  a digest and one or more locations (section 6, RES-3).
- **REC-1** · MUST · checkable (Manifest) — A publisher that a Manifest lists
  has a `name` (string).

In a collection with no Manifest there is no namespace and no roster. Only
names bound in the citing Artifact resolve (section 6, RES-4), and a publisher
name identifies nobody.

A publisher name in an Artifact is a string. It informs the reader, and this
specification gives it no identity beyond the Manifest designated for the Artifact that lists it (ART-2): the same
name in two Manifests may be two publishers. Including an Artifact in a
collection does not change who published it.

> **Open in this draft.** The Manifest is not yet defined as a type: its
> properties, and how it names members, publishers and profiles, are to be
> written.

Rules on names are in section 5.

## 2. Properties

Artifacts, Objects and relationships have **properties**. A property *defined*
by this specification has a controlled name and a stated value type. A defined
property may be *required*.

- **PROP-1** · MUST · checkable (Artifact) — A property value is of one of the
  types numeric, string, boolean, date-time or address, or is a list whose
  elements are each of one of those types. A reference to an Artifact or Object
  is expressed as an address, except where a rule says otherwise (`types.md`,
  ARG-2).
- **PROP-2** · MUST · checkable (Artifact) — A required property has a value. A
  required property whose type is a list holds at least one element, unless its
  definition says otherwise.
- **PROP-3** · MAY · checkable (Artifact) — A property whose type is a list may
  hold a single element.
- **PROP-4** · MUST · checkable (Artifact) — A property name does not contain
  `.` or `#` and does not start with `@`.
  - *Intent:* these characters are the delimiters of an address (section 6).
- **PROP-5** · MUST · checkable (Artifact) — A property table in this
  specification binds as follows. A property the table marks required is
  present. A property the table names has, when present, the type the table
  gives. Where the table gives a default, an absent property is taken to have
  that value. Where the table's Required column names a rule, that rule states
  the condition.

- **PROP-6** · MAY · checkable (Artifact) — An Artifact, an Object or a
  relationship may have properties that this specification does not define.
  Their names meet PROP-4 and their values PROP-1.

Most defined properties are free text, including required ones. A publisher
must put something in a required property, and so must consider what to say.
Whether what is said meets the property's intent is a matter for judged rules.

## 3. Artifact

An **Artifact** is a data structure published by a publisher. By
publishing it the publisher takes responsibility for it.

### Properties of every Artifact

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `name` | string | yes | Identifies the Artifact (section 5) |
| `type` | string | yes | The Artifact's type |
| `created` | date-time | yes | The time at which the Artifact was published (ART-6) |
| `published_by` | address | yes | The publisher of the Artifact |
| `specification_version` | string | yes | The version of this specification under which it was published |
| `title` | string | no | A short human-readable label; not constrained |
| `description` | string | no | A prose account |
| `text` | string | no | A free-text body |
| `authors` | list of strings | see ATTR-1, ATTR-6 | The author or authors of the content |
| `import_method` | string | see ATTR-2 | How outside content was rendered into the Artifact |
| `produced_by` | address | see ART-7 | An Artifact representing the event that produced this one |
| `groundable` | boolean | no; default true | If false, nothing in the Artifact may be cited as evidence (CONT-4) |
| `supersedes` | list of addresses | no | Artifacts that this one replaces (`profiles.md`, HIST-7) |
| `supersedes_rationale` | string | see HIST-8 | What this Artifact does with respect to those it supersedes |

A type defined in `types.md` adds its own properties to these.

### Rules

- **ART-1** · MUST · checkable (Artifact) — A published Artifact conforms to
  the table *Properties of every Artifact* (PROP-5). A submission conforms to
  it except that it has no `created` value (ART-6).
- **ART-2** · MUST · checkable (Artifact) — `published_by` is the address of a
  publisher. Who the publisher is, is said by the Manifest designated for the
  Artifact (ADDR-2), where that Manifest lists the name. A Manifest through
  which the Artifact merely happens to be opened does not say who published
  it. Where no Manifest is designated, or the designated one does not list
  the name, a reader shows the name as a string and reports the publisher's
  identity as unresolved; the Artifact is not thereby malformed.
  - *Intent:* a second collection cannot silently reassign credit for an
    Artifact it includes.
- **ART-3** · MUST · judged — `specification_version` names the version of this
  specification under which the Artifact was constructed.
  - *Intent:* a later reader interprets an older Artifact by the rules it was
    built under, not by the rules then in force.
- **ART-4** · MUST · checkable (target) — The value of a `produced_by` property
  resolves to an Artifact of type Analysis.
- **ART-5** · MAY · checkable (Artifact) — A publisher may publish an Artifact
  of a type not defined in this specification, with any properties and Objects.
- **ART-6** · MUST · checkable (log) — `created` is the time at which the
  Artifact was published, and is set when it is published. A submission has no
  `created` value.
- **ART-7** · MUST · judged — An Artifact that was produced by an Analysis has
  a `produced_by` property that names that Analysis.

## 4. Object and relationship

An Artifact may contain **Objects**. Objects of one Artifact may be linked by
**relationships**, each directed from a *source* Object to a *target* Object.
An Artifact is therefore equivalent to a property graph: Objects are its
nodes, relationships its edges.

### Properties of every Object

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `name` | string | yes | Identifies the Object within its Artifact |
| `type` | string | yes | The Object's type |
| `title` | string | no | A short human-readable label; not constrained |
| `description` | string | no | A prose account |
| `text` | string | no | A free-text body |

### Rules

- **OBJ-1** · MUST · checkable (Artifact) — An Object conforms to the table
  *Properties of every Object* (PROP-5).
- **OBJ-2** · MUST · checkable (Artifact) — Objects do not nest: an Object does
  not contain another Object.
- **OBJ-3** · MUST · checkable (Artifact) — A relationship connects two Objects
  of the same Artifact and has a direction, from source to target.
- **OBJ-4** · MAY · checkable (Artifact) — A relationship may have properties.
- **OBJ-5** · MAY · checkable (Artifact) — An Artifact may contain Objects of
  types not defined in this specification.

## 5. Names

Within one Manifest, publishers and Artifacts share one namespace. Object names resolve within the
Artifact that contains them.

- **NAME-1** · MUST · checkable (Manifest) — The `name` of a publisher or an
  Artifact is unique among the names of all publishers and Artifacts that one Manifest
  names.
- **NAME-2** · MUST · checkable (Artifact) — The `name` of an Object is unique
  within its Artifact.
- **NAME-3** · MUST · checkable (Artifact) — The `name` of an Object does not
  equal the name of a property of the Artifact that contains it.
  - *Intent:* the segment after an Artifact name in an address then resolves
    to one thing.
- **NAME-4** · MUST · checkable (Artifact) — A `name` does not contain `.` or
  `#` and does not start with `@`.

## 6. Addresses

An **address** is a string by which an Artifact refers to a publisher, to
another Artifact or to content of an Artifact. To **cite** is to use an address in an Artifact to refer to a
publisher, to another Artifact or to content of another Artifact.

A relationship connects Objects inside one Artifact. An address is a pointer,
and is how one Artifact refers to another.

### Forms

An address starts with `@`, followed by segments separated by `.`:

| Form | Addresses |
| --- | --- |
| `@<publisher_name>` | A publisher |
| `@<artifact_name>` | An Artifact |
| `@<artifact_name>.<object_name>` | An Object of that Artifact |
| `@<artifact_name>.<property_name>` | A property of the Artifact |
| `@<artifact_name>.<object_name>.<property_name>` | A property of that Object |

Any form except the first may be followed by `#` and a **schema reference**
(section 7), which addresses content at a finer grain within the thing named.
The first `#` in the string ends the segments.

### Rules

- **ADDR-1** · MUST · checkable (Artifact) — An address has one of the forms
  above.
- **ADDR-2** · MUST · checkable (Manifest) — An address resolves in one of two
  ways. Its name is bound in the citing Artifact, and content matching the
  binding is available (RES-4). Or its name is one that a Manifest gives to a
  publisher or to a member Artifact, and that Manifest is the one designated
  for the citing Artifact: the Artifact declares it, or the way the Artifact
  was published supplies it. A Manifest through which an Artifact merely
  happens to be opened does not resolve its names.
- **ADDR-8** · MUST · checkable (Artifact) — An address that does not resolve
  is unresolved, and is reported as unresolved. An unresolved address does
  not make the citing Artifact malformed: a well-formed Artifact can have a
  dependency that is unavailable.
- **ADDR-3** · MUST · checkable (Artifact) — A publisher is addressed by name
  only. A publisher address has no further segments and no schema reference.
- **ADDR-4** · MUST · checkable (Artifact) — A relationship and the properties
  of a relationship are not addressable.
- **ADDR-5** · MUST · checkable (Artifact) — An address is written in one of
  two positions: as the whole value of a property of type address, or of an
  element of a list of addresses; or inside free text, as the target of a
  Markdown inline link. In a link the address may be written plain,
  `[label](address)`, or in angle brackets, `[label](<address>)`. Angle
  brackets are required when the address contains a space or a parenthesis.
- **ADDR-6** · MUST · checkable (Artifact) — Only an address written in one of
  the positions of ADDR-5 is a citation. Other text that looks like an address
  is not a citation and need not resolve.
- **ADDR-7** · MAY · checkable (Artifact) — An Artifact may address content
  within itself.

Whether an address may point to any Artifact of the same collection or only
to an earlier one is a matter for a profile the collection's Manifest
declares (`profiles.md`, HIST-3).

### Resolution across collections

An Artifact may be held in more than one collection, copied, mirrored or
moved. The name of an Artifact is short and local, so the same name can mean
different Artifacts in different places. A **binding** fixes which Artifact a
citing Artifact means. A **digest** is a value computed from the bytes of an
Artifact by a named algorithm, such that different bytes give, in practice,
different values.

Three questions about a cited Artifact are kept apart: which Artifact is
meant, and whether a copy in hand is the content relied on (the digest);
where a copy can be obtained (a location); and which part is cited, and in
what sense (the segments and schema reference of the address, unchanged).

- **RES-1** · MUST · checkable (Artifact) — Where an Artifact pins a name it
  uses in its addresses, the binding of that name to a digest of the target
  is held in the citing Artifact itself. A binding names the algorithm and
  gives the digest.
  - *Intent:* what an Artifact cites is fixed by the Artifact, and does not
    change with the collection, cache or folder through which it is opened.
- **RES-2** · MUST · checkable (target) — A digest is computed over the exact
  bytes of the target as published. A copy whose digest differs has failed
  verification as the target. The difference does not say whether the
  scientific content differs.
- **RES-3** · MUST · checkable (Artifact) — A binding does not depend on a
  location. Where a copy of the target can be obtained is supplied by a
  manifest of a collection or by a service, and can be replaced without any
  change to the citing Artifact. A location carried in an Artifact is a hint
  only.
  - *Intent:* a moved target is found again without editing, and so without
    changing the digest of, every Artifact that cites it.
- **RES-4** · MUST · checkable (target) — A bound name resolves only to
  content whose digest matches the binding. Where no such content is
  available, or the citing Artifact itself holds incompatible bindings for
  the name, the address is unresolved and is reported as unresolved. A
  Manifest that gives the same name to different content does not conflict
  with the binding: it is ignored, and a verified copy of the bound target
  resolves the address. An Artifact that has the same
  name and a different digest is not the target, and an Artifact of the
  reader's own folder or collection is never substituted for it.

> **Open in this draft.** Decided on 2026-12-17 as principles; the following
> are not yet defined, and until they are RES-1 to RES-4 cannot be checked by
> a program: how a binding is written in an Artifact; how an address names a
> target outside its own collection; how a Manifest is written (section 1);
> how an Artifact designates the Manifest that resolves its unbound names
> (ADDR-2); whether an address
> with no binding is permitted, and in which profiles; and how content stored
> outside an Artifact (ATTR-4) is pinned. A digest shows that a copy is or is
> not the target. It does not show that the target was published before the
> Artifact that cites it, and it does not locate a successor; order of
> publication and supersession remain matters for a profile (`profiles.md`).
> Publisher identity across collections is left to Manifests and services.

## 7. Content and groundability

Content is **groundable** when its publisher has declared that it may be cited
as evidence, that is, as the `citation` of a Ground in an Argument
(`types.md`, GRD-3). Evidence is what the publisher of an Artifact declares to
be evidence, and only what is declared can be cited as evidence.

A **Content Object** is an Object of type `Content`. It describes some content
of its Artifact, says how to write an address that cites it, and declares
whether it is groundable. The content may be held in the Artifact or stored
outside it.

### Properties of a Content Object

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `description` | string | yes | What content this Object represents |
| `addressing_method` | string | yes | How to write an address that cites some or all of the content |
| `groundable` | boolean | yes | Whether content reached by this method may be the `citation` of a Ground |
| `location` | string | see ATTR-4, ATTR-9 | Where the content is, when stored outside the Artifact |
| `access_method` | string | see ATTR-4 | How to obtain the content, when stored outside the Artifact |

### Schema reference

A **schema reference** follows the `#` of an address. It begins with the
`name` of a Content Object of the addressed Artifact. It may continue with `.`
and a reference string written as that Content Object's `addressing_method`
prescribes.

| Address | Addresses |
| --- | --- |
| `@my_dataset#table_1` | All the content that Content Object `table_1` describes |
| `@my_dataset#table_1.row 27` | Row 27 of it, if `table_1`'s `addressing_method` allows `row 27` |

### Rules

- **CONT-1** · MUST · checkable (Artifact) — A Content Object conforms to the
  table *Properties of a Content Object* (PROP-5).
- **CONT-2** · MUST · checkable (target) — A schema reference begins with the
  `name` of a Content Object declared by the addressed Artifact. Otherwise the
  address does not resolve.
- **CONT-3** · MUST · judged — The reference string of a schema reference
  follows the `addressing_method` of the Content Object it names.
- **CONT-7** · MUST · checkable (Artifact) — A schema reference that consists
  of a Content Object's name alone, with no `.` and no reference string,
  addresses all the content that the Content Object describes.
- **CONT-4** · MUST · checkable (Artifact) — In an Artifact whose `groundable`
  property is false, no content is groundable, and no Content Object has
  `groundable` true. This holds for an Argument too: where an Argument's
  `groundable` is false, none of its Claims, its verdict or its reasoning is
  groundable (it overrides `types.md`, GRD-3). Such an Artifact can still be cited other than as
  evidence.
- **CONT-5** · MUST · checkable (Artifact) — An Artifact of a non-groundable
  type (`types.md`: Analysis, NonGroundable, Message) has `groundable` false.
  - *Intent:* a reader can tell from the type alone that nothing within is
    offered as evidence.
- **CONT-6** · MUST · checkable (Manifest) — A publisher is not groundable.

## 8. Attribution and import

The publisher of an Artifact may or may not be the author of its content. An
Artifact is **imported** when it renders a source that already existed before
it was rendered as an Artifact, such as a paper, a database or software. An imported Artifact is
its publisher's rendering of the source, not a canonical copy. An Artifact in
which a publisher first reports its own original observations is not
imported.

- **ATTR-1** · MUST · checkable (Artifact) — An Artifact in which any content
  is declared groundable has an `authors` property.
- **ATTR-6** · MUST · judged — An Artifact whose content was authored by anyone
  other than its publisher has an `authors` property. This is always the case
  for content obtained from an external source and not produced in a recorded
  Analysis. Authors need not be publishers, so the values are
  strings and not addresses.
- **ATTR-2** · MUST · judged — An imported Artifact has an `import_method`
  property.
- **ATTR-3** · MUST · judged — `import_method` states the query, download,
  conversion or transcription performed, in enough detail that a later reader
  can judge what the rendering may have added or lost.
- **ATTR-4** · MUST · judged — Each Content Object of an imported Artifact
  whose content is stored outside the Artifact has the properties `location`
  and `access_method`. Content held in the Artifact itself needs neither; where
  it came from is stated in `import_method` (ATTR-3).
- **ATTR-7** · MUST · judged — `location` identifies where the content is, and
  `access_method` says how to obtain or query it. If the content cannot be
  accessed, the Content Object says so explicitly.
- **ATTR-8** · MUST · judged — The citable content of an imported Artifact is
  described by one or more Content Objects.
- **ATTR-9** · MUST · judged — A Content Object whose content is stored outside
  its Artifact has a `location`, whether or not the Artifact is imported.
- **ATTR-5** · MAY · checkable (Artifact) — A publisher may publish its own
  Artifact derived from a source that another publisher has already imported.

## Not yet restated

- From §1.2 of version 1.0: the design principles. They are reasoning, not
  rules, and are held for the paper.
- From §1.3: "Each property defined by this specification declares its value
  type explicitly where it is defined." This is a duty of the specification,
  met by the property tables.
