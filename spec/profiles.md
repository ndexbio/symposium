# Profiles

> **Draft, pilot stage.** Normative when adopted. Restates version 1.0 without
> intending any change of meaning. See [`README.md`](README.md) for how rules
> are written.

A **profile** is a set of rules that applies to a kind of Record, in addition
to the rules of [`core.md`](core.md) and [`types.md`](types.md).

## Applicability

Version 1.0 describes one kind of Record: a strict publication history. In
this restatement of version 1.0 the **history profile applies to every
Record**. Every rule below therefore binds wherever version 1.0 binds.

How a Record declares its profile, and what other profiles there are, are not
decided. Nothing here anticipates those decisions.

## History profile

In a history, Artifacts do not change once published, and so they are ordered
in time. An Artifact can build only on what was published before it.

### Immutability

- **HIST-1** · MUST · checkable — The content of a published Artifact is never
  changed.
  - *v1.0:* §1.5
- **HIST-2** · MUST · checkable — An Artifact is never deleted on its own. A
  server may delete a whole community, and its Record with it.
  - *v1.0:* §1.5

### Order

An Artifact is *earlier* than another when its `created` time is strictly
before the other's.

- **HIST-3** · MUST · checkable — An address in an Artifact that points to
  another Artifact, or to content of another Artifact, points to a strictly
  earlier one.
  - *Example:* `examples/manuscript_example/vega_data_myc_relative_protein_v1.json`
    cites the Analysis that produced it, which is published first.
  - *v1.0:* §1.8, §1.9
- **HIST-4** · MAY · checkable — A publisher address, such as the value of
  `published_by`, is not subject to HIST-3. A publisher is not published and
  has no place in the order.
  - *v1.0:* §1.9
- **HIST-5** · MAY · checkable — An address to content within the same
  Artifact, such as an Argument's `primary_claim`, is not subject to HIST-3.
  The content and the reference to it are created in one act.
  - *v1.0:* §1.9
- **HIST-6** · MUST · checkable — Two Artifacts with the same `created` value
  do not refer to each other. Neither is earlier, and no means of breaking the
  tie is defined.
  - *v1.0:* §1.9

Two consequences follow, and are not separate rules. An Analysis is published
before the Artifacts it produced, because they cite it through `produced_by`
(`core.md`, ART-4). An Artifact that is cited as evidence is published before
the Argument that cites it.

### Supersession

Because an Artifact cannot be altered, a correction is a new Artifact that
stands in place of an earlier one.

- **HIST-7** · MUST · checkable — An Artifact that replaces earlier Artifacts
  names them in its `supersedes` property (list of addresses). One Artifact
  may supersede several.
  - *v1.0:* §1.5, §1.9
- **HIST-8** · MUST · checkable — An Artifact with a `supersedes` property has
  a `supersedes_rationale` property.
  - *v1.0:* §1.5, §1.9
- **HIST-9** · MUST · judged — `supersedes_rationale` states what the new
  Artifact does with respect to those it supersedes, for example restatement,
  correction, consolidation or withdrawal.
  - *v1.0:* §1.5, §1.9
- **HIST-10** · SHOULD · judged — `supersedes_rationale` also explains why the
  new Artifact supersedes the earlier ones.
  - *v1.0:* §1.9
- **HIST-11** · MUST · judged — `supersedes` states replacement only. It
  conveys no evidential support; the superseding Artifact makes its own case.
  - *v1.0:* §1.5, §1.9
- **HIST-12** · MAY · checkable — A Ground whose `citation` addresses content
  of a superseded Artifact remains valid.
  - *Intent:* what was published and relied on at the time is not erased.
  - *v1.0:* §1.9
- **HIST-13** · MUST · judged — A publisher withdraws an Artifact by
  publishing an Artifact that supersedes it and retracts its content instead
  of restating it.
  - *v1.0:* §1.9

### Refusals

| Invalid form | Rule | Fixture in `examples/refused/` |
| --- | --- | --- |
| An Artifact refers to a later Artifact | HIST-3 | `J5_reference_to_later_artifact.json` |
| Two Artifacts with the same `created` value refer to each other | HIST-6 | `J6a_same_instant_mutual.json`, `J6b_same_instant_mutual.json` |

## Not yet restated

Nothing from version 1.0 §1.9 is left out. The consequences of ordering for
extraction (a source is published before the Argument extracted from it)
belong with extraction, which is not yet restated in `types.md`.
