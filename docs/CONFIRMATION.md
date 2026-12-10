# Confirmation round: plan

Written 10 December 2026, before any confirmation notice was drawn or labelled. **Register this
file before labelling** (for example on OSF, osf.io, as a preregistration, or by any service that
gives an independent timestamp) and record the registration link here. Nothing below may change
after the first label; any change is added as a dated note at the end.

## Why

The headline (64% of defence-relevant TED notices carry no CPV 35 code) rests on 600 labels by
one person. Two concerns came up after the result: the test labels were made quickly, and the
relevant rate in the headline stratum fell from 73% (train, 2024 to 2025) to 45% (test, 2026),
p = 0.0006. This round checks the headline on notices nobody has seen, with a second labeller.

## Sample

- Frame: every eForms notice on TED published 25 November to 9 December 2026 (after the
  estimate freeze of 24 November) that is in the seed (a defence code, the defence directive or
  a reviewed defence buyer) or as close to a seed centroid as the frozen expansion
  (`src/refresh.py`, `data/new_population.parquet`).
- Draw: 200 notices, 50 seed with CPV 35, 50 seed without, 100 near-seed, at random within
  each stratum, one notice per procedure, seed 20261210 (`make confirm-sample`, which writes
  `gold/confirm_sample.csv` and refuses to run twice).

## Labelling

- Guideline: `docs/labelling_guideline.md`, version 2, unchanged.
- Labeller A: the original labeller, on `data/label/confirm.html`. Labeller B: a second person
  who reads the guideline first and labels `data/label/confirm-second.html`, without talking to
  A about any notice until both are done.
- Neither page shows any model output. The English translation (A20) is shown as before.
- Pace: at most 50 labels per sitting, with a break between sittings. Timestamps are kept and
  reported.

## Analysis (`python -m src.confirm`, run once)

1. Classifier precision and recall on the 200 notices (the classifier is frozen: logistic
   regression on bge-m3, fit on the 398 train labels, threshold 0.5).
2. H: the same stratified, precision-corrected estimator as SPEC section 3, on the post-freeze
   population, with precision from labeller A's confirmation labels.
3. The label-only share and the prediction-powered share, as in docs/RESULTS.md.
4. Cohen's kappa between A and B, on three labels and on relevant or not.

## What counts as confirmation

- **H1 confirmed** if the lower end of H's 95% interval is at least 20%, as in the original H1.
- **Headline consistent** if the label-only share's 95% interval overlaps the original
  interval (53% to 74%). If it does not, the headline is reported as not reproduced, with both
  numbers.
- **Labels reliable** if kappa on relevant-or-not is at least 0.6. Below that, every estimate is
  reported with the warning that the definition is not applied consistently.

All three results are published whatever they are, in docs/RESULTS.md and FAILURES.md.

## Registration

- Registered at: (link, to fill in before the first label)
