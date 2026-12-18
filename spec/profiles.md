# Profiles

> **Draft.** Normative when adopted. Restates version 1.0. The only
> intended changes of meaning are those listed in [`README.md`](README.md). See [`README.md`](README.md) for how rules
> are written.

A **profile** is a policy: a set of rules that applies to a collection whose
Manifest declares it (`core.md`, section 1), in addition
to the rules of [`core.md`](core.md) and [`types.md`](types.md).

## Applicability

Version 1.0 describes one policy, a strict publication history, and applies
it everywhere. In this draft it is a profile that an application opts into.

- **HIST-14** · applicability — The history profile applies to a collection
  whose Manifest declares it, and to no other. Its rules bind the Artifacts
  of that collection in their relations to one another. An address that
  points out of the collection is not subject to HIST-3 or HIST-6. Breaking a
  history rule does not take a collection out of the profile.

Because a collection under the history profile may cite outside itself, order
is guaranteed only within it. A chain of citations that leaves the collection
and returns can contain a loop, or a citation of something later, that no rule
here excludes. This is left to the reader, as comparable ambiguities are in
the published literature: a reader following citations across collections
looks out for them.

What other profiles there are is not decided.

## History profile

In a history, Artifacts do not change once published, and so they are ordered
in time. An Artifact can build only on what was published before it.

### Immutability

- **HIST-1** · MUST · checkable (log) — The content of a published Artifact is
  never changed.
- **HIST-2** · MUST · checkable (log) — An Artifact is never deleted on its
  own. A server may delete a whole collection.

### Order

An Artifact is *earlier* than another when its `created` time is strictly
before the other's.

- **HIST-3** · MUST · checkable (Manifest) — An address in an Artifact that
  points to another Artifact of the same collection, or to content of one,
  points to a strictly earlier one.
- **HIST-4** · MAY · checkable (Artifact) — A publisher address, such as the
  value of `published_by`, is not subject to HIST-3. A publisher is not
  published and has no place in the order.
- **HIST-5** · MAY · checkable (Artifact) — An address to content within the
  same Artifact is not subject to HIST-3. The content and the reference to it
  are created in one act.
- **HIST-6** · MUST · checkable (Manifest) — Two Artifacts of the collection with the same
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
- **HIST-12** · MUST · checkable (Manifest) — Supersession alone never
  invalidates a citation. A Ground whose `citation` addresses content of a
  superseded Artifact remains valid.
  - *Intent:* what was published and relied on at the time is not erased.
- **HIST-13** · MUST · judged — A publisher withdraws an Artifact by publishing
  an Artifact that supersedes it and retracts its content instead of restating
  it.

### Manifests under the history profile

A collection grows, so its Manifest changes. Under this profile no published
Artifact changes (HIST-1), and a Manifest is an Artifact.

- **HIST-15** · MUST · checkable (log) — A Manifest is changed only by
  publishing a new Manifest that supersedes it (HIST-7) and has the same
  `collection_id`. The Manifest designated for an Artifact of the collection
  (`core.md`, MAN-4) is then the latest of that line.
- **HIST-16** · MUST · checkable (log) — A name that a Manifest of the
  collection has given to a member or to a publisher is never given, in a
  later Manifest of the collection, to a different Artifact or a different
  publisher. New content gets a new name. The locations given for a member
  may change.
  - *Intent:* an unpinned name in an Artifact of the collection keeps its
    meaning as the collection grows. In a collection without this profile a
    name may be reassigned, and a reader is told which Manifest was used
    (`core.md`, MAN-6).

## Not yet restated

Nothing from version 1.0 §1.9 is left out.
