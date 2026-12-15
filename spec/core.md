# Core

> **Draft, pilot stage.** Normative when adopted. Restates version 1.0 without
> intending any change of meaning. See [`README.md`](README.md) for how rules
> are written and for the vocabulary changed from version 1.0.

## Glossary

Each term is defined in the section named.

| Term | Meaning | Section |
| --- | --- | --- |
| Record | A set of Artifacts and the publishers responsible for them | 1 |
| Publisher | A party that publishes Artifacts to a Record | 1 |
| Artifact | A data structure published to a Record by a publisher | 3 |
| Property | A named value on an Artifact, an Object or a relationship | 2 |
| Object | A named, typed part of an Artifact | 4 |
| Relationship | A directed link between two Objects of one Artifact | 4 |
| Address | A string that identifies a thing in the Record | 6 |
| Cite | To use an address in an Artifact to refer to a publisher, an Artifact or content of an Artifact | 6 |
| Content Object | An Object that declares citable content and how to address it | 7 |
| Schema reference | The part of an address after `#`, addressing content at a finer grain | 7 |
| Groundable | Declared by its publisher to be citable as evidence | 7 |
| Imported | Said of an Artifact whose content originates outside the Record | 8 |

## 1. Record and publisher

A **Record** is a set of **Artifacts**. Each Symposium has exactly one Record.
A Record has a set of **publishers** that publish Artifacts to it. A publisher
may represent a person, an AI agent, a laboratory or another organization;
this specification sets no restriction.

A Record holds no definitive representation of any fact, entity or concept. It
holds only Artifacts and the publishers responsible for them.

- **REC-1** · MUST · checkable — A publisher has a `name` (string).
  - *v1.0:* §1.4

Rules on names are in section 5.

## 2. Properties

Artifacts, Objects and relationships have **properties**. A property *defined*
by this specification has a controlled name and a stated value type. A defined
property may be *required*.

- **PROP-1** · MUST · checkable — A property value is of one of the types
  numeric, string, boolean, date-time or address, or is a list whose elements
  are each of one of those types. A reference to an Artifact or Object is
  expressed as an address.
  - *v1.0:* §1.3
- **PROP-2** · MUST · checkable — A required property has a value. A required
  property whose type is a list holds at least one element, unless its
  definition says otherwise.
  - *v1.0:* §1.3
- **PROP-3** · MAY · checkable — A property whose type is a list may hold a
  single element.
  - *v1.0:* §1.3
- **PROP-4** · MUST · checkable — A property name does not contain `.` or `#`
  and does not start with `@`.
  - *Intent:* these characters are the delimiters of an address (section 6).
  - *v1.0:* §1.3

Most defined properties are free text, including required ones. A publisher
must put something in a required property, and so must consider what to say.
Whether what is said meets the property's intent is a matter for judged rules.

## 3. Artifact

An **Artifact** is a data structure published to the Record by a publisher. By
publishing it the publisher takes responsibility for it.

### Properties of every Artifact

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `name` | string | yes | Identifies the Artifact (section 5) |
| `type` | string | yes | The Artifact's type |
| `created` | date-time | yes | The time at which the Artifact was published |
| `published_by` | address | yes | The publisher of the Artifact |
| `specification_version` | string | yes | The version of this specification under which it was published |
| `title` | string | no | A short human-readable label; not constrained |
| `description` | string | no | A prose account |
| `text` | string | no | A free-text body |
| `authors` | list of strings | see ATTR-1 | The author or authors of the content |
| `import_method` | string | see ATTR-2 | How outside content was rendered into the Artifact |
| `produced_by` | address | see ART-4 | An Artifact representing the event that produced this one |
| `groundable` | boolean | no | If false, nothing in the Artifact may be cited as evidence (CONT-4); taken as true if absent |
| `supersedes` | list of addresses | no | Artifacts that this one replaces (`profiles.md`, HIST-7) |
| `supersedes_rationale` | string | see HIST-8 | What this Artifact does with respect to those it supersedes |

A type defined in `types.md` adds its own properties to these.

### Rules

- **ART-1** · MUST · checkable — An Artifact has the properties `name`, `type`,
  `created`, `published_by` and `specification_version`.
  - *Example:* `examples/manuscript_example/vega_data_lane_traces_v1.json`
  - *v1.0:* §1.5
- **ART-2** · MUST · checkable — `published_by` is the address of a publisher
  of the Record.
  - *v1.0:* §1.5
- **ART-3** · MUST · judged — `specification_version` names the version of
  this specification under which the Artifact was constructed.
  - *Intent:* a later reader interprets an older Artifact by the rules it was
    built under, not by the rules then in force.
  - *v1.0:* §1.5
- **ART-4** · MUST · checkable — An Artifact produced by an Analysis has a
  `produced_by` property. The value of `produced_by` resolves to an Artifact
  of type Analysis.
  - *Example:* `examples/manuscript_example/vega_data_myc_relative_protein_v1.json`
  - *v1.0:* §1.5, §2.3, §2.5
- **ART-5** · MAY · checkable — A publisher may publish an Artifact of a type
  not defined in this specification, with any properties and Objects.
  - *v1.0:* §1.5, §2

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

- **OBJ-1** · MUST · checkable — An Object has the properties `name` and `type`.
  - *v1.0:* §1.6
- **OBJ-2** · MUST · checkable — Objects do not nest: an Object does not
  contain another Object.
  - *v1.0:* §1.7
- **OBJ-3** · MUST · checkable — A relationship connects two Objects of the
  same Artifact and has a direction, from source to target.
  - *v1.0:* §1.7, §1.8
- **OBJ-4** · MAY · checkable — A relationship may have properties.
  - *v1.0:* §1.7
