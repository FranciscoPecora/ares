# Ares Project: specification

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

**2026-11-26, weeks 3 to 6 fixed in advance, before any label and before any search run.**

- A10. **B1 keyword baseline.** A notice is positive if its embedded text (A4) matches any term
  in `keywords.defence` (config.yaml), case-insensitive, whole-word prefix. The list covers the
  official TED languages and is fixed here. B0 and B1 are scored on the same test split as
  every other system.
- A11. **Capability tags.** The 12 classes are the plan's. During labelling, every notice
  labelled defence_core or dual_use also gets one or more capability tags. The tagger is scored
  on the test-split notices that carry tags; if they number fewer than 200, n is reported next
  to micro-F1 and the shortfall stays in the README. Baseline: one keyword list per class in
  `keywords.capability`, fixed here.
- A12. **Retrieval.** The 40 queries in `eval/queries.yaml` (15 EN, 15 ES, 10 PT) are written
  before any system is run on them and never edited after. Search corpus: eForms pool notices
  plus the expansion. Judging pool: union of the top 30 of each system (B-search, dense,
  hybrid), shown in random order with system hidden. Grades: 2 relevant, 1 partly, 0 not.
  nDCG@10 uses the grades; recall@10 counts grade 2 only. B-search is BM25 on TED's English
  title. Hybrid is BM25 over the original-language and English text plus bge-m3 cosine,
  merged by reciprocal rank fusion with k = 60. **H2** is the share of ES and PT queries with
  a grade-2 German- or Polish-language notice in the top 10, among ES/PT queries whose judging
  pool holds at least one; the number of queries excluded this way is reported.
- A13. **Supplier resolution.** Records: winner name, country and identifier on eForms pool
  notices. Candidate pairs share a country. 300 pairs are drawn, 100 from each third of
  name-similarity (Jaro-Winkler on normalised names), so both classes appear, and labelled
  same or different blind to every system. Baseline: exact match on lower-cased name. System:
  same identifier means same, else Splink on name, country and city, trained without labels
  (EM). The match threshold is 0.5 probability, fixed here, so all 300 pairs are test.
- A14. **Analytics** (descriptive, no target), by buyer country, capability and quarter:
  value sums use EUR notices only, and the share left out is reported. HHI is over awarded EUR
  value per supplier cluster (A13). Single-bid rate is the share of lot results reporting
  exactly 1 received tender. Days to award is from the first competition notice of a procedure
  to its first winner decision date. Cross-border share is awards whose winner country differs
  from every buyer country, among awards with both known.
- A15. **Freshness.** A notice is fresh if its first `ingested_at` is within 24 h of 12:00
  Europe/Brussels on its publication date. Measured from the first day the daily job runs.
- A16. **Spain.** PLACSP Atom entries go to their own table. They never enter H, H_all or any
  TED metric.
- A17. **Value outliers.** Disclosed: added after the first analytics run showed a Greek total of
  about EUR 1 trillion, caused by single award notices reporting values like EUR 1.07 trillion
  (decimal-separator errors). Award values above `analytics.value_cap_eur` (EUR 5 bn per
  notice) are left out of every value sum and HHI, and their count is reported per group. This
  touches descriptive tables only, never H, H_all or a target.
- A18 (before any pair is drawn). **Supplier records, made concrete.** TED returns winner names,
  countries, identifiers and cities as separate lists, so records come from single-winner
  notices only. City is TED's `winner-city`, fetched for those notices. "Thirds of
  name-similarity" means terciles of Jaro-Winkler among candidate pairs (same country, sharing
  a name token of 4+ characters held by at most 200 records in that country). The identifier is
  a Splink comparison rather than a hard rule, because some notices list identifiers that do not
  belong to the winner; this replaces "same identifier means same" in A13.
- A19 (before the judging pool is drawn; no retrieval result seen). **Pool depth 20.** The
  judging pool is the union of each system's top 20, not top 30, to fit the judging into the
  time available. nDCG@10 and the H2 top-10 test only need the top 10 judged; recall@10 and H2
  eligibility now count grade-2 notices found within each system's top 20, which can only
  make H2 eligibility stricter (fewer eligible queries), never inflate a hit rate.
- A20 (before any gold notice is labelled). **English reading aid.** The labeller does not read
  most corpus languages, and TED's English title alone is too thin to label from. Label pages
  show a full English translation of title, lots and description, made by
  `llm.translate_model` with a prompt that
  forbids judging or summarising; the original text stays one click away. It is applied to
  every split alike, so train and test are labelled under the same conditions. Disclosed
  limitation: the translation is model output, so gold labels are not fully independent of
  an LLM's reading of the text, which may slightly favour the LLM rubric system.
