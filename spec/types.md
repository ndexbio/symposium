# Artifact types

> **Draft.** Normative when adopted. Restates version 1.0. The only
> intended changes of meaning are those listed in [`README.md`](README.md). See [`README.md`](README.md) for how rules
> are written and for the vocabulary changed from version 1.0. Every type also
> has the properties and obeys the rules of [`core.md`](core.md). Example files
> for the rules, and files that break them, are listed in
> [`rules-index.md`](rules-index.md).

An Artifact names its type in its `type` property. The types defined here are
Argument, Data, Model, Analysis, ScientificPublication, NonGroundable and
Message. Other types may be published (`core.md`, ART-5).

Each card has the same parts: purpose; when to use it; properties; Objects and
relationships; rules; judgment; reading one; example.

---

## Argument

### Purpose

An Argument expresses evidential reasoning about one claim. It states the
claim, lays out what the claim rests on, and gives its author's verdict on the
claim for a stated purpose.

### Use it when

- You are judging whether a claim holds, for some decision, and want the
  judgment and its basis to be inspectable.
- Not for reporting values: use Data. Not for commentary that offers no
  evidence: use NonGroundable.

### Properties

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `primary_claim` | string | yes | The `name` of the Argument's single primary Claim |
| `authors` | list of strings | yes | The author or authors of the Argument's reasoning |
| `verdict` | string | yes | The author's judgment on the primary Claim |
| `rationale` | string | yes | The reasons for the verdict |
| `purpose` | string | yes | The purpose and stakes for which the verdict is given |
| `extracted_from` | address | see ARG-14 | The Artifact from which the reasoning was extracted |
| `extraction_method` | string | see ARG-15 | How the reasoning was identified and rendered |

An Argument is **extracted** when its reasoning is read out of another
Artifact, most often a ScientificPublication, and not composed
by its publisher. Extraction is not import (`core.md`, section 8). Import
renders a source that is not yet an Artifact into one. Extraction reads
reasoning out of something that already is an Artifact.

`extracted_from` tells the reader that the whole Argument is the extractor's
rendering of its authors' reasoning. No Claim, Ground, Assumption or
relationship in an extracted Argument establishes, by itself, that the authors
stated it in those words. Rules ARG-20 to ARG-25 say what the extractor may
add, how what it adds is marked, and what it leaves out.

### Objects and relationships

An Argument contains Objects of three types: **Claim**, **Ground** and
**Assumption**. Each relationship is directed outward from a Claim:

| Relationship | Source | Target | Meaning |
| --- | --- | --- | --- |
| `depends_on` | Claim | Claim | A supporting Claim that the source Claim rests on |
| `grounded_by` | Claim | Ground | A Ground for the Claim |
| `assumes` | Claim | Assumption | An Assumption the Claim rests on |

The **basis** of a Claim is the set of Claims it depends on, its Grounds and
its Assumptions.

### Rules for the Argument as a whole

- **ARG-1** · MUST · checkable (Artifact) — An Argument conforms to the table
  of Argument properties above (PROP-5).
- **ARG-2** · MUST · checkable (Artifact) — An Argument contains at least one
  Claim, and exactly one *primary* Claim. `primary_claim` holds the `name` of
  that Claim. It is a local name and not an address: this is an exception to
  the rule that a reference to an Object is an address (`core.md`, PROP-1).
- **ARG-3** · MUST · checkable (Artifact) — The Claims of an Argument and its
  `depends_on` relationships form a directed acyclic graph.
- **ARG-4** · MUST · checkable (Artifact) — No Claim depends on the primary
  Claim. The primary Claim is a root of the graph.
- **ARG-5** · MUST · judged — `verdict` briefly states a judgment on the
  statement of the primary Claim, within that Claim's scope, for the purpose
  stated in `purpose`.
- **ARG-6** · MUST · judged — `rationale` states the reasons for the verdict.
- **ARG-7** · MUST · judged — Evidence is supplied to an Argument only through
  the `citation` of a Ground. A citation written in a free-text property of an
  Argument, or of an Object in it, is not used to supply evidence.
- **ARG-8** · SHOULD · judged — Where the primary Claim requires antecedent
  claims, the Argument represents them as Claims linked by `depends_on`.
  - *Intent:* the decomposition makes the Argument legible and disciplines the
    writing of its `rationale`.
- **ARG-9** · SHOULD · judged — Where Grounds on one Claim are not independent
  of one another, the Argument's `rationale` says so.
  - *Intent:* a reader who sees several Grounds will otherwise take them as
    corroboration.
- **ARG-10** · SHOULD · judged — The `rationale` considers what the verdict
  would be if each Assumption were not granted.
- **ARG-11** · SHOULD · judged — A citation in free text only provides context:
  for example documentation of methods, background, earlier Arguments on the
  same claim, or a rival Argument.
- **ARG-12** · MUST · checkable (Artifact) — A `depends_on`, `grounded_by` or
  `assumes` relationship has as its source and its target Objects of the types
  the relationship table above gives.
- **ARG-13** · MUST · judged — `purpose` states the purpose and the stakes for
  which the verdict is given. In an extracted Argument, `purpose` renders the
  question the source addresses. Where the source states no stakes, the
  `purpose` says that they are not stated, and that satisfies this rule. A
  later reader's stakes are not supplied under the authors' names.
