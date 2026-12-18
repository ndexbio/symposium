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
| Reference | An Object by which an Artifact declares a local alias for an Artifact held elsewhere | 6 |
| Alias | The `name` of a Reference, used as the first segment of an address | 6 |
| Binding | In a citing Artifact, the tie of an alias to a digest of the Artifact it names | 6 |
| Pinned | Said of a Reference, or an address that uses it, that has a digest | 6 |
| Designated Manifest | The Manifest whose `collection_id` an Artifact carries | 1 |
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

In a collection with no Manifest there is no namespace and no roster. An
Artifact's own name still addresses it, and the aliases of its References
still resolve, pinned or unpinned (section 6, REF-2). What needs a Manifest
is looking a member up by a collection's name for it, and saying who a
publisher is: without one, such a name is unresolved and a publisher name
identifies nobody.

A publisher name in an Artifact is a string. It informs the reader, and this
specification gives it no identity beyond the Manifest designated for the Artifact that lists it (ART-2): the same
name in two Manifests may be two publishers. Including an Artifact in a
collection does not change who published it.

The Manifest as a type, with its properties and Objects, is defined in
`types.md`.

### Designating a Manifest

An Artifact says which collection resolves its unpinned names by carrying that
collection's identifier. The identifier is a plain string and not a place, so
it stays true when the collection moves.

- **MAN-4** · MUST · checkable (Manifest) — The Manifest **designated** for an
  Artifact is a Manifest whose `collection_id` equals the Artifact's
  `collection_id`. An Artifact with no `collection_id` has no designated
  Manifest. Being held in the same container as a Manifest designates
  nothing. An Artifact's `manifest_uri`, where present, is a hint to where
  its Manifest may be found: it may be stale, and a Manifest found there with
  a different `collection_id` is not the designated one.
  - *Intent:* a copy of an Artifact placed in another collection sits beside
    a Manifest that does not match, so its names are unresolved there and are
    not silently given new meanings.
- **MAN-5** · SHOULD · judged — A Manifest is kept in the container it
  describes and moves with it, and gives the locations of members held in
  that container relative to itself. A Manifest kept apart from what it
  describes is permitted, for example for a curated collection of public
  datasets that its curator cannot redistribute, and is less portable.
  - *Intent:* a collection that corresponds to its container can be moved
    without editing any Artifact.
- **MAN-6** · MUST · checkable (Manifest) — A name resolved through a Manifest
  means what the Manifest used says it means. A reader reports which Manifest
  was used and that the result is unpinned with respect to the citing
  Artifact. Where Manifests with the same `collection_id` give a name
  different meanings and nothing says which supersedes the other, the name is
  unresolved.
  - *Intent:* a Manifest may change after an Artifact that relies on it was
    written. A digest in a Manifest verifies a copy against that Manifest; it
    does not show what the citing author saw. Where the exact content
    matters, the citing Artifact pins it (RES-8).

No rule requires an Artifact to hold a digest of its Manifest: a Manifest may
hold digests of its members, and the two cannot each contain the other's.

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
| `specification_version` | string | yes | The version of this specification under which it was published (ART-3) |
| `collection_id` | string | no | The identifier of the collection whose Manifest resolves this Artifact's unpinned names (MAN-4) |
| `manifest_uri` | string | no | A hint to where that Manifest may be found (MAN-4) |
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
- **ART-3** · MUST · checkable (Artifact) — `specification_version` names the
  version of this specification under which the Artifact was constructed. Its
  value is one of: `1.0`, the legacy version, published as the Symposium
  specification; `SAL-0.1`, this working draft. A reader that does not
  recognise the value assigns no interpretation and reports the Artifact's
  version as unknown. What a citation means is read by the version of the
  citing Artifact; how the target is structured is read by the version of the
  target.
  Identifiers used in dated experiments made while this draft was written
  are not versions of the specification.
  - *Intent:* a later reader interprets an older Artifact by the rules it was
    built under, not by the rules then in force, and never by a guess.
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

