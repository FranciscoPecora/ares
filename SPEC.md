# Tenderscope: specification

Question: **what share of defence-relevant European procurement notices sit outside CPV
division 35?**

Written before any pipeline code. Targets come from the build plan of 11 Nov 2026 and are not
changed here.

**Disclosure.** API probing for this spec returned aggregate counts (docs/access_checks.md),
including that about 74% of notices citing Directive 2009/81/EC carry no division-35 code.
So the author knew H1 was likely to hold *before* this file was committed. H1's 20% threshold
predates those counts; the definitions below do not, and section 3 fixes the strictest reading
for that reason.

## 1. Scope

- TED notices published from 2024-01-01 onward.
- **Correction to the plan:** January 2024 is not purely eForms. On 2024-01-03, 6 of 12
  directive-2009/81 notices were legacy-schema, with no procedure identifier, no description
  and no main-classification field. Every notice gets `schema_era` = `eforms` or `legacy`.
  Headline figures use `eforms` only, as H1 says "eForms era".
  Operational test: `notice-subtype` present means `eforms`.
- Spain and Portugal national layers and EDF calls are separate tables and never enter the
  headline.

## 2. Seed set, pool and expansion

Seed (plan): CPV 35, 506, 734, 7522; Directive 2009/81/EC; buyers on a compiled list.
All four CPV families were confirmed against the official list (docs/access_checks.md).

Pool = seed plus two collection routes that are **not** seed:

- `activity`: buyer declares main activity `defence`. Used to draft the buyer list.
- `cpv_extra`: codes with explicitly military labels that the plan's families miss, for example
  50840000 "Repair and maintenance services of weapons and weapon systems".

A CPV route matches **any** code on the notice (main or additional, any lot).

Expansion: the 20,000 non-seed notices nearest the seed in bge-m3 space. This needs the full
corpus (about 2.49 million notices), collected by `make data-full`.

## 3. Definitions

- **Outside 35**: no code on the notice, main or additional, in any lot, starts with 35. This is
  the strict reading: it credits the code search with every hit it could make.
  Sensitivity: main procedure code not in 35.
- **Unit**: the notice. One procedure yields several notices (planning, competition, result,
  change). Sensitivity: the procedure, deduplicated on `procedure-identifier`.
- **defence_core**: bought for armed forces or defence-ministry military use, or a product with
  no realistic civil use. **dual_use**: named security or defence use, but the product is equally
  sold to civil users. **not_defence**: the rest, including fire-brigade and municipal-police
  buys inside CPV 35, and generic buys (food, cleaning) by defence buyers.
  The labelling guideline (week 2) refines borders with examples and cannot move them.
- **Hidden-demand share** H = relevant notices outside 35 / all relevant notices, where
  relevant = defence_core or dual_use. Also reported for defence_core alone.

### Estimator

The gold set is 300 seed and 300 expansion, not proportional to either population, so pooled
test precision would be biased. Stratify by {seed, expansion} x {inside 35, outside 35}:

    H = sum over outside strata of N_s * p_s  /  sum over all strata of N_s * p_s

N_s is the classifier-positive count in stratum s, p_s is test precision in that stratum. 95%
interval by stratified bootstrap over the test labels. A stratum with fewer than 15
classifier-positive test items is merged with its neighbour and the merge is reported.
Precision correction handles false positives only. Relevant notices the classifier misses, or
that lie outside pool and expansion, are not recovered; per-stratum recall is reported beside H.

## 4. Hypotheses

- H1: H >= 20%. Supported if the lower bound is >= 20%, rejected if the upper bound is < 20%,
  otherwise undecided.
- H2: for Spanish and Portuguese queries, a relevant German or Polish notice is in the top 10
  at least 75% of the time.

## 5. Targets

| Metric | Definition | Target |
|---|---|---|
| Relevance precision | core + dual vs not, test split | >= 0.90 |
| Relevance recall | same | >= 0.85 |
| Hidden-demand share | section 3 | report with 95% interval |
| Capability micro-F1 | 12 classes, 200 notices | >= 0.80 |
| nDCG@10 | 40 queries, per language | >= 0.75 |
| Cross-language recall@10 | EN/ES/PT queries | >= 0.75 |
| Supplier pairwise F1 | 300 pairs | >= 0.90 |
| Freshness | ingested within 24 h of publication | >= 95% |
| Reliability | consecutive successful daily runs | 30 |

All with 95% bootstrap intervals where a sample is involved.

## 6. Evaluation rules

Relevance: 600 labels, 400 train and 200 test, **split by publication date**. Tune on train only.
Test is scored once per release; every run is a row in eval/results.csv. Missed targets stay in
the README. Baselines: B0 CPV 35 rule, B1 keyword list, then logistic regression on
embeddings, SetFit, LLM rubric. Ship the cheapest that hits target.

## 7. Ingestion contract

- Page by date window. A window above the 15,000-result cap is halved until it fits; a single
  day above the cap is an error, never a silent truncation.
- A window is written only if unique notices received equal the server's `totalNoticeCount`.
- Writes are atomic and a closed window is never re-fetched, so a run can be resumed.
- No e-mail, phone or contact-person fields are requested. Supplier names can be sole traders,
  so publication is limited to what TED itself publishes.

## Amendments

**2026-11-25, week 2, before any label.**

- A1. Non-seed means no CPV 35 code, so the expansion is always outside 35. The strata in
  section 3 are therefore three: seed inside 35, seed outside 35, expansion.
- A2. The 300 seed labels are drawn 150 inside and 150 outside. N_s weights undo this.
- A3. Expansion distance: highest cosine between the notice and any of 256 k-means centroids of
  the eForms seed embeddings (seeded, config.yaml).
- A4. Embedded text is title, lot titles and description in the original language. TED's English
  notice title contains the CPV label, and is excluded so a classifier cannot learn the code.
- A5. At most one gold notice per procedure, so a procedure cannot straddle the date split.
- A6. Labels are made blind to CPV, legal basis and route.
- A7. `cannot_tell` labels are excluded from scoring and their count per stratum is reported.
- A8. eForms notices only.
- A9 (2026-11-26). **Second measure: outside every defence-labelled code.** H_all uses the same
  estimator as H, but "outside" means no code on the notice starts with any prefix in
  `defence_codes` (config.yaml): division 35, the 506, 734 and 7522 families, and the
  `cpv_extra` codes whose official label names military or weapons use. H answers "what does a
  CPV 35 search miss"; H_all answers "what would no defence-code search find". H stays the
  headline, because H1 is stated on it. H_all is reported beside it with its own 95% interval
  and no target. The code list is fixed here, before any label; strata stay as in A1.