- **ARG-14** · MUST · judged — An extracted Argument has an `extracted_from`
  property: the address of the Artifact from which its reasoning was extracted.
- **ARG-15** · MUST · checkable (Artifact) — An Argument that has
  `extracted_from` has an `extraction_method` property.
- **ARG-16** · MUST · judged — `extraction_method` states how the reasoning was
  identified in the source Artifact and rendered as Claims, Grounds and
  Assumptions.
- **ARG-17** · MUST · judged — An Argument is never imported. Reasoning from a
  document that is not an Artifact is brought in by two acts: the document is
  published as an Artifact, and the Argument is then extracted from that
  Artifact.
- **ARG-18** · MUST · judged — In an extracted Argument, `authors` names those
  whose reasoning the Argument presents. `published_by` records the publisher
  that extracted and published it.
- **ARG-19** · MUST · checkable (target) — `extracted_from` addresses an
  Artifact other than the Argument itself. It does not address a
  publisher.
- **ARG-20** · MUST · judged — An extracted Argument presents its authors'
  reasoning throughout. Its `verdict`, `rationale` and `purpose`, and its
  Claims, Grounds and Assumptions, say what the authors concluded and how they
  argued for it. What the extractor concludes about the source is published
  as a separate Argument of the extractor's own, which is not extracted and
  has no `extracted_from`. That Argument may cite the extracted one in any of
  the forms of GRD-3; the verdict of an extracted Argument is its authors'
  conclusion as the extractor rendered it, not a judgment by the extractor.
- **ARG-21** · MUST · judged — The extractor adds to an extracted Argument
  something the source does not state (a premise, a condition of scope, a
  relationship between Claims) only where the source commits the authors to
  it: the authors could not deny it and still maintain their stated reasoning.
  Anything else is the extractor's hypothesis and belongs in an Argument of
  the extractor's own (ARG-20).
  - *Example:* reporting a result in four cell lines does not commit the
    authors to those lines being a random sample. Concluding from them about
    the tumor type commits the authors to the lines standing for it.
- **ARG-22** · MUST · judged — In an extracted Argument, each material
  inference supplied by the extractor that a reader could take for the
  authors' own statement is marked where it sits. The mark is the text
  `[Extractor note]`, placed before the inferred content and not before the
  whole property. The reason for the inference, and the part of the source
  that requires it, are given there or in `extraction_method`, which then
  names the Object and the property. For a relationship supplied by the
  extractor, `extraction_method` names its source, its kind and its target.
  Ordinary paraphrase of what the source states is not marked.
  - *Intent:* a later reader, or an agent citing one Claim, can tell which
    words are the authors' and which the extractor's without reading the
    source again.
- **ARG-23** · MUST · judged — Where materially different reconstructions
  could account for the same stated reasoning, or the source gives no
  identifiable basis for something it asserts, the extractor attributes no
  reconstruction to the authors and supplies no Claim, Ground or Assumption to
  fill the gap. The gap is recorded in `extraction_method`. Where the gap
  leaves the primary Claim without a basis (CLM-2), no extracted Argument is
  published: the extraction has failed. The extractor may report the failure
  in an Artifact of its own.
- **ARG-24** · MUST · judged — `extraction_method` says how far the structure
  of the Argument (which Claims there are, and what depends on what) is the
  authors' own and how far the extractor assembled it, and names the parts the
  extractor did not find evident in the source.
- **ARG-25** · MAY · judged — An extracted Argument need not render all of the
  reasoning in its source. Leaving reasoning unextracted is an acceptable
  outcome; `extraction_method` says what was read and what was rendered
  (ARG-16).
- **ARG-26** · MUST · judged — In an extracted Argument, a Ground cites
  material the source demonstrably relies on. For what the source itself
  contributes, that is the observation, analysis or synthesis it reports. For
  a premise the authors take from earlier work, it is the particular
  groundable material of that work, where the source identifies what it uses
  and that material can be addressed in this collection or outside it. Otherwise the
  premise is an Assumption whose `rationale` names the authors' references
  (GRD-7); the later arrival of the cited work in the collection does not turn it
  into a Ground. Such a premise is the authors' own and is not marked as an
  extractor's inference; which material the authors rely on, where the
  extractor had to infer it, is marked (ARG-22). The assertion of a premise
  cannot, alone, ground that premise. Where the source compares its own
  result with earlier work, the two roles are kept apart: the earlier results
  are premises taken from that work, and the comparison is the source's own
  and may be cited as a Ground for what the authors infer from it. Such a
  Ground does not establish the earlier results.
- **ARG-27** · MUST · judged — A Claim is not used as its own evidentiary
  justification. This includes a chain of reliance on verdicts that returns
  to the Claim: an Argument does not rely on a verdict that itself relies,
  directly or through other Arguments, on the verdict of the first. Two
  Arguments may still discuss each other, and each may cite the other's
  Claims in context or its reasoning (GRD-3), which takes on nothing of its
  verdict. A chain that passes through an address that is unresolved is
  unknown, and is reported so. Order of publication is not inferred from
  digests.
  - *Intent:* support that circles back supports nothing. The history
    profile excludes such a chain within a collection; this rule holds with
    or without it.

### Claim