- **OBJ-5** · MAY · checkable — An Artifact may contain Objects of types not
  defined in this specification.
  - *v1.0:* §1.6

## 5. Names

Publishers and Artifacts share one namespace. Object names resolve within the
Artifact that contains them.

- **NAME-1** · MUST · checkable — The `name` of a publisher or an Artifact is
  unique among the names of all publishers and Artifacts of the Record.
  - *v1.0:* §1.4, §1.5
- **NAME-2** · MUST · checkable — The `name` of an Object is unique within its
  Artifact.
  - *v1.0:* §1.6
- **NAME-3** · MUST · checkable — The `name` of an Object does not equal the
  name of a property of the Artifact that contains it.
  - *Intent:* the segment after an Artifact name in an address then resolves
    to one thing.
  - *v1.0:* §1.3
- **NAME-4** · MUST · checkable — A `name` does not contain `.` or `#` and
  does not start with `@`.
  - *v1.0:* §1.4, §1.5, §1.6

## 6. Addresses

An **address** is a string that identifies, and enables access to, a thing in
the Record. To **cite** is to use an address in an Artifact to refer to a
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

- **ADDR-1** · MUST · checkable — An address has one of the forms above.
  - *Example:* `examples/manuscript_example/vega_arg_a549_pilot_v1.json`,
    Ground `G1`, whose `citation` is
    `@vega_data_myc_relative_protein_v1.values#csv.row=induced_72h&col=below_floor`
  - *v1.0:* §1.8
- **ADDR-2** · MUST · checkable — An address resolves: it names a publisher of
  the Record, or a thing within the Record.
  - *v1.0:* §1.8
- **ADDR-3** · MUST · checkable — A publisher is addressed by name only. A
  publisher address has no further segments and no schema reference.
  - *v1.0:* §1.8
- **ADDR-4** · MUST · checkable — A relationship and the properties of a
  relationship are not addressable.
  - *v1.0:* §1.8
- **ADDR-5** · MUST · checkable — An address is written in one of two
  positions: as the whole value of a property of type address, or of an
  element of a list of addresses; or inside free text, in Markdown link syntax
  with angle brackets, `[label](<address>)`.
  - *Example:* `examples/manuscript_example/vega_analysis_myc_densitometry_v1.json`,
    property `procedure`
  - *v1.0:* §1.8
- **ADDR-6** · MAY · checkable — Text that looks like an address but is
  written in free text outside that link syntax is not a citation and need not
  resolve.
  - *v1.0:* §1.8
- **ADDR-7** · MAY · checkable — An Artifact may address content within
  itself.
  - *v1.0:* §1.9

Whether an address may point to any Artifact of the Record or only to an
earlier one is a matter for the Record's profile (`profiles.md`, HIST-3).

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
| `location` | string | see ATTR-4 | Where the content is, when stored outside the Artifact |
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

- **CONT-1** · MUST · checkable — A Content Object has the properties
  `description`, `addressing_method` and `groundable`.
  - *Example:* `examples/manuscript_example/vega_data_myc_relative_protein_v1.json`,
    Object `csv`
  - *v1.0:* §1.8.1
- **CONT-2** · MUST · checkable — A schema reference begins with the `name` of
  a Content Object declared by the addressed Artifact. Otherwise the address
  does not resolve.
  - *v1.0:* §1.8.2
- **CONT-3** · MUST · judged — The reference string of a schema reference
  follows the `addressing_method` of the Content Object it names.
  - *v1.0:* §1.8.2
- **CONT-4** · MUST · checkable — In an Artifact whose `groundable` property
  is false, no content is groundable, and no Content Object has `groundable`
  true.
  - *v1.0:* §1.5, §2.1
- **CONT-5** · MUST · checkable — An Artifact of a non-groundable type
  (`types.md`: Analysis, NonGroundable, Message) has `groundable` false.
  - *Intent:* a reader can tell from the type alone that nothing within is
    offered as evidence.
  - *v1.0:* §2.1, §2.5, §2.7, §2.8
- **CONT-6** · MUST · checkable — A publisher is not groundable.
  - *v1.0:* §2.2.4

## 8. Attribution and import

The publisher of an Artifact may or may not be the author of its content. An
Artifact is **imported** when its content originates outside the Record. An
imported Artifact is its publisher's rendering of the source, not a canonical
copy.

- **ATTR-1** · MUST · checkable in part — An Artifact has an `authors`
  property when any of its content is declared groundable (checkable), or when
  its content was authored by anyone other than its publisher (judged).
  Authors need not be publishers of the Record, so the values are strings and
  not addresses.
  - *Example:* `examples/manuscript_example/vega_data_myc_relative_protein_v1.json`
  - *v1.0:* §1.5, §1.10
- **ATTR-2** · MUST · judged — An imported Artifact has an `import_method`
  property.
  - *v1.0:* §1.5, §1.10
- **ATTR-3** · MUST · judged — `import_method` states the query, download,
  conversion or transcription performed, in enough detail that a later reader
  can judge what the rendering may have added or lost.
  - *v1.0:* §1.10
- **ATTR-4** · MUST · checkable in part — Each Content Object of an imported
  Artifact gives the `location` of the content and the `access_method` for
  obtaining or querying it. If the content cannot be accessed, the Content
  Object says so explicitly.
  - *v1.0:* §1.10
- **ATTR-5** · MAY · checkable — A publisher may publish its own Artifact
  derived from a source that another publisher has already imported.
  - *v1.0:* §1.10

## Not yet restated

- From §1.2 of version 1.0: the design principles. They are reasoning, not
  rules, and are held for the paper.
- From §1.3: "Each property defined by this specification declares its value
  type explicitly where it is defined." This is a duty of the specification,
  met by the property tables.