The first segment is a name. In `@<artifact_name>` and the forms after it,
the name is either the alias of a Reference in the citing Artifact (REF-1) or
a name that the designated Manifest gives to a member (ADDR-2). The Artifact's
own name addresses the Artifact itself (ADDR-7).

Any form except the first may be followed by `#` and a **schema reference**
(section 7), which addresses content at a finer grain within the thing named.
The first `#` in the string ends the segments.

### Rules

- **ADDR-1** · MUST · checkable (Artifact) — An address has one of the forms
  above.
- **ADDR-2** · MUST · checkable (Manifest) — An address resolves by the first
  of these that applies, and by no other. (1) Its first segment is the name
  of the citing Artifact: it addresses that Artifact. (2) Its first segment
  is the alias of a Reference in the citing Artifact: it resolves as the
  Reference says (REF-1 to REF-6, RES-4). (3) Its first segment is a name
  that the Manifest designated for the citing Artifact (MAN-4) gives to a
  publisher or to a member. After a lookup by one of these has failed, no
  other is tried. A Manifest through which an Artifact merely happens to be
  opened does not resolve its names, and nor does the reader's own folder.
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

### References

A **Reference** is an Object of type `Reference`, by which an Artifact
declares a local name, an **alias**, for an Artifact held elsewhere. Any
Artifact may contain References. The addresses of the Artifact then use the
alias as their first segment, with the same segments and schema references as
any other address, so that one way of writing an address serves inside and
outside a collection. A standalone Artifact can cite in this way with no
Manifest at all.

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `name` | string | yes | The alias |
| `digest` | string | see REF-2 | The digest of the target's exact published bytes (RES-2, RES-7) |
| `locations` | list of strings | see REF-2 | URIs at which a copy of the target may be obtained |
| `target_name` | string | no | The `name` the target Artifact gives itself, checked once a copy is retrieved (REF-5) |

- **REF-1** · MAY · checkable (Artifact) — An Artifact may contain Reference
  Objects. One Reference serves every address that uses its alias: with a
  Reference named `prior`, the addresses `@prior.C1`, `@prior.verdict` and
  `@prior` all address the one target.
- **REF-2** · MUST · checkable (Artifact) — A Reference conforms to the table
  above (PROP-5) and has a `digest`, at least one location, or both. A
  Reference with a `digest` is **pinned**; one without is **unpinned**. An
  unpinned Reference means whatever Artifact is at its location when the
  address is resolved: for it, the location is the identity.
- **REF-3** · MUST · checkable (Artifact) — An alias does not equal the `name`
  of the Artifact that contains the Reference, and does not equal a name
  that the Artifact uses as a publisher address: the value of its
  `published_by`, or any address in it that has no further segments and is
  meant for a publisher (ADDR-3), such as a recipient of a Message. Where an
  alias equals a name the designated Manifest gives to a member, the
  Reference governs (ADDR-2). An alias that equals a name the designated
  Manifest gives to a publisher is a conflict, and addresses that use it are
  unresolved.
  - *Intent:* one name in one Artifact means one thing. A Reference cannot
    turn the Artifact's publisher into an Artifact.
- **REF-4** · MUST · checkable (Artifact) — A Reference is a declaration and
  not evidence. It is not groundable, and no Ground cites a Reference Object.
- **REF-5** · MUST · checkable (target) — Where a Reference has a
  `target_name`, a retrieved Artifact whose `name` differs is not the target.
  - *Intent:* for an unpinned Reference this guards against a location that
    now serves a different file. For a pinned one the digest already
    identifies the target.
- **REF-6** · MUST · checkable (target) — Once a target is open, its own
  addresses resolve in its own context: by its References and its designated
  Manifest, never by those of the Artifact that cited it.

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
  is held in the citing Artifact itself, in a Reference (REF-2). A binding
  names the algorithm and gives the digest (RES-7).
  - *Intent:* what an Artifact cites is fixed by the Artifact, and does not
    change with the collection, cache or folder through which it is opened.