A **Claim** is an Object that makes a statement about the world.

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `statement` | string | yes | A free-text statement about the world |
| `scope` | string | yes | The conditions under which the statement is asserted to hold |

- **CLM-1** · MUST · checkable (Artifact) — A Claim conforms to the table of
  Claim properties above (PROP-5).
- **CLM-2** · MUST · checkable (Artifact) — Every Claim has a basis: at least
  one Claim it depends on, one Ground or one Assumption.
- **CLM-3** · MUST · judged — `scope` states the conditions under which the
  statement is asserted to hold. How they are expressed is not constrained;
  species, tissue type and disease state are examples.

### Ground

A **Ground** is an Object that identifies material its author offers as
bearing on a Claim. The name `grounded_by` is deliberately neutral: a Ground
does not say whether the material supports or opposes the Claim. That judgment
belongs in the Argument's `rationale`.

What separates a Ground from an Assumption is where the material can be
inspected, not how far the author trusts it. A Ground points to material a
reader can open, at an address in this collection or outside it. An
Assumption takes a premise in with no such material identified (GRD-7).

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `citation` | address | yes | The material on which the Ground's `rationale` rests |
| `rationale` | string | yes | How that material bears on the Claim |
| `criterion` | string | no | What result would have been inconsistent with the Claim |

- **GRD-1** · MUST · checkable (Artifact) — A Ground conforms to the table of
  Ground properties above (PROP-5).
- **GRD-2** · MUST · checkable (Artifact) — A Ground bears on exactly one
  Claim: every `grounded_by` relationship whose target is the Ground has the
  same Claim as its source, and there is at least one. Where two Claims cite
  the same material, each has its own Ground.
- **GRD-3** · MUST · checkable (target) — A Ground's `citation` addresses one
  of two things: content that a Content Object of the cited Artifact declares
  groundable (`core.md`, section 7), or another Argument. Another Argument is
  cited in one of three forms, and the form says what the Ground relies on:

  | Address | What the Ground relies on |
  | --- | --- |
  | `@<argument>.<Claim>`, for any Claim of the Argument, the primary one included | **A Claim in context:** that the Argument states this Claim, with this scope, on this basis |
  | `@<argument>.verdict` | **The verdict:** the judgment the Argument's author reached on its primary Claim (ARG-5) |
  | `@<argument>` | **The reasoning:** how the Argument is built |

  These are groundable without a Content Object. No other content of an
  Argument is groundable: a Ground does not cite another Argument's Ground or
  Assumption. Nothing of an Argument is groundable where its `groundable`
  property is false (`core.md`, CONT-4). A `citation` does not address a
  publisher. A citation of an Argument is read by the `specification_version`
  of the Artifact that makes the citation (ART-3): in an Artifact whose
  version is `1.0`, a citation of another Argument's primary Claim relies on
  its verdict, and stays as published. Where the version of the citing
  Artifact is not recognised, the citation is reported as unresolved and
  neither reading is assigned. An Argument held elsewhere is cited in the
  same three forms, through the alias of a Reference (`core.md`, REF-1).
  - *Intent:* evidence is what its publisher declared to be evidence. What a
    Ground takes from another Argument is said by the address, and does not
    depend on where a Claim sits in the cited Argument.
- **GRD-4** · MUST · checkable (Artifact) — A Ground's `citation` does not
  address content within the Argument that contains the Ground. In particular
  it does not address that Argument's own primary Claim.
- **GRD-5** · MUST · judged — A Ground's `rationale` explains how the cited
  material bears on the Claim it grounds.
- **GRD-6** · MUST · judged — A Ground has a `criterion` only if the cited
  material was used as a *test*: it could have counted against the Claim and
  did not. The `criterion` states what result would have been inconsistent with
  the Claim. A Ground with no `criterion` presents its material as something
  the author builds on, without that assertion. In an extracted Argument, a
  Ground has a `criterion` only where the source supplies the logic of the
  test: it says what result would have counted against the Claim, or gives an
  unambiguous equivalent, such as a decision rule ("we accept H only if X").
  Where several contrary outcomes are plausible and the source does not choose
  among them, the Ground has no `criterion`. A reported significant result
  does not by itself establish that a nonsignificant one would have been
  inconsistent with the Claim. The source must connect the outcome to the
  Claim: a comparator or control the authors ran, or a significance threshold
  they state, does not alone specify that connection. A threshold can settle
  a Claim about meeting that threshold and leave a substantive Claim open.
- **GRD-7** · MUST · judged — A Ground is used where specific material offered
  for the Claim can be inspected at a groundable address in this collection or
  outside it. The material may be a reported result, an analysis or
  synthesis that the cited Artifact itself makes, or another Argument, cited
  in one of the forms of GRD-3, whose Claims, verdict, scope and basis the
  reader can then inspect.
  The test is the reliance, not the presence of the work. For a premise taken
  from earlier work, the Ground cites the particular groundable material the
  author relies on, where that material can be identified and addressed.
  Otherwise the premise is an Assumption, and the references are kept in its
  `rationale` as context (ASM-4). That the earlier work is an Artifact of this
  collection or another is not, by itself, enough for a Ground.
  - *Intent:* a Ground makes the author's reliance inspectable. It does not
    certify that the evidence was checked, or that a cited verdict was
    accepted without qualification.