- A21 (before any supplier pair is labelled). **Supplier pair labels by the language model, audited.**
  To fit the deadline, the 300 pairs are labelled by `llm.pairs_model`,
  which sees only the two records (name, country, city, identifier) and the same rules the
  label page gives, never Splink's or the baseline's output. The human audits a random 60
  (20 per similarity tercile, seed `suppliers.seed`), marking each answer right, wrong or
  unsure. Rule fixed now: if at least 57 of the 60 are right (95%), the the language model labels are the
  test labels, with audit corrections applied; otherwise the human labels all 300. The audit
  agreement is reported next to every supplier F1. Added after seeing only the label counts
  (the language model: 21 same, 278 different, 1 cannot_tell; no system scored): every pair the language model marks
  same or cannot_tell is also audited and corrected, because F1 rests on the few same pairs.
  The 95% rule applies to the random 60 only, which keeps that agreement rate unbiased. Disclosed limitation: the supplier test
  labels are AI labels with a human audit, not independent human labels. H1 and H2 are
  unaffected.
- A22 (before any retrieval pair is graded). **Retrieval grades outside H2 by the language model,
  audited; H2 graded by the human only.** The human has no time for all 1,572 pool pairs.
  H2 needs only the 36 pairs that join a Spanish or Portuguese query to a German or Polish
  notice; the human grades those, on the usual judging page, without seeing any the language model
  grade, and H2 is computed from them alone. Every pool pair is also graded by
  `llm.judge_model`, which sees what the judging page shows (question,
  "what counts", notice with the A20 English reading aid) and never the system or rank.
  The human audits a random 60 of the 1,536 non-H2 pairs (seed `suppliers.seed`), seeing
  The model's grade, and marks it right, wrong (with the correct grade) or unsure. Rule fixed
  now: if at least 57 of the 60 are right, the model's grades (with audit fixes) are the labels
  for nDCG@10 and recall@10; otherwise nDCG and recall are not reported. The model's grades on
  the 36 H2 pairs are compared with the human's as a blind agreement figure, reported next
  to nDCG. Disclosed limitation: secondary search metrics rest on AI grades with a human
  audit, not independent human grades. H1 and H2 are unaffected.
- A23 (exploratory, added after H2 was seen; disclosed). **Query translation before the
  keyword search.** H2 missed (hybrid 30%). Diagnosis: a Spanish query shares almost no
  words with a German or Polish notice, so BM25 adds noise to the hybrid. `src/search_xl.py`
  has the language model (`llm.translate_model`) translate each Spanish and Portuguese query into
  English, German and Polish (query text only, never "what counts"), then runs BM25 on the
  four versions together (`hybrid_xl`) and on English titles with the English version
  (`bm25_title_en_xl`). The 44 new German/Polish pairs these systems surfaced were graded by
  the human, with the A20 reading aid. Not confirmatory: designed after the outcome and
  scored on the same queries. The official H2 stays the frozen hybrid. The fair comparison
  is the original 10 eligible queries; the 8 queries that became eligible only through
  notices the new systems found favour those systems and are reported for completeness.
- A24 (exploratory, added 2026-11-28 after all confirmatory results). **Trends, events and
  forecasts.** `src/trends.py` counts new procurements (competition and direct-award notices,
  one per procedure) per month, buyer country and sector, and reports growth, an event study
  and forecasts in `docs/TRENDS.md`. No target and no causal claim. Fixed before any number was
  computed and committed in `ba37654`: the event list with dates, sources, expected sectors,
  countries and windows (`eval/events.yaml`), the sector rules and windows (`config.yaml`
  trends). Event effect: change after the event against the 12 months before, net of a control
  series (same sector in other countries, or all non-defence TED notices for pan-European
  events), with a placebo p-value from every other feasible month. Forecasts: seasonal naive,
  12-month mean and a Poisson trend with month effects, chosen per series by a rolling
  backtest. Two changes made after seeing the first run, disclosed: (1) the main population
  became the **defence core** (flagged notices whose buyer's main activity is defence or public
  order and safety, or under the defence directive, or from a reviewed defence buyer), because
  the largest event link was Polish agricultural schools buying crop drones coded CPV 35613000;
  all flagged notices are still reported alongside. (2) Notices are counted once per procedure,
  because corrections republish the same call.
- A25 (added 2026-11-29 to 2026-12-10, after all results; disclosed). **Checks and site work
  after an outside review.** None changes a frozen number. Added: the SPEC section 3 items
  that had not been reported (defence_core alone, main-code and per-procedure sensitivity,
  per-stratum recall, stratum sizes); a label-only estimate and prediction-powered inference
  beside H; the share by value; the rule "in the seed" as baseline B2; Wilson intervals for H2;
  agreement tooling (blind re-label, second labeller, Cohen's kappa); a confirmation round on
  post-freeze notices, planned in docs/CONFIRMATION.md before any draw. The estimate's population
  is pinned to notices up to 24 November 2026 (config estimate.last_day); later notices are
  flagged the same way for the site only (src/refresh.py). Explorer titles are machine-translated
  by the bulk model as a reading aid, never used as data for any estimate. The daily job is
  scheduled three times a day and logs one run per Brussels day, because GitHub delays or drops
  scheduled runs.
