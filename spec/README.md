# Scientific Artifact Language (SAL): specification, working draft SAL-0.1

> **Draft, not in force.** This folder holds a recast of the specification in
> progress on the `revise-spec` branch. The specification in force is
> [`symposium_specification.md`](symposium_specification.md), version 1.0.
> The recast restates all of v1.0 except its design principles (§1.2), which
> are reasoning and not rules. It changes the meaning of v1.0 only where listed
> under *Changes of meaning* below.

## What SAL is

The **Scientific Artifact Language** (SAL) is the language specified here.
Version 1.0 was published as the Symposium specification. *Symposium* now
names an application for collaborative investigation that uses the language,
and is not specified here.

The specification describes **Artifacts** and the **publishers** responsible
for them. An Artifact is a small property graph that a publisher publishes.
Artifacts are kept in **collections**, and a **Manifest** may describe a
collection. The specification says what a well-formed
Artifact is and what its parts mean. It does not say whether any Artifact is
good science.

## The files

| File | Status | Read it for |
| --- | --- | --- |
| [`core.md`](core.md) | Normative | Artifacts, properties, Objects, names, addresses, Content, attribution |
| [`types.md`](types.md) | Normative | One card per Artifact type |
| [`profiles.md`](profiles.md) | Normative | Policies that a collection's Manifest may declare |
| [`practice.md`](practice.md) | Guidance | How to carry out common tasks |
| [`rules-index.md`](rules-index.md) | Reference | For each rule, an example file and a file that breaks it |

This page, `practice.md` and `rules-index.md` contain no rules. Which rules apply to a collection is
decided by `profiles.md`, section *Applicability*, and nowhere else.

## Where to start

| If you are about to | Read |
| --- | --- |
| Publish any Artifact | `core.md`, then the card for its type in `types.md` |
| Publish an Argument | The Argument card in `types.md` |
| Publish a result computed from other Artifacts | `practice.md`, task P1 |
| Read an Argument and decide how far to rely on it | `practice.md`, task P2 |
| Cite something in another Artifact | `core.md`, sections 6 and 7 |

## How rules are written

Every requirement is a rule with an identifier:

- **FAM-n** · MUST · checkable (Artifact) — the obligation, with its scope and
  exceptions.
  - *Intent:* one line on why, where it helps.

- **Identifier.** A family and a number, such as `GRD-3`. Numbers are never
  reused; a withdrawn rule keeps its line, marked withdrawn.
- **Level.** MUST, SHOULD or MAY. A rule marked SHOULD describes best practice;
  departing from it does not make an Artifact invalid.
- **Tag.** Either `checkable` or `judged`.
  - `checkable`: a program can decide whether the rule is met. The tag says
    what the program needs: `(Artifact)`, the one Artifact; `(Manifest)`, the
    Artifact and a Manifest of its collection; `(target)`, the Artifact and a
    copy of the Artifact it cites; `(log)`, the collection's history of
    publication, which a reader holding one copy of the collection does not
    have.
  - `judged`: only a reader can decide. A judged rule binds the publisher
    just the same; it is the publisher's responsibility and the reader's to
    assess.
- **Tables.** A property table binds through the rule that names it
  (`core.md`, PROP-5): its Property, Type and Required columns, and any
  default it states. The Meaning column explains.
- **Applicability.** A rule marked `applicability` in place of a level and a
  tag says where other rules apply. Nothing conforms to it or breaks it.

Text that is not a rule explains and binds nobody. What a given validator does
with each rule (refuse, warn or ignore) is not part of this specification.

## Vocabulary changed from version 1.0

| Version 1.0 | Recast |
| --- | --- |
| CommunityRecord | collection, described by a Manifest |
| Member | publisher |
| The Symposium specification | Scientific Artifact Language (SAL); version values `1.0` and `SAL-0.1` |
| Assertion (Object type) | Claim |
| `claim` (property of an Assertion) | `statement` |
| `primary_assertion` | `primary_claim` |

The example files under `examples/` still carry the version 1.0 names. Where
this draft points to an example, read `Assertion` as Claim, `claim` as
`statement` and `primary_assertion` as `primary_claim`.

## Changes of meaning from version 1.0

Decided on 2026-12-15, and for the rows on extraction on 2026-12-15 and
2026-12-16, and for the rows on citing another Argument, on collections, Manifests, publishers, the history profile and
resolution across collections on 2026-12-17.
Everything else in the recast is meant to say what version 1.0
says.