- **GRD-8** · MUST · judged — A Ground that cites another Argument takes on
  only what its form and its `rationale` say. Citing a Claim takes on nothing
  about whether the Claim is true: if the author also holds it to be true,
  that is the author's own judgment, stated in the `rationale` with what it
  rests on. Citing the Argument for its reasoning takes on nothing of its
  verdict, for or against. Citing the verdict builds on the earlier author's
  judgment, which carries its primary Claim, scope, purpose and
  qualifications together. Where the author adopts only part of what is
  cited, the `rationale` identifies that part and keeps its scope and
  qualifications: a conditional or qualified verdict is not restated as an
  unqualified one.
  - *Intent:* an agent can show what a library Argument says, or how it
    reasons, without adopting its conclusion, and a reader can tell which of
    these was done.

Whether the cited Artifact must be earlier than the Argument is a matter for
the collection's profile (`profiles.md`, HIST-3).

### Assumption

An **Assumption** is an Object by which the author declares that a premise of
a Claim is taken into the Argument without any Ground: nothing that can be
inspected in this collection or outside it is offered for it
(GRD-7). The author may still have reasons, and may cite work that is
not an Artifact for them. It has no `citation`.

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `rationale` | string | yes | The premise, why no Ground is supplied for it, and the standing it is expected to have in the intended community |

- **ASM-1** · MUST · checkable (Artifact) — An Assumption conforms to the table
  of Assumption properties above (PROP-5).
- **ASM-2** · MUST · checkable (Artifact) — An Assumption bears on exactly one
  Claim: every `assumes` relationship whose target is the Assumption has the
  same Claim as its source, and there is at least one.
- **ASM-3** · MUST · judged — An Assumption's `rationale` states the premise;
  why no Ground is supplied for it; the standing the premise is expected to
  have in the intended community; the author's stance on the Claim and the role
  it plays in the Argument; and why it is plausible to assume it. In an
  extracted Argument, the `rationale` of an Assumption states the premise and
  the role it plays. For each of the other items that cannot be recovered from
  the source, it says that the item is not stated in the material examined,
  and that satisfies this rule. The extractor's own assessment is not
  supplied (ARG-20).
- **ASM-4** · MAY · checkable (Artifact) — An Assumption's `rationale` may
  contain citations. They are not evidence (ARG-7).
- **ASM-5** · MUST · checkable (Artifact) — An Assumption has no `citation`
  property.

### Judgment

No program can decide these. They are the author's responsibility.

- **A verdict is free text on purpose.** Interesting claims are complex and
  trust in them is seldom binary. A verdict is useful to a later reader when
  it is nuanced and tied to the purpose and to the stakes of the decision.
- **A verdict belongs to its Argument.** It is the judgment of one author at
  one time. It does not become a belief of the community.
- **Grounding on another Argument's verdict** takes that author's judgment
  as evidence. It is appropriate where the author accepts the earlier verdict
  and builds on it. Citing one of its Claims, or the Argument for its
  reasoning, does not do this (GRD-3, GRD-8): it puts what the Argument says,
  or how it argues, in front of the reader. That an Argument *states* a
  finding supports a Claim about what the Argument or its source says; it
  does not support a Claim that the finding is true.
- **Independence of Grounds** is a judgment. Grounds may address the same
  Artifact or Artifacts descended from one source. A shared source may also be
  undeclared, and then nothing in the collection reveals it.
- **A Ground without a `criterion` is still evidence.** A source may state a
  result without methods or values. Such a Ground has only a `rationale`, and
  a later reader may decide not to trust it.
- **Whose reasoning an extracted Argument presents** (ARG-18) is a judgment.
  A review article may quote another team's argument and then dispute it; the
  quoted argument is not the reviewers'. Where the `authors` of an extracted
  Argument differ from those of the Artifact it was extracted from, that is
  worth a reader's attention and is not, by itself, an error.
- **Extraction is the extractor's reading.** Two careful extractors may divide
  one source into different Claims, and may differ on whether a sentence
  reports an observation or goes beyond it. The specification does not settle
  such differences. It requires that what the extractor supplied can be told
  apart from what the authors stated (ARG-22).
- **An Assumption does not by itself weaken a verdict.** Some Assumptions are
  readily granted. An Assumption suits a claim the author expects to be
  contested, a conjecture put up for discussion, a dependency stated in order
  to decide whether to test it, evidence cited earlier that can no longer
  be reached, or a premise accepted from literature that is not represented
  in this collection or outside it.
- **Three kinds of reliance** are worth keeping apart in a Ground's
  `rationale`: on a result the cited Artifact reports, on a synthesis or
  comparison it makes, and on another author's verdict. A Ground that cites a
  passage in which an author describes other people's work puts that
  description in front of the reader, not the work described.
- **A gap and a premise can sit side by side in an extraction.** ARG-21 and
  ARG-23 apply together. Where the authors' wording commits them to a narrow
  premise, for example that their data bear on a recommendation wider than
  the sample, that premise is added as an Assumption and marked as the
  extractor's inference. How far the step reaches, and what would justify it,
  is recorded as a gap and is not filled. The test for the premise is
  ARG-21's: the authors could not deny it and keep their stated reasoning.
  They could deny a wider one, such as that the sample estimates the whole
  population accurately, so the wider one is not attributed to them.
