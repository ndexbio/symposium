# Practice

> **Draft, pilot stage.** Guidance only: nothing in this file is a rule. A step
> binds only where it names a rule in [`core.md`](core.md),
> [`types.md`](types.md) or [`profiles.md`](profiles.md), and then it is that
> rule that binds. The tasks here are new in the recast; version 1.0 has no
> counterpart.

Each task gives the expected result, what is needed first, the steps, and what
to do when a step fails. The examples are in `examples/manuscript_example`.

## P1. Publish a result computed from other Artifacts

**Result.** Two new Artifacts on the Record: an Analysis that records what was
done, and a Data Artifact holding the output, which cites the Analysis. A
later Argument can cite the output as evidence, and a reader can trace it back
to its inputs.

**Before you start.** Every input is already an Artifact on the Record. If an
input is not, publish it first (ART-4 and HIST-3 together require this order).

**Steps.**

1. **Check the inputs.** For each, confirm that it is the Artifact you used,
   and note its address. Here: the raw lane data
   `@vega_data_lane_traces_v1` and the standard curve
   `@vega_model_myc_standard_curve_v1`.
2. **Decide whether each input is Data or a Model.** Content that depends on
   choices a peer could have made differently is a Model, and states those
   choices (MOD-1, MOD-2). The standard curve is a Model because the loading
   control, the fitted range and the treatment of out-of-range signal are
   choices.
3. **Publish the Analysis.** Give `procedure` (ANA-1, ANA-2) and list the
   inputs in `inputs`. Set `groundable` to false (ANA-1). Cite inputs in the
   text of `procedure` in link syntax where it helps the reader (ADDR-5).
   Example: `vega_analysis_myc_densitometry_v1.json`.
4. **Publish the output as Data**, after the Analysis. Set `produced_by` to
   the Analysis (ART-4). Example: `vega_data_myc_relative_protein_v1.json`.
5. **Declare what may be cited.** Add a Content Object that describes the
   content, gives an `addressing_method` and sets `groundable` (CONT-1). If
   anything is groundable, give `authors` (ATTR-1). In the example the Content
   Object `csv` allows an address such as
   `@vega_data_myc_relative_protein_v1.values#csv.row=induced_72h&col=below_floor`.
6. **Test an address.** Write one address to a value in the output, as a later
   Argument would, and confirm that it resolves (ADDR-2, CONT-2).

**If something fails.**

| What happened | Likely cause | Rule |
| --- | --- | --- |
| The output is refused: `produced_by` is not an Analysis | It names the wrong Artifact, or the Analysis was not published | ART-4 |
| The output is refused: reference to a later Artifact | The output was published before the Analysis | HIST-3 |
| An address into the output does not resolve | The schema reference names no declared Content Object | CONT-2 |
| A later Ground on the output is refused | The Content Object does not declare `groundable` true | GRD-3 |
| You find an error after publishing | Publish a corrected Artifact that supersedes the first; do not edit | HIST-1, HIST-7, HIST-8 |

## P2. Read an Argument and decide how far to rely on it

**Result.** You can say what the Argument claims and for what purpose; which
of its Grounds you have checked and what each check showed; and what remains
unexamined. That last list is what your reliance on the verdict takes on
trust.

**Before you start.** You can read the Argument and the Artifacts it cites.

**Steps.** The example is `vega_arg_a549_pilot_v1.json`.

1. **Read `purpose`, then `verdict`.** A verdict is given for a purpose
   (ARG-5). Ask whether your purpose is the same. The companion Argument
   `vega_arg_a549_commit_v1.json` reaches the opposite verdict on the same
   claim and evidence, because its purpose differs.
2. **Find the primary Claim** named by `primary_claim` (ARG-2), here `A0`, and
   read its `statement` and `scope` (CLM-1, CLM-3).
3. **Follow `depends_on`** from the primary Claim (ARG-3). Here `A0` depends
   on `A1` and `A2`; `A1` depends on `A3` and `A4`.
4. **List the basis of each Claim** that has no further dependencies (CLM-2).
   Here `A2` has Grounds `G1` and `G2`; `A3` has Ground `G3`; `A4` has
   Assumption `Z1`.
5. **Choose one Ground and verify it.** Take `G1`:
   1. Read its `rationale` and `criterion` (GRD-5, GRD-6). It has a
      `criterion`, so its author presents the material as a test.
   2. Resolve its `citation` (ADDR-2):
      `@vega_data_myc_relative_protein_v1.values#csv.row=induced_72h&col=below_floor`.
      Confirm the value is what the Ground says.
   3. The cited Data has `produced_by`. Open that Analysis and read its
      `procedure` (ANA-2).
   4. Open each of the Analysis's `inputs`. For the Data input, look at the
      raw values. For the Model input, read `modeling_choices` (MOD-2) and ask
      which choices the cited value is sensitive to.
6. **Say what verifying `G1` established.** It established that one Ground on
   one Claim, `A2`, rests on data you have traced to its inputs. It did not
   establish the verdict.
7. **List what remains unexamined.** Here: `G2`, whose cited content is held
   at an external location; `G3`, which takes another author's verdict as
   evidence (see the Argument card, *Judgment*); the Assumption `Z1` under
   `A4`; and whether the `rationale` weighs these as you would (ARG-6, ARG-9,
   ARG-10).
8. **Decide.** Rely on the verdict to the extent that the unexamined items are
   ones you are willing to take on trust for your purpose. If not, examine
   them, or publish your own Argument.

**If something fails.**

| What happened | What it means |
| --- | --- |
| A citation resolves, but the value is not what the Ground says | The Ground misreports its evidence. Do not rely on it; consider publishing an Argument that says so |
| Cited content is stored outside the Record and cannot be reached | The Ground cannot be verified. That is a fact about the Ground, not about the Claim |
| A Ground has no `criterion` | Its author does not present it as a test (GRD-6). Weigh it accordingly |
| The cited Artifact has been superseded | The Ground is still valid (HIST-12). Read the superseding Artifact's `supersedes_rationale` before relying on it |

## Not yet written

Extracting an Argument from a publication; importing a source; publishing an
Argument; reading or building on a library. These wait for the full
restatement and for decisions not yet made.
