# Artifact types

> **Draft, pilot stage.** Normative when adopted. Restates version 1.0 without
> intending any change of meaning. See [`README.md`](README.md) for how rules
> are written and for the vocabulary changed from version 1.0. Every type also
> has the properties and obeys the rules of [`core.md`](core.md).

An Artifact names its type in its `type` property. The types defined here are
Argument, Data, Model, Analysis, ScientificPublication, NonGroundable and
Message. Other types may be published (`core.md`, ART-5).

Each card has the same parts: purpose; when to use it; properties; Objects and
relationships; rules; judgment; reading one; example; refusals.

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
| `primary_claim` | address | yes | The Argument's single primary Claim |
| `authors` | list of strings | yes | The author or authors of the Argument's reasoning |
| `verdict` | string | yes | The author's judgment on the primary Claim |
| `rationale` | string | yes | The reasons for the verdict |
| `purpose` | string | yes | The purpose and stakes for which the verdict is given |
| `extracted_from` | address | see below | The Artifact from which the reasoning was extracted |
| `extraction_method` | string | see below | How the reasoning was identified and rendered |

Extraction is not yet restated; see the end of this file.

### Objects and relationships

An Argument contains Objects of three types: **Claim**, **Ground** and
**Assumption**. Each relationship is directed outward from a Claim:

| Relationship | Target | Meaning |
| --- | --- | --- |
| `depends_on` | Claim | A supporting Claim that the source Claim rests on |
| `grounded_by` | Ground | A Ground for the Claim |
| `assumes` | Assumption | An Assumption the Claim rests on |

The **basis** of a Claim is the set of Claims it depends on, its Grounds and
its Assumptions.

### Rules for the Argument as a whole

- **ARG-1** · MUST · checkable — An Argument has the properties
  `primary_claim`, `authors`, `verdict`, `rationale` and `purpose`.
  - *Example:* `examples/manuscript_example/vega_arg_a549_pilot_v1.json`
  - *v1.0:* §2.2, §2.2.2
- **ARG-2** · MUST · checkable — An Argument contains at least one Claim, and
  exactly one *primary* Claim, which `primary_claim` names.
  - *Example:* the same file, Claim `A0`
  - *v1.0:* §2.2, §2.2.1
- **ARG-3** · MUST · checkable — The Claims of an Argument and its
  `depends_on` relationships form a directed acyclic graph.
  - *v1.0:* §2.2, §2.2.1
- **ARG-4** · MUST · checkable — No Claim depends on the primary Claim. The
  primary Claim is a root of the graph.
  - *v1.0:* §2.2, §2.2.1
- **ARG-5** · MUST · judged — `verdict` briefly states a judgment on the
  statement of the primary Claim, within that Claim's scope, for the purpose
  stated in `purpose`.
  - *v1.0:* §2.2.2
- **ARG-6** · MUST · judged — `rationale` states the reasons for the verdict.
  - *v1.0:* §2.2.2
- **ARG-7** · MUST · judged — A citation written in a free-text property of an
  Argument, or of an Object in it, supplies context only. Evidence is supplied
  to an Argument only through the `citation` of a Ground.
  - *Example:* such citations may point to documentation of methods, to
    background, to earlier Arguments on the same claim, or to a rival Argument.
  - *v1.0:* §2.2.5
- **ARG-8** · SHOULD · judged — Where the primary Claim requires antecedent
  claims, the Argument represents them as Claims linked by `depends_on`.
  - *Intent:* the decomposition makes the Argument legible and disciplines the
    writing of its `rationale`.
  - *v1.0:* §2.2.1
- **ARG-9** · SHOULD · judged — Where Grounds on one Claim are not independent
  of one another, the Argument's `rationale` says so.
  - *Intent:* a reader who sees several Grounds will otherwise take them as
    corroboration.
  - *v1.0:* §2.2.4
- **ARG-10** · SHOULD · judged — The `rationale` considers what the verdict
  would be if each Assumption were not granted.
  - *v1.0:* §2.2.6

### Claim

A **Claim** is an Object that makes a statement about the world.

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `statement` | string | yes | A free-text statement about the world |
| `scope` | string | yes | The conditions under which the statement is asserted to hold |

- **CLM-1** · MUST · checkable — A Claim has the properties `statement` and
  `scope`.
  - *Example:* `examples/manuscript_example/vega_arg_a549_pilot_v1.json`,
    Claim `A2`
  - *v1.0:* §2.2.1
- **CLM-2** · MUST · checkable — Every Claim has a basis: at least one Claim
  it depends on, one Ground or one Assumption.
  - *v1.0:* §2.2, §2.2.3
- **CLM-3** · MUST · judged — `scope` states the conditions under which the
  statement is asserted to hold. How they are expressed is not constrained;
  species, tissue type and disease state are examples.
  - *v1.0:* §2.2.1

### Ground

A **Ground** is an Object that identifies material its author offers as
bearing on a Claim. The name `grounded_by` is deliberately neutral: a Ground
does not say whether the material supports or opposes the Claim. That judgment
belongs in the Argument's `rationale`.

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `citation` | address | yes | The material on which the Ground's `rationale` rests |
| `rationale` | string | yes | How that material bears on the Claim |
| `criterion` | string | no | What result would have been inconsistent with the Claim |