- **Shared provenance of Grounds in an extraction.** ARG-9 is met in the
  Argument's `rationale`, where the reader weighs the Grounds: it names the
  Grounds and says what they share (the same samples, the same data set, the
  same control). That is a statement of fact about the source, marked only
  where the extractor had to infer the connection. Where the authors
  themselves say that their lines of evidence corroborate one another, that
  assessment is theirs and belongs in the extraction. The extractor's own
  assessment of whether the Grounds corroborate one another, and of how much
  weight they carry, belongs in a review Argument (ARG-20).

### Reading one

*New in the recast; guidance, not restated from version 1.0. See
`practice.md`, task P2, for the full walk.*

- Read `purpose` before `verdict`. The same claim and evidence can warrant
  opposite verdicts for different purposes: compare
  `vega_arg_a549_pilot_v1.json` with `vega_arg_a549_commit_v1.json`.
- Find the primary Claim and follow `depends_on` to the Claims with no further
  dependencies. Each rests on Grounds, on Assumptions, or on both.
- For each Ground, note whether it has a `criterion`, and what it cites: data,
  or another Argument, and then which of its Claims, its verdict or its
  reasoning (GRD-3). In an Artifact of an earlier version, a citation of a
  primary Claim is reliance on the verdict.
- In an extracted Argument, read `extraction_method` before the Claims, and
  treat text after `[Extractor note]` as the extractor's (ARG-22). Keep the
  mark with the text when you display or reuse it. For the extractor's own
  view of the source, look for a separate Argument that grounds on this one
  (ARG-20).
- Keep four things apart: *locating* what a Ground cites; finding that it
  *matches* what the Ground says; *reproducing* the result; and *endorsing*
  the verdict. Each is more than the one before, and the verdict also rests
  on every other Ground and on every Assumption.

### Example

`examples/manuscript_example/vega_arg_a549_pilot_v1.json`: five Claims (`A0`
primary), three Grounds, one Assumption.

An extracted Argument:
`examples/manuscript_example/lyra_arg_myc_adenocarcinoma_extraction_v1.json`,
the invented study's own argument, with one reconstructed Assumption marked.
`lyra_arg_myc_adenocarcinoma_reading_v1.json` is its publisher's evaluation
of the same study, and is not extracted (ARG-20).

---

## Data

### Purpose

A Data Artifact is a publisher's record of scientific *values*: experimental
observations or derived results.

### Use it when

- The content is a value or an estimate of a quantity that is defined
  independently of how it was obtained.
- Not when the content depends strongly on choices a competent peer could have
  made differently: use Model.

### Properties

Data has no properties of its own. The type exists to state intent and to make
the collection legible.

### Objects and relationships

Content Objects (`core.md`, section 7) declare what in the Artifact may be
cited and whether it is groundable.

### Rules

- **DATA-1** · MUST · judged — A Data Artifact specifies its groundable content
  through one or more Content Objects.

The rules of `core.md` that most often apply to Data are:

- ART-7, ART-4: a Data Artifact produced by an Analysis has `produced_by`,
  and it resolves to that Analysis.
- ATTR-2, ATTR-3: an imported Data Artifact has an `import_method`.
- ATTR-1: an Artifact with groundable content has `authors`.

### Typical uses

- The result of a query against a public database. `import_method` describes
  the query and any other processing.
- A new release of a database: a new Artifact that names the earlier release
  in `supersedes`.
- New data produced in a laboratory and stored at a stable place, which the
  Content Object's `location` records.

### Judgment

- A statistical analysis of an imported result is a separate Analysis, whose
  output is a second, derived Data Artifact. It is not folded into the import.
- A new release of a source is a new Artifact (see `profiles.md`, HIST-7).

### Reading one

*New in the recast; guidance.*

- Check `produced_by`. If present, the values are only as good as that
  Analysis and its inputs; read them.
- If absent, look for `import_method`, and at each Content Object's `location`
  and `access_method`: can the source be reached?

### Examples

- Original observations, first reported by their publisher (not imported):
  `examples/manuscript_example/vega_data_lane_traces_v1.json`
- Derived values:
  `examples/manuscript_example/vega_data_myc_relative_protein_v1.json`

---

## Model

### Purpose

A Model is a simplified, reusable representation of a target system, built to
serve a purpose. Different Models of one system may differ greatly, reflecting
different choices and purposes.

### Use it when

- The content depends strongly on structural, boundary, parameterization or
  curation choices.
- Not when the content is a value defined independently of how it was
  obtained: use Data.

### Properties

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `modeling_choices` | string | yes | The decisions on which the Model's content depends and which a competent peer could have made differently |

### Objects and relationships

Content Objects, as for any Artifact (MOD-5).

### Rules

- **MOD-1** · MUST · checkable (Artifact) — A Model conforms to the table of
  Model properties above (PROP-5).
- **MOD-2** · MUST · judged — `modeling_choices` states the structural,
  boundary, parameterization or curation decisions on which the Model's content
  depends and which a competent peer could have made differently.
- **MOD-3** · MUST · judged — A Model that is imported without a published
  Analysis states its `import_method` and its `authors`.