- **RES-2** · MUST · checkable (target) — A digest is computed over the exact
  bytes of the target as published. A copy whose digest differs has failed
  verification as the target. The difference does not say whether the
  scientific content differs.
- **RES-3** · MUST · checkable (Artifact) — A binding does not depend on a
  location. Where a copy of the target can be obtained is supplied by a
  Manifest or by a service, and can be replaced without any
  change to the citing Artifact. A location carried in a pinned Reference is
  a hint only: any copy that matches the digest is the target, there may be
  any number of hints, and a stale one need not be corrected.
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

- **RES-5** · MAY · checkable (Artifact) — An address may be unpinned: it may
  resolve through an unpinned Reference or through a Manifest. A profile may
  require pins.
- **RES-6** · MUST · checkable (target) — What happened to a copy and what
  happened to the address are reported separately.
  *For each copy tried:* accepted, or rejected. A copy is rejected when its
  digest does not match the pin, or its `name` does not match a
  `target_name` (REF-5).
  *For the address,* one of three results. *Verified:* a copy was accepted
  against a pin held in the citing Artifact. *Retrieved, unpinned:* a copy
  was accepted and the citing Artifact holds no pin for it. *Unresolved:* no
  copy was accepted, whether none could be obtained or every one obtained
  was rejected; the rejections are reported with it.
  So a rejected copy followed by a matching one gives a verified address
  with one rejection on record, and a rejected copy alone gives an
  unresolved address. A rejected copy is never accepted as unpinned. A copy
  that matches a digest given only by a Manifest is verified as that member
  of that Manifest, while the address stays unpinned with respect to the
  citing Artifact (MAN-6). A pin whose algorithm the reader does not support
  cannot be verified, and is reported so.
- **RES-7** · MUST · checkable (Artifact) — A digest is written `sha256:`
  followed by 64 lower-case hexadecimal digits, the SHA-256 of the bytes.
- **RES-8** · SHOULD · judged — What is cited as evidence, and what an
  Analysis names as an input, is pinned. So is anything of which the exact
  bytes at the time of citing matter.

A digest shows that a copy is or is not the target. It is not proof of who
wrote the target or of when it was published: it does not show that the
target was published before the Artifact that cites it, and it does not
locate a successor. Order of publication and supersession remain matters for
a profile (`profiles.md`).

> **Open in this draft.** Whether an unpinned Reference may give more than
> one location, since copies with no digest can disagree with no way to
> choose. A canonical form of an Artifact, so that two serializations of the
> same content have one digest. Publisher identity across collections, which
> is left to Manifests and services. A working reader for hosted folders: the
> rules here have been exercised on examples and not yet against a live
> service.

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
| `content_digest` | string | no | The digest of content stored outside the Artifact (ATTR-10) |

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
  type (`types.md`: Analysis, NonGroundable, Message, Manifest) has
  `groundable` false.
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
- **ATTR-10** · MUST · checkable (target) — Where a Content Object has a
  `content_digest`, it is the digest (RES-7) of the exact bytes of the
  content as obtained from `location`, before any parsing or transformation.
  The digest of an Artifact does not cover content stored outside it: the
  two are verified independently. Where the content has no stable byte
  representation, as with the answer of a query service, the Content Object
  says which representation and snapshot were used, and the content is
  reported as unpinned.
- **ATTR-11** · SHOULD · judged — An imported Artifact records where its
  content came from at a granularity useful to a reader, for example the
  passage from which each row of a table was read. No rule requires this for
  each value.
- **ATTR-5** · MAY · checkable (Artifact) — A publisher may publish its own
  Artifact derived from a source that another publisher has already imported.

## Not yet restated

- From §1.2 of version 1.0: the design principles. They are reasoning, not
  rules, and are held for the paper.
- From §1.3: "Each property defined by this specification declares its value
  type explicitly where it is defined." This is a duty of the specification,
  met by the property tables.