| Change | Version 1.0 | Recast | Rule |
| --- | --- | --- | --- |
| The primary Claim is named locally | `primary_assertion` is an address | `primary_claim` holds the Object's `name` | ARG-2 |
| Who sets `created` | Not said | Set at publication; a submission has none | ART-6 |
| Undefined properties | Permitted only in the design principles | Permitted by rule | PROP-6 |
| What counts as imported | Content that "originates outside" the CommunityRecord | A rendering of a source that already existed outside; first reports of original observations are not imports | Section 8 of `core.md`, ATTR-9 |
| Where imported content is | Every Content Object of an import gives `location` and `access_method` | Only those whose content is stored outside the Artifact | ATTR-4 |
| Voice of an extracted Argument | Not said | It presents its authors' reasoning throughout; the extractor's conclusions go in a separate Argument | ARG-20 |
| What an extractor may add | Not said | Only what the source commits the authors to, marked `[Extractor note]` where it sits | ARG-21, ARG-22 |
| A gap in the source's reasoning | Not said | Recorded, not filled; a primary Claim left without a basis means no extracted Argument is published | ARG-23 |
| Structure of an extracted Argument | Not said | `extraction_method` says how far it is the authors' own | ARG-24 |
| Partial extraction | Not said | Permitted | ARG-25 |
| Ground or Assumption | A Ground cites evidence; an Assumption is a claim taken in "without evidence" | The line is whether the particular material the author relies on can be identified and inspected in this collection or a collection linked to it; otherwise the premise is an Assumption, even if the cited work is in the collection | GRD-7 |
| The container of Artifacts | "Each Symposium has exactly one" CommunityRecord, which holds the namespace, the members and the history | A collection is any set of Artifacts kept together and has no structure of its own. A Manifest, which is optional, holds the namespace and the roster of publishers and declares profiles. An Artifact may belong to several collections or none | Section 1 of `core.md`, MAN-1 to MAN-3 |
| Publisher identity | A Member of the community | A name, informative only; who it identifies is said by the Manifest designated for the Artifact, and otherwise is unresolved | Section 1 of `core.md`, ART-2 |
| Citing outside a collection | Not possible | A Reference Object in the citing Artifact declares an alias for the target, with an optional digest and location hints; the address forms are unchanged | REF-1 to REF-6 |
| Which Manifest resolves an Artifact's names | The one CommunityRecord | The Manifest whose `collection_id` the Artifact carries; a Manifest should be kept with what it describes | MAN-4 to MAN-6 |
| Pinned and unpinned | Not said | An unpinned address is allowed and reported as such; a rejected copy is never accepted as unpinned; digests are SHA-256 of the exact bytes; content stored outside an Artifact has its own digest | RES-5 to RES-8, ATTR-10 |
| Version values | A free string | `1.0` or `SAL-0.1`; an unknown value is given no interpretation | ART-3 |
| Circular support | Excluded only by the order of publication | A Claim is not its own justification, including through a chain of verdict reliance, with or without the history profile | ARG-27 |
| Inputs of an Analysis | Optional | Required, possibly empty; every Artifact actually read, with those read only to verify marked | ANA-4 to ANA-6 |
| A Manifest under the history profile | Not said | Changed only by a superseding Manifest; a name is never reassigned | HIST-15, HIST-16 |
| Justifying a Model | Not said | The reasoning for a Model or its elements is an independent Argument; references embedded in native content are also given in a recognised address position; a mapping Artifact annotates a Model after the fact | MOD-7, MOD-8 |
| An address that does not resolve | The Artifact is invalid | Reported as unresolved; the Artifact is not malformed | ADDR-2, ADDR-8 |
| Where the history rules apply | Everywhere | In a collection whose Manifest declares the history profile; addresses out of the collection are exempt, and order across collections is left to the reader | HIST-14, HIST-3 |
| Citing an Artifact held elsewhere | Not said; an address resolves within the one CommunityRecord | A name may be bound, in the citing Artifact, to a digest of the exact published bytes of its target; locations come from a manifest or a service and can be replaced; no match is unresolved, with no fallback to a same-named Artifact | RES-1 to RES-4 |
| Citing another Argument | A Ground may cite only its primary Claim, which takes its author's verdict as evidence | Three forms: any Claim (what the Argument states, in context), `.verdict` (reliance on its judgment), or the Argument itself (its reasoning). The `rationale` says what part is adopted and keeps its scope and qualifications. Earlier citations of a primary Claim are read as reliance on the verdict, by the citing Artifact's version | GRD-3, GRD-8 |
| Outside literature in an extracted Argument | Not said | A Ground only where the source identifies the material it uses and that material can be addressed; otherwise an Assumption naming the authors' references | ARG-26 |
| `criterion` in an extracted Argument | Not said | Only where the source supplies the logic of the test; a comparator or a significance threshold alone does not | GRD-6 |
| Assumption in an extracted Argument | Every Assumption states why no evidence is offered, its expected standing and why it is plausible | States the premise and its role; what the source does not give is said to be unstated | ASM-3 |
| `purpose` of an extracted Argument | Purpose and stakes, always | Renders the source's question; "stakes not stated" suffices | ARG-13 |
| Citation in free text | A Markdown link with angle brackets, always | A Markdown link, with or without angle brackets; they are required only when the address contains a space or a parenthesis | ADDR-5, ADDR-6 |

Two readings of version 1.0 were also settled, where its text pulled two
ways. An explicit `groundable` false on an Argument makes its primary Claim
not groundable (CONT-4). The duty to declare a producing Analysis (ART-7) is
separate from the check that a declared one resolves (ART-4).

Left as version 1.0 has it: an Analysis must carry `groundable` false (ANA-1);
nothing forbids two relationships of one kind between the same two Objects.

## What this specification does not do

It does not:

- determine whether scientific claims are true;
- determine whether reasoning about a claim is scientifically sound;
- require scientific meaning to be expressed in controlled vocabularies;
- define a model of scientific reputation;
- establish a scoring system for trust;
- define criteria for correct modeling, statistical, experimental or other methods;
- mandate a storage format, interface or enforcement regime;
- define how publishers are admitted to, governed within or removed from a community;
- detect when content is deliberately or unintentionally misrepresented or omitted.