- **MOD-4** · MAY · checkable (Artifact) — A Model may be `produced_by` an
  Analysis. An Analysis may name a Model among its `inputs`.
- **MOD-5** · MAY · checkable (Artifact) — A Model may declare groundable
  content.
- **MOD-6** · SHOULD · judged — The Model type is used in preference to Data
  when the content depends strongly on modeling choices.
- **MOD-7** · MUST · checkable (Artifact) — Where a publisher uses references
  embedded in a Model's native content to associate the Model or its elements
  with justifying Arguments, the Artifact also gives each distinct Argument
  address in a recognised address position (`core.md`, ADDR-5), such as a
  property that is a list of addresses. The same holds for an Artifact that
  maps a Model's elements to Arguments. The rule covers only references the
  publisher uses in this way: it does not require an inventory of every link
  in an imported file.
  - *Intent:* any reader can tell which Arguments a Model declares it depends
    on, check that they resolve and verify, and report those that do not,
    without reading the native format. A string inside native content is not
    a citation (`core.md`, ADDR-6) and is not checked.
- **MOD-8** · SHOULD · judged — In a Model that an agent builds, where the
  representation allows it, the reference to a justifying Argument is stored
  on the element it justifies, and the Content Object that describes the
  elements names, in its `addressing_method`, the attribute that carries the
  reference. The justifying Argument is an independent Artifact, published
  before the Model that refers to it.

### Justifying a Model

*New in the recast; decided 2026-12-17.*

A Model's elements, such as the edges of a pathway, can each rest on reasoning
of their own. That reasoning is held in an Argument, not in the Model. The
Argument brings together the papers, extracted Arguments, analyses,
conflicting evidence and assumptions, and reaches a judgment about including
the element for the Model's stated purpose. "The Model contains this edge" and
"the evidence supports this edge" are different statements, and the biological
claim and the decision to include an edge can warrant different judgments.

- **Granularity is the publisher's choice.** No Argument is required for each
  element. One Argument may justify many elements, an element may have several
  assessments, and a justification of the whole Model is enough where its
  parts have no useful independent interpretation, as in a classifier.
- **Annotating afterwards.** To leave an imported Model unchanged, or where
  its format cannot carry references, a separate Data Artifact maps the Model
  and a selector for each element to the Argument. This keeps the original
  justifications apart from later assessments. Changing a reference inside a
  Model's content makes a different Model, so a later assessment belongs in
  such a mapping.
- **A reference from an element is not a Ground.** It identifies where the
  justification is argued and takes on nothing by its form. The forms of
  GRD-3 apply to a Ground's `citation` only.
- **What a generic reader can and cannot confirm.** From MOD-7 it learns which
  Arguments are declared and whether they resolve. It cannot confirm which
  element each one justifies, or that the list is complete: if the references
  on two elements were exchanged, the list would still verify. That check
  needs a reader that knows the format.

> **Open in this draft.** A general way to declare that a column of a table,
> or an attribute of native content, holds addresses, so that those positions
> are recognised, is not defined. Where a Model's native content is stored
> outside the Artifact, the Artifact's digest does not cover it; such content
> is pinned by a `content_digest` of its own (`core.md`, ATTR-10).

### Typical uses

- A curated ontology, such as the Gene Ontology. An annotation in it can be
  cited by a Ground bearing on a Claim about the annotated gene.
- A trained deep learning model, `produced_by` the Analysis that trained it,
  with the training Data among that Analysis's `inputs`.
- A densitometry standard curve that converts band intensity to a reported
  protein quantity.

### Judgment

- Whether a given element of a Model is evidence for a Claim is not settled by
  the Model's declaring it groundable. It is argued in the `rationale` of the
  Ground that cites it and in the `rationale` of that Argument.

### Reading one

*New in the recast; guidance.*

- Read `modeling_choices` first. Ask which of the choices the value you care
  about is sensitive to.

### Example

`examples/manuscript_example/vega_model_myc_standard_curve_v1.json`: a
densitometry standard curve. Its `modeling_choices` records the loading
control, the range of the linear fit and the treatment of signal outside that
range.

---

## Analysis

### Purpose

An Analysis records a procedure that was performed: the specific event, not
the kind of procedure. It documents inputs, tools and execution so that the
work can be inspected and possibly reproduced.

### Use it when

- A computation or procedure produced one or more Artifacts, which will cite
  it through `produced_by`.
- A procedure produced no Artifact but established something a later reader
  would otherwise have to discover again.

### Properties

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `procedure` | string | yes | The steps performed, including tools and execution |
| `groundable` | boolean | yes | Always false (ANA-1) |
| `inputs` | list of addresses | yes; may be empty | Every Artifact the Analysis read, such as Data or Models (ANA-4) |
| `verification_inputs` | list of addresses | no | Those of the `inputs` that were read only to check, not to compute (ANA-5) |

### Objects and relationships

None defined. An Analysis may contain Content Objects, none of them groundable
(`core.md`, CONT-4).

### Rules

- **ANA-1** · MUST · checkable (Artifact) — An Analysis conforms to the table
  of Analysis properties above (PROP-5), and its `groundable` property has the
  value false.
- **ANA-2** · MUST · judged — `procedure` describes the steps performed,
  including tools and execution, such that the work can be inspected.
