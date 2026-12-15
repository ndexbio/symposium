# Profiles

> **Draft.** Normative when adopted. Restates version 1.0. The only
> intended changes of meaning are those listed in [`README.md`](README.md). See [`README.md`](README.md) for how rules
> are written.

A **profile** is a set of rules that applies to a kind of Record, in addition
to the rules of [`core.md`](core.md) and [`types.md`](types.md).

## Applicability

Version 1.0 describes one kind of Record: a strict publication history.

- **HIST-14** · applicability — In this restatement of version 1.0, the history
  profile applies to every Record. Breaking a history rule does not take a
  Record out of the profile.

Every rule below therefore binds wherever version 1.0 binds.

How a Record declares its profile, and what other profiles there are, are not
decided. Nothing here anticipates those decisions.

## History profile

In a history, Artifacts do not change once published, and so they are ordered
in time. An Artifact can build only on what was published before it.

### Immutability

- **HIST-1** · MUST · checkable (log) — The content of a published Artifact is
  never changed.
- **HIST-2** · MUST · checkable (log) — An Artifact is never deleted on its
  own. A server may delete a whole community, and its Record with it.

### Order

An Artifact is *earlier* than another when its `created` time is strictly
before the other's.

- **HIST-3** · MUST · checkable (Record) — An address in an Artifact that
  points to another Artifact, or to content of another Artifact, points to a
  strictly earlier one.
- **HIST-4** · MAY · checkable (Artifact) — A publisher address, such as the
  value of `published_by`, is not subject to HIST-3. A publisher is not
  published and has no place in the order.
- **HIST-5** · MAY · checkable (Artifact) — An address to content within the
  same Artifact is not subject to HIST-3. The content and the reference to it
  are created in one act.
- **HIST-6** · MUST · checkable (Record) — Two Artifacts with the same
  `created` value do not refer to each other. Neither is earlier, and no means
  of breaking the tie is defined.

Three consequences follow, and are not separate rules. An Analysis is
published before the Artifacts it produced, because they cite it through
`produced_by` (`core.md`, ART-7, ART-4). An Artifact that is cited as evidence is
published before the Argument that cites it. A source is published before any
Argument extracted from it, because the Argument cites it through
`extracted_from` (`types.md`, ARG-14).

### Supersession

Because an Artifact cannot be altered, a correction is a new Artifact that
stands in place of an earlier one.

- **HIST-7** · MUST · checkable (Artifact) — An Artifact that replaces earlier
  Artifacts names them in its `supersedes` property (list of addresses). One
  Artifact may supersede several.
- **HIST-8** · MUST · checkable (Artifact) — An Artifact with a `supersedes`
  property has a `supersedes_rationale` property.
- **HIST-9** · MUST · judged — `supersedes_rationale` states what the new
  Artifact does with respect to those it supersedes, for example restatement,
  correction, consolidation or withdrawal.
- **HIST-10** · SHOULD · judged — `supersedes_rationale` also explains why the
  new Artifact supersedes the earlier ones.
- **HIST-11** · MUST · judged — `supersedes` states replacement only. It
  conveys no evidential support; the superseding Artifact makes its own case.
- **HIST-12** · MUST · checkable (Record) — Supersession alone never
  invalidates a citation. A Ground whose `citation` addresses content of a
  superseded Artifact remains valid.
  - *Intent:* what was published and relied on at the time is not erased.
- **HIST-13** · MUST · judged — A publisher withdraws an Artifact by publishing
  an Artifact that supersedes it and retracts its content instead of restating
  it.

## Not yet restated

Nothing from version 1.0 §1.9 is left out.
