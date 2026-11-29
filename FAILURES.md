# Failures

Every target in SPEC.md that was missed, with what went wrong and what would fix it. Numbers are
from the test split, scored once; nothing was retuned after it. H1 was met (64%, 95% interval
53% to 74%) and is not listed here.

| Target | Result | Status |
|---|---|---|
| Relevance precision >= 0.90 | 0.53 (0.42 to 0.63) | missed |
| Relevance recall >= 0.85 | 0.78 (0.67 to 0.89) | missed |
| H2: cross-language hit rate >= 75% | 30% (3 of 10 queries; 95% interval 11% to 60%) | missed |
| Capability tags micro-F1 >= 0.80 | 0.63 (0.50 to 0.74) | missed |
| Supplier resolution F1 >= 0.90 | 0.81 (0.65 to 0.93) | missed |
| nDCG@10, recall@10 | not reported | A22 audit failed |
| Label agreement | not measured | one labeller; possible drift, see below |

## Relevance classifier: precision 0.53

The logistic-regression classifier on bge-m3 embeddings flags 76 of the 202 test notices; 40 are
defence-relevant (precision 0.53), and it misses 11 of 51 (recall 0.78). Cross-validated on the
train split it scored 0.69 precision, so it also lost ground on the newer test notices (from
19 December 2025). The LLM rubric was more precise (0.68) but missed more
(recall 0.51); CPV 35 alone scored 0.37 / 0.31 and keywords 0.41 / 0.18.

H1 survives this because the share is corrected for precision per stratum, and precision is
similar inside and outside CPV 35 (0.56 and 0.51). The country chart on the site shows raw
flagged notices and carries that warning.

What goes wrong, from reading all 36 false positives:

- **Civil emergency services look like defence (about 9).** Fire-brigade vehicles, an ELW 2
  command vehicle, fire-brigade uniforms and helmets, paramedic training. The guideline counts
  only state forces (armed forces, police, border guard, coast guard, intelligence, customs),
  not fire and rescue. The embeddings put a fire engine next to a military truck.
- **Generic goods bought by military units (about 8).** Eggs, mineral water, toner, portable
  toilets, pharmaceuticals, battery cabinets. The buyer is military; the purchase is generic,
  which the guideline labels not_defence. The classifier leans on the buyer.
- **Security that is not state security (about 6).** CCTV for a town council and a waterways
  agency, prison body scanners, metro security equipment, nuclear-plant protective clothing.
- **Agricultural and other machinery (2),** passports for an EU institution, Microsoft licences
  in a central purchase for the whole Croatian state.
