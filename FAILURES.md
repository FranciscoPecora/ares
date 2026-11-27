# Failures

Filled from week 3, when there is a classifier to fail.
# Failures and misses

## Supplier resolution misses its target (A13, A21)

Splink at the fixed 0.5 threshold scores pairwise F1 **0.81** (95% CI 0.65 to 0.93) on the 299
decidable pairs; the target is 0.90. Precision 0.94, recall 0.71. The exact-name baseline scores
0.44 (precision 1.00, recall 0.29). Labels: language model (llm.pairs_model), human-audited (60 of 60 random and
16 of 16 same/cannot_tell pairs confirmed, about 10 minutes for 76 pairs). The threshold was not
tuned on these labels, and will not be: there is no separate tuning set.

Only 21 of 300 pairs are "same", so the interval is wide; F1 rests on six misses.

What goes wrong, from reading every error:

- **Branch offices read as different companies (4 of 6 misses).** Bouygues Energies &
  Services, INEO Infracom (twice) and Leonardo S.p.A. appear with identical names but different
  cities. City is a Splink comparison, so a large firm winning from several offices loses
  evidence. Fix for a next version: drop city for names that match exactly after
  normalisation, or treat city as weak evidence only.
- **Identifier formats that do not line up.** French SIREN (9 digits) versus SIRET (14 digits,
  SIREN plus site), TED's internal organisation ids ("1707091-1-0-1") versus national numbers,
  and missing ids. A next version should compare the SIREN prefix and ignore TED-internal ids.
- **A renamed company (1 miss).** EGIDA IT Solutions became Axians IT Solutions Poland; nothing
  in the records links the names. Not recoverable from these fields.
- **Placeholder names (1 false match).** "keine Angabe" / "keine Angaben" ("not stated") are
  placeholders, not suppliers, and Splink merges them. They should be dropped from records.
- **Same group, different legal entity (1 false match).** Rheinmetall Electronics and
  Rheinmetall Technical Publications, both in Bremen. The rule (A13) counts these as different.
