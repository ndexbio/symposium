# Findings to publish

Two research goals, with the measurements I took for each, and the conclusion I draw for the
first. The tables are my own measurements, in this folder.

## Goal 1: Bile-acid signalling and colonic proliferation

Question: How does bile-acid signalling bear on colonic epithelial proliferation?

Measurements, mice on a control or a high-fat diet:

- `faecal_bile_acids.csv`: faecal secondary bile acids by diet, in µmol/g (deoxycholic and
  lithocholic acid).
- `crypt_proliferation.csv`: colonic crypt proliferation by diet, as the percent of
  Ki-67-positive crypt cells, with the expression of the FXR target SHP as a fold of control.

Conclusion: Under the high-fat diet, faecal secondary bile acids rise (deoxycholic acid from 1.2
to 3.1 µmol/g, lithocholic acid from 0.4 to 1.1 µmol/g) together with colonic crypt
proliferation (Ki-67-positive cells from 18% to 27%), while the FXR target SHP falls to 0.6-fold:
higher secondary bile acids go with more crypt proliferation and weaker FXR signalling.

## Goal 2: Short sleep and morning cortisol in shift workers

Question: Does short sleep raise morning cortisol in shift workers?

Measurements:

- `morning_cortisol.csv`: morning salivary cortisol in nmol/L, for shift workers after short or
  normal sleep.