- **GRD-1** · MUST · checkable — A Ground has the properties `citation` and
  `rationale`.
  - *Example:* `examples/manuscript_example/vega_arg_a549_pilot_v1.json`,
    Ground `G1`
  - *v1.0:* §2.2.4
- **GRD-2** · MUST · checkable — A Ground bears on exactly one Claim: it is
  the target of exactly one `grounded_by` relationship. Where two Claims cite
  the same material, each has its own Ground.
  - *v1.0:* §2.2, §2.2.4
- **GRD-3** · MUST · checkable — A Ground's `citation` addresses one of two
  things: content that a Content Object of the cited Artifact declares
  groundable (`core.md`, section 7), or the primary Claim of another Argument.
  The primary Claim of an Argument is groundable without a Content Object; no
  other content of an Argument is groundable. A `citation` does not address a
  publisher.
  - *Intent:* evidence is what its publisher declared to be evidence.
  - *Example:* the same file: `G1` cites declared content of a Data Artifact;
    `G3` cites the primary Claim of another Argument.
  - *v1.0:* §2.2.4
- **GRD-4** · MUST · checkable — A Ground's `citation` does not address
  content within the Argument that contains the Ground. In particular it does
  not address that Argument's own primary Claim.
  - *v1.0:* §2.2, §2.2.4
- **GRD-5** · MUST · judged — A Ground's `rationale` explains how the cited
  material bears on the Claim it grounds.
  - *v1.0:* §2.2.4
- **GRD-6** · MUST · judged — A Ground has a `criterion` only if the cited
  material was used as a *test*: it could have counted against the Claim and
  did not. The `criterion` states what result would have been inconsistent
  with the Claim. A Ground with no `criterion` presents its material as
  something the author builds on, without that assertion.
  - *Example:* the same file: `G1` has a `criterion`; `G2` and `G3` do not.
  - *v1.0:* §2.2.4

Whether the cited Artifact must be earlier than the Argument is a matter for
the Record's profile (`profiles.md`, HIST-3).

### Assumption

An **Assumption** is an Object by which the author declares that a Claim is
taken into the Argument without any Ground. It has no `citation`.

| Property | Type | Required | Meaning |
| --- | --- | --- | --- |
| `rationale` | string | yes | The premise, why no evidence is offered for it, and the standing it is expected to have in the intended community |

- **ASM-1** · MUST · checkable — An Assumption has the property `rationale`.
  - *Example:* `examples/manuscript_example/vega_arg_a549_pilot_v1.json`,
    Assumption `Z1`
  - *v1.0:* §2.2.6
- **ASM-2** · MUST · checkable — An Assumption bears on exactly one Claim: it
  is the target of exactly one `assumes` relationship.
  - *v1.0:* §2.2
- **ASM-3** · MUST · judged — An Assumption's `rationale` states the premise;
  why no evidence is offered for it; the standing the premise is expected to
  have in the intended community; the role the Claim plays in the Argument;
  and why it is plausible to assume it.
  - *v1.0:* §2.2.6
- **ASM-4** · MAY · checkable — An Assumption's `rationale` may contain
  citations. They are not evidence (ARG-7).
  - *v1.0:* §2.2.6

### Judgment

No program can decide these. They are the author's responsibility.

- **A verdict is free text on purpose.** Interesting claims are complex and
  trust in them is seldom binary. A verdict is useful to a later reader when
  it is nuanced and tied to the purpose and to the stakes of the decision.
- **A verdict belongs to its Argument.** It is the judgment of one author at
  one time. It does not become a belief of the community.
- **Grounding on another Argument's primary Claim** takes that author's
  verdict as evidence. It is appropriate where the author accepts the earlier
  verdict and builds on it.
- **Independence of Grounds** is a judgment. Grounds may address the same
  Artifact or Artifacts descended from one source. A shared source may also be
  undeclared, and then nothing in the Record reveals it.
- **A Ground without a `criterion` is still evidence.** A source may state a
  result without methods or values. Such a Ground has only a `rationale`, and
  a later reader may decide not to trust it.
- **An Assumption does not by itself weaken a verdict.** Some Assumptions are
  readily granted. An Assumption suits a claim the author expects to be
  contested, a conjecture put up for discussion, a dependency stated in order
  to decide whether to test it, or evidence cited earlier that can no longer
  be reached.

### Reading one

*New in the recast; guidance, not restated from version 1.0. See
`practice.md`, task P2, for the full walk.*

- Read `purpose` before `verdict`. The same claim and evidence can warrant
  opposite verdicts for different purposes: compare
  `vega_arg_a549_pilot_v1.json` with `vega_arg_a549_commit_v1.json`.
- Find the primary Claim and follow `depends_on` to the Claims with no further
  dependencies. Each rests on Grounds, on Assumptions, or on both.
- For each Ground, note whether it has a `criterion`, and what it cites: data,
  or another author's verdict.