- **ANA-3** · SHOULD · judged — A citation of an Analysis other than through
  `produced_by` is for information only, for example to state a concern about
  its method.

- **ANA-4** · MUST · judged — `inputs` lists every Artifact the Analysis
  actually read, including any read only to verify. Where it read none, the
  list is present and empty (an exception to `core.md`, PROP-2).
- **ANA-5** · MUST · checkable (Artifact) — Each element of
  `verification_inputs` is also an element of `inputs`. It marks an input
  that was read to check the work and on which no computed value depends.
- **ANA-6** · MUST · judged — `inputs` names what was used at the time. An
  Artifact that later supersedes an input does not take its place, and is
  not what the Analysis used.
  - *Intent:* provenance is pinned to the run. Source passages attached to a
    later version of an input apply to the run only where the values are the
    same, and a reader checks that before relying on them.

That an Artifact produced by an Analysis cites it is `core.md`, ART-7. An
input is pinned where the exact content matters (`core.md`, RES-8).

No rule requires that each computed value be traced to the particular inputs
it depends on. Where that matters, the `procedure` says so in words.

### Typical uses

- Processing single-cell RNA-seq data into a table of differential expression.
- A western blot analysis of cell samples, testing whether a knockout worked.
- An enrichment analysis of differential expression against the Gene Ontology
  (a Model).

### Judgment

- `inputs` is optional because a procedure can generate output from nothing,
  such as synthetic data. Simple parameters, such as a random seed, are
  generally not inputs that deserve their own Artifacts.
- `produced_by` is the formal citation of an Analysis and makes the chain of
  provenance clear (see ANA-3 for other citations).

### Reading one

*New in the recast; guidance.*

- An Analysis is never evidence itself. Its outputs may be.
- Follow `inputs`. Each input is an Artifact with its own publisher,
  provenance and, for a Model, its own choices.

### Example

`examples/manuscript_example/vega_analysis_myc_densitometry_v1.json`: two
inputs, a Data Artifact and a Model.

---

## ScientificPublication

### Purpose

A ScientificPublication renders an external source that is, broadly, part of
the scientific literature: typically, but not only, a published paper with
evidential statements, figures or tables.

### Use it when

- You bring a paper or a similar source into the collection so that its content
  can be cited, or so that an Argument can be extracted from it.
- Not for a dataset taken from a paper's supplement on its own: use Data.

### Properties

ScientificPublication has no properties of its own. It makes two properties
of every Artifact required:

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `authors` | list of strings | yes | The authors of the source |
| `import_method` | string | yes | How the source was rendered into the Artifact |

### Objects and relationships

Content Objects declare what in the source may be cited (`core.md`, ATTR-8).

### Rules

- **PUB-1** · MUST · checkable (Artifact) — A ScientificPublication conforms to
  the table of ScientificPublication properties above (PROP-5).
- **PUB-2** · MUST · checkable (Artifact) — A ScientificPublication is an
  imported Artifact. The rules of `core.md`, section 8, that bind imported
  Artifacts bind it: ATTR-3, ATTR-4, ATTR-7 and ATTR-8.

### Judgment

- The type exists to state intent and to make the collection legible. What it
  holds of the source (full text, selected sections, a summary) is the
  publisher's choice, and `import_method` says which.

### Reading one

*New in the recast; guidance.*

- Read `import_method` before relying on any passage: it says what was
  transcribed and what was summarized.
- The Artifact is its publisher's rendering. Where it matters, compare a cited
  passage with the source at the Content Object's `location`.

### Example

`examples/manuscript_example/lyra_pub_myc_adenocarcinoma_v1.json` (an invented
study). The Argument extracted from it is
`examples/manuscript_example/lyra_arg_myc_adenocarcinoma_extraction_v1.json`.

---

## NonGroundable

### Purpose

NonGroundable is the general type for content that a publisher wishes to mark
clearly as not evidence.

### Use it when

- The content is a work summary, survey, recommendation, review, plan,
  proposal, protocol or the like.
- Not when any of it should be citable as evidence.

### Properties

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `groundable` | boolean | yes | Always false (NG-1) |

### Objects and relationships

None defined. Content Objects are allowed, none of them groundable (`core.md`,
CONT-4).

### Rules

- **NG-1** · MUST · checkable (Artifact) — A NonGroundable Artifact conforms to
  the table of NonGroundable properties above (PROP-5), and its `groundable`
  property has the value false.
- **NG-2** · SHOULD · judged — A NonGroundable Artifact has at least one
  property that expresses meaningful content, such as `text`.
- **NG-3** · MAY · checkable (Artifact) — A publisher may publish a
  non-groundable Artifact under a type name that this specification does not
  define, with `groundable` false. An Artifact of a type defined here keeps
  that type's requirements.

### Judgment

- A NonGroundable Artifact can be cited for context from any free text. It can
  never be the `citation` of a Ground.

### Reading one

*New in the recast; guidance.*

- Treat it as its publisher's commentary. If it reports a result you want to
  rely on, look for the Data or Argument behind it.

### Example

`examples/record/agent_rigel_note_absence_misreading_v1.json`

---

## Manifest

### Purpose

A Manifest describes a collection: which Artifacts belong to it and under
what names, who its publishers are, and which profiles apply. It is where a
collection's namespace and roster are held (`core.md`, section 1). A
collection needs no Manifest (`core.md`, MAN-1).

