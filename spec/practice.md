# Practice

> **Draft.** Guidance only: nothing in this file is a rule. A step
> binds only where it names a rule in [`core.md`](core.md),
> [`types.md`](types.md) or [`profiles.md`](profiles.md), and then it is that
> rule that binds. The tasks here are new in the recast; version 1.0 has no
> counterpart.

Each task gives the expected result, what is needed first, the steps, and what
a failure means. The examples are in `examples/manuscript_example`. Every
value in them is invented.

What a particular server or validator does when a rule is broken (refuse,
warn, accept) is outside this specification. The tables below name the rule
that is broken, not the response.

## P1. Publish a result computed from other Artifacts

**Result.** Two new Artifacts in the collection: an Analysis that records what was
done, and a Data Artifact holding the output, which cites the Analysis. A
later Argument can cite the output as evidence, and a reader can trace it back
to its inputs.

**Before you start.** Every input is already an Artifact in the collection. If one
is not, publish it first, and decide at that point whether it is Data or a
Model: content that depends on choices a peer could have made differently is a
Model and states those choices (MOD-2, MOD-6).

A published Artifact cannot be edited (HIST-1). So each Artifact below is
prepared in full, checked, and then published once.

**Steps.**

1. **Note the address of each input**, and confirm that it is the Artifact you
   used. Here: `@vega_data_lane_traces_v1` and
   `@vega_model_myc_standard_curve_v1`.
2. **Prepare the Analysis.** Give `procedure` (ANA-2) and list the inputs in
   `inputs`. Set `groundable` to false (ANA-1). Where it helps the reader,
   cite inputs in the text of `procedure` as Markdown links (ADDR-5). Leave
   `created` unset: it is set at publication (ART-6).
3. **Publish the Analysis.** It must be in the collection before its output
   (ART-7, ART-4, HIST-3). Example: `vega_analysis_myc_densitometry_v1.json`.
4. **Prepare the output as Data, complete.** In one draft:
   - set `produced_by` to the Analysis (ART-7, ART-4);
   - add a Content Object that describes the content, gives an
     `addressing_method` and sets `groundable` (CONT-1, DATA-1);
   - if anything is groundable, give `authors` (ATTR-1).
5. **Check an address before publishing.** Write the address a later Argument
   would use to cite one value, and check it against your draft in three
   separate ways:
   - the schema reference names a Content Object you declared (CONT-2);
   - the reference string follows that Object's `addressing_method` (CONT-3);
   - the row and column it names exist, and hold the value you expect.
   In the example the Content Object `csv` allows
   `@vega_data_myc_relative_protein_v1.values#csv.row=induced_72h&col=below_floor`.
6. **Publish the output once.** Example:
   `vega_data_myc_relative_protein_v1.json`.
7. **Resolve the same address against the collection** (ADDR-2).

**What a failure means.**

| What you find | Rule broken, or cause |
| --- | --- |
| `produced_by` names an Artifact that is not an Analysis, or none | ART-4 |
| The output is in the collection before its Analysis | HIST-3 |
| The schema reference names no declared Content Object | CONT-2 |
| The Content Object exists, but the row or column named does not | CONT-3: the address is well-formed and selects nothing |
| The value selected is not the one intended | Not a rule: the wrong cell was addressed |
| The content you mean to offer as evidence is not declared `groundable` true | A later Ground on it would break GRD-3 |
| An error is found after publishing | Publish a corrected Artifact that supersedes the first (HIST-7, HIST-8). Do not edit (HIST-1) |

## P2. Read an Argument and decide how far to rely on it

**Result.** You can say what the Argument claims and for what purpose, and for
each thing you examined, which of four things you did:

- **located** it: the citation resolved and you read what it points to;
- **matched** it: what you read is what the Ground says it is;
- **reproduced** it: you redid the work and got the same result;
- **endorsed** it: you judge that it supports the Claim.

Everything else is **unexamined**, and your reliance on the verdict takes it
on trust.

**Before you start.** You can read the Argument and the Artifacts it cites.

**Steps.** The example is `vega_arg_a549_pilot_v1.json`.

1. **Read `purpose`, then `verdict`.** A verdict is given for a purpose
   (ARG-5, ARG-13). Ask whether your purpose is the same. The companion
   Argument `vega_arg_a549_commit_v1.json` reaches the opposite verdict on the
   same claim and evidence, because its purpose differs. Neither verdict is a
   general truth value for the claim.
2. **Find the primary Claim** named by `primary_claim` (ARG-2), here `A0`, and
   read its `statement` and `scope` (CLM-3).
3. **Follow `depends_on`** from the primary Claim (ARG-3). Here `A0` depends
   on `A1` and `A2`; `A1` depends on `A3` and `A4`.
4. **List the basis of each Claim** that has no further dependencies (CLM-2).
   Here `A2` has Grounds `G1` and `G2`; `A3` has Ground `G3`; `A4` has
   Assumption `Z1`.
5. **Choose one Ground and trace it.** Take `G1`:
   1. Read its `rationale` and `criterion` (GRD-5, GRD-6). It has a
      `criterion`, so its author presents the material as a test.
   2. Resolve its `citation` (ADDR-2):
      `@vega_data_myc_relative_protein_v1.values#csv.row=induced_72h&col=below_floor`.
      The cell holds `true`. That is what is cited: a flag.
   3. The cited Data has `produced_by`. Open that Analysis and read its
      `procedure` (ANA-2).
   4. Open each of the Analysis's `inputs`. For the Data input, look at the
      raw values. For the Model input, read `modeling_choices` (MOD-2).
6. **Say exactly what the trace showed.** Here the Model's choices matter. The
   row also holds a value of 0.1, and the Model states that signal below the
   lowest calibration point is *reported at a nominal 0.1* and not fitted. So
   the 0.1 is a convention. It is not a measurement and not an upper bound.
   The trace *located* the flag and *matched* it to what `G1` cites. It
   *reproduced* nothing: the fit was not redone and the Model was not
   validated. Where `G1`'s `rationale` speaks of the value, compare it with
   what the convention warrants.
7. **List what remains unexamined.** Here: `G2`, whose cited content is held
   at an external location; `G3`, which takes another author's verdict as
   evidence (see the Argument card, *Judgment*); the Assumption `Z1` under
   `A4`; whether `G1` and `G2` are independent (ARG-9); the step from `A1` and
   `A2` to `A0`; and how the `rationale` weighs all of these (ARG-6, ARG-10).
8. **Decide.** Rely on the verdict to the extent that the unexamined items are
   ones you will take on trust for your purpose. Otherwise examine them, or
   publish your own Argument.

**What a failure means.**

| What you find | What it means |
| --- | --- |
| A citation resolves, but the content is not what the Ground says | Located, not matched. Do not rely on the Ground; consider publishing an Argument that says so |
| Cited content is stored outside the collection and cannot be reached | Not located. That is a fact about the Ground, not about the Claim |
| A Ground has no `criterion` | Its author does not present it as a test (GRD-6). Weigh it accordingly |
| The cited Artifact has been superseded | The citation is still valid (HIST-12). Read the superseding Artifact's `supersedes_rationale` before relying on it |

## Not yet written

Extracting an Argument from a publication; importing a source; publishing an
Argument; reading or building on a library. These wait for the full
restatement and for decisions not yet made.
