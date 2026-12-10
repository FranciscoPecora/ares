# Finding: most European defence tenders sit outside CPV 35

Francisco Pecora, Ares, November 2026. Questions, estimator and targets fixed in [SPEC.md](../SPEC.md) on
24 November 2026, before any notice was labelled. Every number below is generated from `eval/`
into [RESULTS.md](RESULTS.md); later changes to the plan are listed as amendments in SPEC.md.

## The answer

Market trackers and analysts find European defence tenders by filtering TED, the EU's
procurement journal, on CPV division 35 ("security, fire-fighting, police and defence
equipment"). That filter misses most of them.

**64% of defence-relevant notices on TED carry no CPV 35 code** (95% interval 53% to 74%).
H1 asked for at least 20%: **met**, by a wide margin. Even against every defence-related code
the project knows (A9), 55% (45% to 64%) carry none.

Four checks point the same way. From the 600 hand labels alone, with no classifier, the share
is 70% (65% to 75%): each stratum's sample is random, so its labelled rate estimates the
stratum's. For defence_core alone (excluding dual-use) it is 70% (57% to 82%). Counting each
procedure once instead of each notice: 63% (52% to 74%). Judging by the main code only: 75%
(68% to 82%). By contract value, where values are published (37% of award notices), the share
is lower, about 47%: the notices outside CPV 35 are smaller contracts on average. Prediction-powered
inference (Angelopoulos et al., 2023), which keeps the classifier's predictions for every notice
but corrects them by the classifier's measured errors on the test labels, gives 72% (61% to
85%).

Population: all 2,490,139 TED notices published from 1 January 2024 to 24 November 2026, in
24 languages; the estimate covers the 2,461,216 eForms notices.

## What "defence-relevant" means here

The labelling guideline ([docs/labelling_guideline.md](labelling_guideline.md)) counts a notice
as defence-relevant when it is bought for armed forces or state security forces (armed forces,
national police, border guard, coast guard, intelligence, customs enforcement) and is specific
to that use, or is dual-use. That includes the support a military runs on: maintenance and
repair, construction on bases, vehicles and parts, transport, fuel, software and
communications. Generic goods (food, office supplies) are not defence-relevant whatever the
buyer.

This is deliberately the defence market as a whole, not weapons alone. A reader who thinks of
defence procurement as weapons and ammunition should expect a lower share under that narrower
definition.

## Why the code misses them

CPV 35 is an equipment division. Buyers code everything else under the ordinary divisions. Of
the 172 notices labelled defence-relevant by hand, 114 have no CPV 35 code; the most common
divisions among them are repair and maintenance (50), transport (60), vehicles and parts (34),
construction (45), fuel (09) and software (48). A frigate refit, a barracks renovation or tank
spare parts are normally not coded 35.

## How it was measured

1. **Seed.** 87,300 notices carry a defence code, fall under the defence directive
   (2009/81/EC), or come from one of 231 defence buyers reviewed by hand.
2. **Expansion.** Every eForms notice was embedded with bge-m3; the 20,000 closest to 256 seed
   centroids, with no defence code, form a third stratum.
3. **Labels.** 600 notices (150 seed with CPV 35, 150 seed without, 300 expansion), labelled
   by one person to a written guideline, blind to every model. The newest 202 are the test set,
   scored once.
4. **Estimate.** A logistic-regression classifier on the embeddings flags notices in each
   stratum; each stratum's count is weighted by the classifier's precision on the test set.
   2,000 stratified bootstrap draws give the interval.

The correction matters because the classifier is imprecise (below). Its precision is similar
inside and outside CPV 35 (0.56 and 0.51), so the share is stable even though many flagged
notices are wrong.

## Limits

- **One labeller, possibly drifting.** All relevance labels come from one person. No
  agreement was measured. In the seed-outside stratum, 73% of train notices (2024 to 2025)
  were labelled relevant against 45% of test notices (2026), p = 0.0006: newer notices may
  differ, or the labelling drifted. The label-only estimate is 73% on train labels and 64% on
  test labels, so H1 holds either way ([FAILURES.md](../FAILURES.md)).
- **An imprecise classifier.** Test precision 0.53 against a 0.90 target. The share is
  corrected for it, but the country chart on the site shows raw flagged notices.
- **Only what reaches TED.** Notices below the EU thresholds and contracts exempt under
  Article 346 TFEU never appear. In Spain, the one national platform covered, 87% of
  Ministry of Defence tenders are below the EU threshold and 90% have no TED notice
  ([spain.md](spain.md)).
- **Classifier misses outside the strata** (notices that are neither seed nor expansion) are
  invisible to the estimate, so the true share is if anything higher.

## Second question: search across languages

H2 asked whether a Spanish or Portuguese query finds a relevant German or Polish notice in the
top 10 at least 75% of the time. **Missed: 30%** (3 of 10 eligible queries, hybrid search).
Dense search alone reached 50%; the keyword half of the hybrid adds noise across languages.
An exploratory follow-up after the result (A23) translated the query before the keyword
search: the hybrid rose to 40% on the same queries. Still short of the target; details in
[FAILURES.md](../FAILURES.md).

## What grew, and whether events moved it (exploratory)

Among procedures by defence and security buyers, the 12 months to November 2026 were up 2% on
the 12 before, against 3% for TED overall. Only defence software (+23%) grew beyond noise;
training and simulation fell (−27%). Ammunition and missiles (+16%) and naval (+15%) cleared
zero in the window to October and no longer do one month later, which shows how fragile
12-month comparisons of a few hundred procedures are. Portugal (+55%), Norway (+48%) and
Lithuania (+43%) led the countries; France fell (−20%). Of 14 event tests fixed in advance, two
show a rise few other months match (drones around the Baltic after the September 2025
incursion; Polish security buying after the November 2025 rail sabotage), about what chance
alone gives. Big policy moves (ReArm Europe, the German debt-brake reform, the NATO
5% pledge) show no visible step in tender counts within 12 months. Details, forecasts and the
artefact that nearly became a headline: [TRENDS.md](TRENDS.md).

## Related work and method

The European Commission's 2016 evaluation of the defence directive (COM(2016) 762) and FFI's
survey of TED award notices (Andås, 2016) describe notices that use the directive or defence
codes; Ares measures what lies outside them. The estimator is a classify, count and correct
quantifier (Forman, 2008); prediction-powered inference (Angelopoulos et al., 2023) addresses
the same setting of few labels beside many predictions and is reported beside it.

## What would make it stronger

- A second labeller and a fresh test set: the confirmation round in
  [CONFIRMATION.md](CONFIRMATION.md) is drawn from notices published after the freeze and is
  planned before any label.
- A stronger classifier (an LLM rubric on a larger model, or the classifier and the rubric
  combined), confirmed on a fresh, unseen test set.
- National platforms beyond Spain, where most defence tenders by count actually appear.