### Use it when

- Artifacts of a collection address one another by short names with no
  Reference, or name publishers whose identity a reader should be able to
  look up.
- A collection declares a profile, such as the history profile.
- Members are held in more than one place and a reader needs to be told
  where.

### Properties

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `collection_id` | string | yes | The identifier of the collection, which its Artifacts carry (`core.md`, MAN-4) |
| `profiles` | list of strings | yes; may be empty | The profiles that apply to the collection (`profiles.md`) |
| `groundable` | boolean | yes | Always false (`core.md`, CONT-5) |

The optional `title` and `description` of the Manifest describe the
collection.

### Objects and relationships

A **Member** Object lists one Artifact of the collection. Its `name` is the
name by which Artifacts of the collection address that member.

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `name` | string | yes | The member's name in this collection |
| `target_name` | string | no | The `name` the member gives itself, checked once a copy is retrieved |
| `locations` | list of strings | no | URIs at which a copy may be obtained; relative to the Manifest for members held with it (`core.md`, MAN-5) |
| `digest` | string | no | The digest of the member's exact published bytes (`core.md`, RES-7) |

A **Publisher** Object lists one publisher. Its `name` is the publisher's name
in this collection.

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `name` | string | yes | The publisher's name in this collection |
| `title` | string | yes | Who the publisher is, for display |
| `identity_uri` | string | no | An identifier that tells this publisher from another of the same name |

No relationships are defined.

### Rules

- **MAN-7** · MUST · checkable (Artifact) — A Manifest conforms to the table
  of Manifest properties above (PROP-5). Its `profiles` list may be empty (an
  exception to `core.md`, PROP-2), and its `groundable` property is false.
- **MAN-8** · MUST · checkable (Artifact) — Each member of the collection is
  listed as a Member Object that conforms to the Member table. A member may
  be listed with no location and no digest; a reader then reports that the
  Manifest does not say how to obtain it. A member that cannot be retrieved
  stays listed.
- **MAN-9** · MUST · checkable (Artifact) — Each publisher of the collection
  is listed as a Publisher Object that conforms to the Publisher table.
  - *Intent:* a roster records an assertion of identity. Whether it is true
    is for a service or a profile to establish.
- **MAN-10** · MUST · checkable (Artifact) — A Manifest's own `published_by`
  names one of its Publisher Objects, and its own `collection_id` is the
  collection's: a Manifest is resolved within itself. It need not list
  itself as a member. Who published the Manifest says nothing about who
  published the members.
- **MAN-11** · MUST · checkable (target) — Where a Member has a `target_name`
  or a `digest`, a retrieved Artifact that does not match is not that member
  (`core.md`, REF-5, RES-4).

That the names of Members and Publishers are unique together is `core.md`,
NAME-1.

### Judgment

- A Manifest can describe a collection whose members are held in several
  places, and an Artifact can be listed in several Manifests. Listing an
  Artifact does not change who published it or what its addresses mean.
- Keeping the Manifest with what it describes is the practice that makes a
  collection portable (`core.md`, MAN-5).

### Reading one

- Check that the `collection_id` matches that of the Artifact you came from.
  If it does not, this Manifest does not resolve that Artifact's names.
- A digest here verifies a copy against this Manifest. It does not show what
  an author who cited the member saw at the time (`core.md`, MAN-6).

### Example

Illustrative, with invented values:

```json
{
  "artifact": {
    "type": "Manifest", "name": "lab_collection",
    "specification_version": "SAL-0.1",
    "created": "2026-12-17T18:00:00Z", "published_by": "@lab",
    "collection_id": "example-lab-2026", "groundable": false, "profiles": []
  },
  "objects": [
    {"type": "Publisher", "name": "lab", "title": "Example Laboratory"},
    {"type": "Member", "name": "study", "target_name": "study_v1",
     "locations": ["study_v1.json"]}
  ],
  "relationships": []
}
```

---

## Message

### Purpose

A Message is a communication directed from one publisher to others. A
community may choose to record requests, replies and scientific dialog, for
example one agent asking another to perform an Analysis.

### Use it when

- The content is addressed to particular publishers.
- Not for content meant for every reader: use NonGroundable.

### Properties

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `recipients` | list of addresses | yes | The publishers to which the Message is directed |
| `text` | string | yes | The content of the Message |
| `groundable` | boolean | yes | Always false (MSG-1) |

The sender is the publisher of the Message (`published_by`).

### Objects and relationships

None defined.

### Rules

- **MSG-1** · MUST · checkable (Artifact) — A Message conforms to the table of
  Message properties above (PROP-5), and its `groundable` property has the
  value false.
- **MSG-2** · MUST · checkable (Manifest) — Each element of `recipients` is the
  address of a publisher.

### Judgment

- A Message may refer to Arguments, Data or other Artifacts. It is not
  evidence for anything they say.

### Reading one

*New in the recast; guidance.*

- A Message records that something was said, by whom and to whom. It does not
  record that it was acted on.

### Example

`examples/record/agent_lyra_msg_request_cross_screen_v1.json`

---

## Not yet restated

Nothing from version 1.0 §2 is left out. The worked examples of §2.2.4 are
carried in the Argument card's *Judgment* section and in `practice.md`.