- **Possible label slips (about 4).** A few test notices labelled not_defence look defence-
  relevant under the guideline: repair of military vehicles for a Polish military unit, a
  factory overhaul contract from HIL (the German Army's maintenance company), signal cartridges
  from the Polish Armament Agency, coats for the Latvian defence logistics agency. They were
  not relabelled: the test set was frozen before the result, and changing labels after seeing
  it would bias the estimate. If they are slips, precision is understated by a few points.

Misses (11) are mostly support services bought by defence ministries without military wording:
insurance for the Spanish Ministry of Defence, jet fuel, mobile telephony, real-estate
valuation, a water tanker, construction on Latvian defence sites.

Fixes, none tested on the frozen test set: a stronger model for the LLM rubric; the classifier
for recall followed by the rubric for precision; training examples aimed at fire and rescue,
generic goods from military buyers, and civil security. Any of these needs a fresh test set.

## H2: cross-language search, 30% against 75%

For Spanish and Portuguese queries, the hybrid search found a relevant German or Polish notice
in the top 10 for 3 of the 10 eligible queries. Dense search alone found 5 of 10; BM25 on
English titles found none. Only 10 of 25 Spanish and Portuguese queries were eligible (the
other 15 had no German or Polish notice graded relevant in the pool), so the rate is unstable.

Cause: the hybrid fuses BM25 and dense rankings with equal weight. A Spanish query shares almost
no words with a German or Polish notice, so BM25 contributes noise and pushes dense matches
out of the top 10. In es01 ("sistemas antidrones"), dense ranked a relevant notice in the top
10 and the hybrid dropped it.

Exploratory follow-up (A23, designed after the result, not confirmatory): The language model translated
each query into English, German and Polish, and BM25 searched all four versions. The 44 new
pairs it surfaced were graded by hand. On the original 10 queries the hybrid rose from 30% to
40%, BM25 on English titles from 0% to 30%; dense stayed at 50%. German compounds
("Drohnenabwehrsysteme") still defeat word matching.

Next: weight dense above BM25 when query and notice languages differ, add a multilingual
cross-encoder re-ranker, and write new queries to confirm on unseen data.

## Search quality metrics not reported (A22)

There was no time to grade all 1,572 pooled pairs by hand. The language model graded them
and a random 60 were audited; the rule fixed in advance needed 57 correct. The audit found 53,
so nDCG@10 and recall@10 are not reported. Six of the seven corrections lowered the model's grade:
it is lenient, mostly calling partial matches relevant. On the 36 H2 pairs it agreed with the
human grades 29 times out of 36. H2 itself uses only human grades.

## Capability tags: micro-F1 0.63 against 0.80

On the 51 test notices labelled defence-relevant, the model's tags reach 0.63;
keywords 0.24. Both assign about one tag per notice (1.1 human, 1.0 the language model), so the errors are
disagreements over which class, not over-tagging. The 12 classes overlap (maintenance of a radio
is both mro_logistics and c4isr_electronics), so a notice can fairly carry either.
During labelling, the space class was found late and two satellite tenders were first tagged
communications; they were corrected in the train split before any scoring. Next: fewer, broader
classes or a primary-tag rule.

## Single labeller, fast labelling, and possible drift

All relevance and capability labels come from one person, so agreement between labellers was
never measured. The guideline was revised once (v2, before the test set) to settle generic
goods and the meaning of security.

The label timestamps raise two concerns, found on 2026-11-29 in an outside review:

- **Pace.** The 398 train labels took about 3.5 hours in three sittings (median 12 seconds
  between labels). The 202 test labels took about an hour; 182 of them in one 39-minute
  sitting, median 7 seconds per label. Many notices are obvious at a glance (food, cleaning),
  but borderline ones deserve more.
- **Drift between train and test.** In the stratum that carries the headline (seed notices
  outside CPV 35), 73% of train notices were labelled relevant (63 of 86) against 45% of test
  notices (28 of 62); Fisher's exact test p = 0.0006. The split is by date (train 2024 to
  December 2025, test December 2025 to November 2026), so the notices themselves may differ:
  within train, 2024 notices were 78% relevant and 2025 notices 70%. Date and labeller drift
  cannot be separated with one labeller.

Effect on the headline: the classifier-free estimate is 73% on train labels and 64% on test
labels; the classifier-based H, which uses test precision, is 64%. Both clear the 20% target by
a wide margin, so H1 holds either way, but the point estimate is not certain to within ten
points.

What would settle it, both built and waiting for labels (`make agreement-pages`): a blind
re-label of 100 gold notices by the same person (self-agreement) and the 202 test notices by a
second labeller who reads the guideline first. `python -m src.agreement` reports Cohen's kappa
in RESULTS.md.

## Supplier resolution: F1 0.81 against 0.90 (A13, A21)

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

## Trends: an event link that was an artefact (A24)

The first run of the event study used all flagged notices. Its strongest result, Polish
drone tenders up 475% in the six months after Russian drones entered Polish airspace
(September 2025), was almost entirely Polish agricultural schools buying tractors and crop
drones under a recovery-fund programme. Buyers have one CPV code for drones, 35613000, and it
sits in the defence division, so the classifier flags them. The main trend population is now
the defence core, defined by who buys (a buyer whose main activity is defence or public order
and safety, the defence directive, or a reviewed defence buyer); notices are also counted once
per procedure, because corrections republish the same call. Both changes came after seeing the
first run and are disclosed in SPEC.md A24. In the core, the same test still shows a rise
(0.4 to 1.2 procedures a month, from Romanian, Lithuanian, Estonian and Finnish military, border
and rescue buyers), but on a handful of notices, and 2 of 14 tests reaching the floor p-value is
what chance alone would produce.

## Fixed: Spain's platform firewall

PLACSP's firewall blocked the client after a day of retries and answered with an HTML error
page, which overwrote 141 MB of a partially downloaded archive. The downloader now rejects any
response that is not a ZIP file and waits 15 minutes when blocked. All 34 monthly archives
arrived.
