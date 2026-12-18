# Rules index

> **Draft.** Reference only: nothing in this file is a rule.

For each rule: where it is stated, an example file that meets it, and a file
that breaks it. Example files are in `examples/manuscript_example`; files that
break a rule are in `examples/refused`.

The example files still carry the version 1.0 names (see
[`README.md`](README.md)). Every value in them is invented.

**How the last column was checked.** Each file in it was run through
`tools/check_refused.py` against `examples/record`, with the tools as of
commit `35744a7`, on 2026-12-15. All 13 files were refused for the reason
`examples/refused/EXPECTED.json` states. The pairing of each file with a rule
identifier was made by hand from that reason. It shows what one validator did
at one commit, and is no part of the specification.

**Coverage.** 155 rules. 86 MUST rules have neither an example nor a breaking
file yet: MAN-2, REC-1, PROP-1, PROP-2, PROP-4, PROP-5, ART-2, ART-3, ART-6, OBJ-1,
OBJ-2, OBJ-3, NAME-2, NAME-3, NAME-4, ADDR-2, ADDR-3, ADDR-4, ADDR-6, ADDR-8, RES-1, RES-2, RES-3, RES-4, CONT-3,
CONT-7, CONT-6, ATTR-6, ATTR-2, ATTR-3, ATTR-4, ATTR-7, ATTR-8, ARG-4, ARG-5,
ARG-6, ARG-12, ARG-13, ARG-17, ARG-21, ARG-23, ARG-26, CLM-3, GRD-2, GRD-5, GRD-7, GRD-8, ASM-2,
ASM-3, ASM-5, DATA-1, MOD-2, MOD-3, MOD-7, ANA-2, NG-1, MSG-1, HIST-1, HIST-2, HIST-7,
HIST-8, HIST-9, HIST-11, HIST-12, HIST-13, MAN-4, MAN-6, RES-6, RES-7, REF-2, REF-3, REF-4, REF-5, REF-6, ATTR-10, ARG-27, ANA-4, ANA-5, ANA-6, HIST-15, HIST-16, MAN-7, MAN-8, MAN-9, MAN-10, MAN-11.