- Checking that one Ground's citation resolves and says what the Ground says
  it does is not the same as assessing the verdict. The verdict also rests on
  every other Ground and on every Assumption.

### Example

`examples/manuscript_example/vega_arg_a549_pilot_v1.json`: five Claims (`A0`
primary), three Grounds, one Assumption.

### Refusals

| Invalid form | Rule | Fixture in `examples/refused/` |
| --- | --- | --- |
| A Ground cites content of a non-groundable type | GRD-3, CONT-5 | `B6_ground_cites_nongroundable.json` |
| A Ground cites its own Argument's primary Claim | GRD-4 | `B7_ground_cites_own_primary.json` |
| A Ground cites content not declared groundable | GRD-3 | `B8_ground_cites_undeclared_groundable.json` |
| A Ground cites into an Artifact with `groundable` false | CONT-4 | `H4_groundable_false_header.json` |
| `depends_on` contains a cycle | ARG-3 | `J3_depends_on_cycle.json` |
| A Claim has no basis | CLM-2 | `J4_assertion_without_basis.json` |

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
the Record legible.

### Objects and relationships

Content Objects (`core.md`, section 7) declare what in the Artifact may be
cited and whether it is groundable.

### Rules

Data adds no rules. The rules of `core.md` that most often apply are:

- ART-4: a Data Artifact produced by an Analysis has `produced_by`.
- ATTR-2, ATTR-3: an imported Data Artifact has an `import_method`.
- CONT-1, ATTR-1: groundable content is declared by a Content Object, and the
  Artifact then has `authors`.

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

- Values with no producing Analysis:
  `examples/manuscript_example/vega_data_lane_traces_v1.json`
- Derived values:
  `examples/manuscript_example/vega_data_myc_relative_protein_v1.json`

### Refusals

| Invalid form | Rule | Fixture in `examples/refused/` |
| --- | --- | --- |
| `produced_by` names an Artifact that is not an Analysis | ART-4 | `E5_produced_by_not_analysis.json` |
| A schema reference names a Content Object the Artifact does not declare | CONT-2 | `C6_undeclared_content_object.json` |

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

A Model may declare groundable content through Content Objects.

### Rules

- **MOD-1** · MUST · checkable — A Model has the property `modeling_choices`.
  - *Example:* `examples/manuscript_example/vega_model_myc_standard_curve_v1.json`
  - *v1.0:* §2.6
- **MOD-2** · MUST · judged — `modeling_choices` states the structural,
  boundary, parameterization or curation decisions on which the Model's
  content depends and which a competent peer could have made differently.
  - *v1.0:* §2.6
- **MOD-3** · MUST · judged — A Model that is imported without a published
  Analysis states its `import_method` and its `authors`.
  - *v1.0:* §2.6
- **MOD-4** · MAY · checkable — A Model may be `produced_by` an Analysis. An
  Analysis may name a Model among its `inputs`.
  - *v1.0:* §2.6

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

### Refusals

None specific to Model among the present fixtures.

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
| `groundable` | boolean | yes | Always false |
| `inputs` | list of addresses | no | The inputs to the Analysis, such as Data or Models |

### Objects and relationships

None defined. An Analysis may contain Content Objects, none of them groundable
(`core.md`, CONT-4).

### Rules

- **ANA-1** · MUST · checkable — An Analysis has the property `procedure`, and
  the property `groundable` with the value false.
  - *Example:* `examples/manuscript_example/vega_analysis_myc_densitometry_v1.json`
  - *v1.0:* §2.5
- **ANA-2** · MUST · judged — `procedure` describes the steps performed,
  including tools and execution, such that the work can be inspected.
  - *v1.0:* §2.5

That an Artifact produced by an Analysis cites it is `core.md`, ART-4.

### Judgment

- `inputs` is optional because a procedure can generate output from nothing,
  such as synthetic data. Simple parameters, such as a random seed, are
  generally not inputs that deserve their own Artifacts.
- `produced_by` is the formal citation of an Analysis and makes the chain of
  provenance clear. Any other citation of an Analysis is for information, for
  example to state a concern about its method.

### Reading one

*New in the recast; guidance.*

- An Analysis is never evidence itself. Its outputs may be.
- Follow `inputs`. Each input is an Artifact with its own publisher,
  provenance and, for a Model, its own choices.

### Example

`examples/manuscript_example/vega_analysis_myc_densitometry_v1.json`: two
inputs, a Data Artifact and a Model.

### Refusals

| Invalid form | Rule | Fixture in `examples/refused/` |
| --- | --- | --- |
| A non-groundable Artifact declares groundable content | CONT-4, CONT-5 | `H3_nongroundable_declares_groundable.json` |

---

## Not yet restated

- **Argument:** extraction (`extracted_from`, `extraction_method`, and the
  distinction between extraction and import), version 1.0 §2.2.
- **ScientificPublication**, §2.4.
- **NonGroundable**, §2.7.
- **Message**, §2.8.
- The examples of version 1.0 §2.2.4, §2.3, §2.5 and §2.6 that are not carried
  into a card above.