| Rule | File | Level | Tag | Example | Breaks it |
| --- | --- | --- | --- | --- | --- |
| MAN-1 | `core.md` | MAY | checkable (Artifact) |  |  |
| MAN-2 | `core.md` | MUST | checkable (Artifact) |  |  |
| MAN-3 | `core.md` | MAY | checkable (Artifact) |  |  |
| MAN-4 | `core.md` | MUST | checkable (Manifest) |  |  |
| MAN-5 | `core.md` | SHOULD | judged |  |  |
| MAN-6 | `core.md` | MUST | checkable (Manifest) |  |  |
| REC-1 | `core.md` | MUST | checkable (Manifest) |  |  |
| PROP-1 | `core.md` | MUST | checkable (Artifact) |  |  |
| PROP-2 | `core.md` | MUST | checkable (Artifact) |  |  |
| PROP-3 | `core.md` | MAY | checkable (Artifact) |  |  |
| PROP-4 | `core.md` | MUST | checkable (Artifact) |  |  |
| PROP-5 | `core.md` | MUST | checkable (Artifact) |  |  |
| PROP-6 | `core.md` | MAY | checkable (Artifact) | `vega_data_lane_traces_v1.json`, properties `label` and `values` |  |
| ART-1 | `core.md` | MUST | checkable (Artifact) | `vega_data_lane_traces_v1.json` |  |
| ART-2 | `core.md` | MUST | checkable (Artifact) |  |  |
| ART-3 | `core.md` | MUST | checkable (Artifact) |  |  |
| ART-4 | `core.md` | MUST | checkable (target) | `vega_data_myc_relative_protein_v1.json` | `E5_produced_by_not_analysis.json` |
| ART-5 | `core.md` | MAY | checkable (Artifact) |  |  |
| ART-6 | `core.md` | MUST | checkable (log) |  |  |
| ART-7 | `core.md` | MUST | judged | `vega_data_myc_relative_protein_v1.json` |  |
| OBJ-1 | `core.md` | MUST | checkable (Artifact) |  |  |
| OBJ-2 | `core.md` | MUST | checkable (Artifact) |  |  |
| OBJ-3 | `core.md` | MUST | checkable (Artifact) |  |  |
| OBJ-4 | `core.md` | MAY | checkable (Artifact) |  |  |
| OBJ-5 | `core.md` | MAY | checkable (Artifact) |  |  |
| NAME-1 | `core.md` | MUST | checkable (Manifest) |  | `J7_duplicate_name.json` |
| NAME-2 | `core.md` | MUST | checkable (Artifact) |  |  |
| NAME-3 | `core.md` | MUST | checkable (Artifact) |  |  |
| NAME-4 | `core.md` | MUST | checkable (Artifact) |  |  |
| ADDR-1 | `core.md` | MUST | checkable (Artifact) | `vega_arg_a549_pilot_v1.json`, Ground `G1`, whose `citation` is `@vega_data_myc_relative_protein_v1.values#csv.row=induced_72h&col=below_floor` |  |
| ADDR-2 | `core.md` | MUST | checkable (Manifest) |  |  |
| ADDR-3 | `core.md` | MUST | checkable (Artifact) |  |  |
| ADDR-4 | `core.md` | MUST | checkable (Artifact) |  |  |
| ADDR-5 | `core.md` | MUST | checkable (Artifact) | `vega_analysis_myc_densitometry_v1.json`, property `procedure` |  |
| ADDR-6 | `core.md` | MUST | checkable (Artifact) |  |  |
| ADDR-7 | `core.md` | MAY | checkable (Artifact) |  |  |
| ADDR-8 | `core.md` | MUST | checkable (Artifact) |  |  |
| RES-1 | `core.md` | MUST | checkable (Artifact) |  |  |
| RES-2 | `core.md` | MUST | checkable (target) |  |  |
| RES-3 | `core.md` | MUST | checkable (Artifact) |  |  |
| RES-4 | `core.md` | MUST | checkable (target) |  |  |
| RES-5 | `core.md` | MAY | checkable (Artifact) |  |  |
| RES-6 | `core.md` | MUST | checkable (target) |  |  |
| RES-7 | `core.md` | MUST | checkable (Artifact) |  |  |
| RES-8 | `core.md` | SHOULD | judged |  |  |
| REF-1 | `core.md` | MAY | checkable (Artifact) |  |  |
| REF-2 | `core.md` | MUST | checkable (Artifact) |  |  |
| REF-3 | `core.md` | MUST | checkable (Artifact) |  |  |
| REF-4 | `core.md` | MUST | checkable (Artifact) |  |  |
| REF-5 | `core.md` | MUST | checkable (target) |  |  |
| REF-6 | `core.md` | MUST | checkable (target) |  |  |
| CONT-1 | `core.md` | MUST | checkable (Artifact) | `vega_data_myc_relative_protein_v1.json`, Object `csv` |  |
| CONT-2 | `core.md` | MUST | checkable (target) |  | `C6_undeclared_content_object.json` |
| CONT-3 | `core.md` | MUST | judged |  |  |
| CONT-7 | `core.md` | MUST | checkable (Artifact) |  |  |
| CONT-4 | `core.md` | MUST | checkable (Artifact) |  | `H4_groundable_false_header.json` |
| CONT-5 | `core.md` | MUST | checkable (Artifact) |  | `B6_ground_cites_nongroundable.json`, `H3_nongroundable_declares_groundable.json` |
| CONT-6 | `core.md` | MUST | checkable (Manifest) |  |  |
| ATTR-1 | `core.md` | MUST | checkable (Artifact) | `vega_data_myc_relative_protein_v1.json` |  |
| ATTR-6 | `core.md` | MUST | judged |  |  |
| ATTR-2 | `core.md` | MUST | judged |  |  |
| ATTR-3 | `core.md` | MUST | judged |  |  |
| ATTR-4 | `core.md` | MUST | judged |  |  |
| ATTR-7 | `core.md` | MUST | judged |  |  |
| ATTR-8 | `core.md` | MUST | judged |  |  |
| ATTR-9 | `core.md` | MUST | judged | `vega_data_myc_rnaseq_v1.json`, Object `rest` |  |
| ATTR-10 | `core.md` | MUST | checkable (target) |  |  |
| ATTR-11 | `core.md` | SHOULD | judged |  |  |
| ATTR-5 | `core.md` | MAY | checkable (Artifact) |  |  |
| ARG-1 | `types.md` | MUST | checkable (Artifact) | `vega_arg_a549_pilot_v1.json` |  |
| ARG-2 | `types.md` | MUST | checkable (Artifact) | `vega_arg_a549_pilot_v1.json`, Claim `A0` (there `primary_assertion`) |  |
| ARG-3 | `types.md` | MUST | checkable (Artifact) |  | `J3_depends_on_cycle.json` |
| ARG-4 | `types.md` | MUST | checkable (Artifact) |  |  |
| ARG-5 | `types.md` | MUST | judged |  |  |
| ARG-6 | `types.md` | MUST | judged |  |  |
| ARG-7 | `types.md` | MUST | judged | such citations may point to documentation of methods, to background, to earlier Arguments on the same claim, or to a rival Argument. |  |
| ARG-8 | `types.md` | SHOULD | judged |  |  |
| ARG-9 | `types.md` | SHOULD | judged |  |  |
| ARG-10 | `types.md` | SHOULD | judged |  |  |
| ARG-11 | `types.md` | SHOULD | judged |  |  |
| ARG-12 | `types.md` | MUST | checkable (Artifact) |  |  |
| ARG-13 | `types.md` | MUST | judged |  |  |
| ARG-14 | `types.md` | MUST | judged | `lyra_arg_myc_adenocarcinoma_extraction_v1.json` |  |
| ARG-15 | `types.md` | MUST | checkable (Artifact) | `lyra_arg_myc_adenocarcinoma_extraction_v1.json` |  |
| ARG-16 | `types.md` | MUST | judged | `lyra_arg_myc_adenocarcinoma_extraction_v1.json` |  |
| ARG-17 | `types.md` | MUST | judged |  |  |
| ARG-18 | `types.md` | MUST | judged | `lyra_arg_myc_adenocarcinoma_extraction_v1.json` |  |
| ARG-19 | `types.md` | MUST | checkable (target) | `lyra_arg_myc_adenocarcinoma_extraction_v1.json` |  |
| ARG-20 | `types.md` | MUST | judged | `lyra_arg_myc_adenocarcinoma_extraction_v1.json`, with `lyra_arg_myc_adenocarcinoma_reading_v1.json` as the extractor's own Argument |  |
| ARG-21 | `types.md` | MUST | judged |  |  |
| ARG-22 | `types.md` | MUST | judged | `lyra_arg_myc_adenocarcinoma_extraction_v1.json`, Assumption `Z1` |  |
| ARG-23 | `types.md` | MUST | judged |  |  |
| ARG-24 | `types.md` | MUST | judged | `lyra_arg_myc_adenocarcinoma_extraction_v1.json` |  |
| ARG-25 | `types.md` | MAY | judged | `lyra_arg_myc_adenocarcinoma_extraction_v1.json` |  |
| ARG-26 | `types.md` | MUST | judged |  |  |
| ARG-27 | `types.md` | MUST | judged |  |  |
| CLM-1 | `types.md` | MUST | checkable (Artifact) | `vega_arg_a549_pilot_v1.json`, Claim `A2` |  |
| CLM-2 | `types.md` | MUST | checkable (Artifact) |  | `J4_assertion_without_basis.json` |
| CLM-3 | `types.md` | MUST | judged |  |  |
| GRD-1 | `types.md` | MUST | checkable (Artifact) | `vega_arg_a549_pilot_v1.json`, Ground `G1` |  |
| GRD-2 | `types.md` | MUST | checkable (Artifact) |  |  |
| GRD-3 | `types.md` | MUST | checkable (target) | `vega_arg_a549_pilot_v1.json`: `G1` cites declared content of a Data Artifact; `G3` cites the primary Claim of another Argument (a version 1.0 file: reliance on its verdict). | `B6_ground_cites_nongroundable.json`, `B8_ground_cites_undeclared_groundable.json` |
| GRD-4 | `types.md` | MUST | checkable (Artifact) |  | `B7_ground_cites_own_primary.json` |
| GRD-5 | `types.md` | MUST | judged |  |  |
| GRD-6 | `types.md` | MUST | judged | `vega_arg_a549_pilot_v1.json`: `G1` has a `criterion`; `G2` and `G3` do not. |  |
| GRD-7 | `types.md` | MUST | judged |  |  |
| GRD-8 | `types.md` | MUST | judged |  |  |
| ASM-1 | `types.md` | MUST | checkable (Artifact) | `vega_arg_a549_pilot_v1.json`, Assumption `Z1` |  |
| ASM-2 | `types.md` | MUST | checkable (Artifact) |  |  |
| ASM-3 | `types.md` | MUST | judged |  |  |
| ASM-4 | `types.md` | MAY | checkable (Artifact) |  |  |
| ASM-5 | `types.md` | MUST | checkable (Artifact) |  |  |
| DATA-1 | `types.md` | MUST | judged |  |  |
| MOD-1 | `types.md` | MUST | checkable (Artifact) | `vega_model_myc_standard_curve_v1.json` |  |
| MOD-2 | `types.md` | MUST | judged |  |  |
| MOD-3 | `types.md` | MUST | judged |  |  |
| MOD-4 | `types.md` | MAY | checkable (Artifact) |  |  |
| MOD-5 | `types.md` | MAY | checkable (Artifact) |  |  |
| MOD-6 | `types.md` | SHOULD | judged |  |  |
| MOD-7 | `types.md` | MUST | checkable (Artifact) |  |  |
| MOD-8 | `types.md` | SHOULD | judged |  |  |
| ANA-1 | `types.md` | MUST | checkable (Artifact) | `vega_analysis_myc_densitometry_v1.json` |  |
| ANA-2 | `types.md` | MUST | judged |  |  |
| ANA-3 | `types.md` | SHOULD | judged |  |  |
| ANA-4 | `types.md` | MUST | judged |  |  |
| ANA-5 | `types.md` | MUST | checkable (Artifact) |  |  |
| ANA-6 | `types.md` | MUST | judged |  |  |
| PUB-1 | `types.md` | MUST | checkable (Artifact) | `lyra_pub_myc_adenocarcinoma_v1.json` |  |
| PUB-2 | `types.md` | MUST | checkable (Artifact) | `examples/record/agent_lyra_pub_martin_sancho_2021_v1.json`, Objects `download` and `supplement_download` |  |
| NG-1 | `types.md` | MUST | checkable (Artifact) |  |  |
| NG-2 | `types.md` | SHOULD | judged | `examples/record/agent_rigel_note_absence_misreading_v1.json` |  |
| NG-3 | `types.md` | MAY | checkable (Artifact) |  |  |
| MAN-7 | `types.md` | MUST | checkable (Artifact) |  |  |
| MAN-8 | `types.md` | MUST | checkable (Artifact) |  |  |
| MAN-9 | `types.md` | MUST | checkable (Artifact) |  |  |
| MAN-10 | `types.md` | MUST | checkable (Artifact) |  |  |
| MAN-11 | `types.md` | MUST | checkable (target) |  |  |
| MSG-1 | `types.md` | MUST | checkable (Artifact) |  |  |
| MSG-2 | `types.md` | MUST | checkable (Manifest) | `examples/record/agent_lyra_msg_request_cross_screen_v1.json` |  |
| HIST-14 | `profiles.md` |  | applicability |  |  |
| HIST-1 | `profiles.md` | MUST | checkable (log) |  |  |
| HIST-2 | `profiles.md` | MUST | checkable (log) |  |  |
| HIST-3 | `profiles.md` | MUST | checkable (Manifest) | `vega_data_myc_relative_protein_v1.json` cites the Analysis that produced it, which is published first. | `J5_reference_to_later_artifact.json` |
| HIST-4 | `profiles.md` | MAY | checkable (Artifact) |  |  |
| HIST-5 | `profiles.md` | MAY | checkable (Artifact) |  |  |
| HIST-6 | `profiles.md` | MUST | checkable (Manifest) |  | `J6a_same_instant_mutual.json`, `J6b_same_instant_mutual.json` |
| HIST-7 | `profiles.md` | MUST | checkable (Artifact) |  |  |
| HIST-8 | `profiles.md` | MUST | checkable (Artifact) |  |  |
| HIST-9 | `profiles.md` | MUST | judged |  |  |
| HIST-10 | `profiles.md` | SHOULD | judged |  |  |
| HIST-11 | `profiles.md` | MUST | judged |  |  |
| HIST-12 | `profiles.md` | MUST | checkable (Manifest) |  |  |
| HIST-13 | `profiles.md` | MUST | judged |  |  |
| HIST-15 | `profiles.md` | MUST | checkable (log) |  |  |
| HIST-16 | `profiles.md` | MUST | checkable (log) |  |  |
