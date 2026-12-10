# Ares

How many of Europe's defence tenders sit outside CPV 35, the code analysts use to find them?

By Francisco Pecora, November 2026. [Who did what](#who-did-what) is set out below.

**64%** of defence-relevant notices on TED, the EU's procurement journal, carry no CPV 35 code
(95% interval 53% to 74%), across all 2,490,139 notices from January 2024 to November 2026 in
24 languages. Against every defence-related code, not just CPV 35, the share is 55% (45% to
64%). Estimated from the hand labels alone, with no classifier, it is 70% (65% to 75%); by
prediction-powered inference, which corrects the classifier with the labels, 72% (61% to 85%). By
contract value, where values are published, it is lower: about 47%.

"Defence-relevant" means bought for armed forces or state security forces (police, border
guard, coast guard, customs enforcement, intelligence) and specific to that use, or dual-use,
including the support they run on: maintenance, construction, transport, fuel, software.

- Site: https://franciscopecora.github.io/ares/ (findings, and an explorer with a map and
  search over 57,585 flagged notices)
- The finding, in two pages: [docs/FINDING.md](docs/FINDING.md), also as a
  [PDF](docs/ares-finding.pdf)
- Every number, generated from `eval/`: [docs/RESULTS.md](docs/RESULTS.md)
- Every missed target and why: [FAILURES.md](FAILURES.md)
- What only the embedding expansion finds: [docs/EXPANSION.md](docs/EXPANSION.md)
- The confirmation round, planned before any draw: [docs/CONFIRMATION.md](docs/CONFIRMATION.md)
- What grew, whether news events moved tenders, and a 6-month forecast:
  [docs/TRENDS.md](docs/TRENDS.md) and the site's [trends page](https://franciscopecora.github.io/ares/trends.html)
- The plan, fixed before any label, with dated amendments: [SPEC.md](SPEC.md)

## Results

| Question | Target | Result |
|---|---|---|
| H1: share of defence-relevant notices outside CPV 35 | >= 20% | **64%** (53% to 74%), met |
| H2: Spanish/Portuguese query finds a German/Polish match in the top 10 | >= 75% | **30%**, missed |
| Relevance classifier precision / recall | 0.90 / 0.85 | 0.53 / 0.78, missed |
| Capability tags micro-F1 | 0.80 | 0.63, missed |
| Supplier resolution F1 | 0.90 | 0.81, missed |
| Label agreement (kappa) | not set | not measured yet: one labeller (see FAILURES.md) |

Sensitivity checks from the spec: main code only 75% (68% to 82%); one count per procedure
63% (52% to 74%); defence_core alone 70% (57% to 82%). The rule "the notice is in the seed"
scores precision 0.42 and recall 0.86 on the test set, against the classifier's 0.53 and 0.78;
the embedding expansion adds about 5% of the hidden notices.

The share is corrected for the classifier's precision in each stratum, so H1 holds despite the
classifier's misses. Spain's national platform is a separate table
([docs/spain.md](docs/spain.md)): 87% of its Ministry of Defence tenders are below the EU
threshold and never reach TED.

## How it works

1. **Ingest** every TED notice since 2024 through the TED API, one day per request, each day
   checked against the server's count (`src/ted.py`). Spain's PLACSP archives are a second
   source (`src/placsp.py`).
2. **Seed**: 87,300 notices with a defence code, under the defence directive, or from one of
   231 defence buyers reviewed by hand (`src/buyers.py`).
3. **Embed** all 2.46M eForms notices with bge-m3 on a laptop GPU (`src/embed.py`); the 20,000
   nearest to 256 seed centroids form the expansion stratum (`src/gold.py`).
4. **Label** 600 notices by hand to [a written guideline](docs/labelling_guideline.md), blind to
   every model. Claude provides an English translation as a reading aid only (A20).
5. **Classify** with logistic regression on the embeddings, against CPV, keyword and LLM-rubric
   baselines (`src/classify.py`); the newest 202 labels are the test set, scored once.
6. **Estimate** the share per stratum, weighted by test precision, with a bootstrap interval.
7. **Search**: BM25 and dense retrieval fused by reciprocal rank (`src/search.py`), judged on
   40 queries frozen in advance; query translation is an exploratory add-on (`src/search_xl.py`).
8. **Suppliers**: winners linked across spellings and identifiers with Splink
   (`src/suppliers.py`).
9. **Trends** (exploratory, A24): monthly procedures per sector and country, an event study
   against events fixed in advance (`eval/events.yaml`) with placebo tests, and forecasts kept
   only where they beat "same month last year" in a backtest (`src/trends.py`).
10. **Publish** a static site from derived fields only (`src/site.py`, `src/landing.py`) to
   GitHub Pages; a daily GitHub Action refreshes the data and logs freshness.

## Run it

Python 3.12 and [uv](https://docs.astral.sh/uv/). LLM steps need `ANTHROPIC_API_KEY` in `.env`
(never committed). Downloaded and derived data stay in `data/` (git-ignored).

```
make lint test       # ruff and pytest
make data-full       # all 2.5M TED notices; hours, resumable
make embed           # bge-m3 embeddings; long, resumable
make gold            # draw and translate the 600-notice sample, build label pages
make results         # every score in eval/, then docs/RESULTS.md and the site
make trends          # growth, event study, forecasts
make refresh         # fetch, embed and flag notices after the freeze (site only), translate titles
make confirm-sample  # draw the confirmation sample (once), then label it
make confirm-score   # score the confirmation round
make site            # site/ only
make spain           # PLACSP, own table
```

## Who did what

**Francisco Pecora** chose the question and the two hypotheses and set the targets; reviewed
231 candidate defence buyers by hand; labelled all 600 gold notices for relevance and
capability, blind to every model; graded the 80 cross-language search pairs that decide H2 and
its follow-up; audited 60 of Claude's search grades and its supplier pair labels; made the
judgement calls recorded as amendments in SPEC.md; and reviewed every result.

**Claude** (Anthropic), through Claude Code, wrote most of the Python, the site and the
documents, including drafts of SPEC.md, under the author's direction and review. Claude was
also a component inside the pipeline, always cached and never used as a gold label: English
translations as a reading aid for labelling (A20), the LLM-rubric baseline, capability tags,
and supplier and search grades that the author audited (A21, A22).

## Related work and methods

- European Commission (2016), *Evaluation of Directive 2009/81/EC on public procurement in the
  fields of defence and security*, COM(2016) 762 and SWD(2016) 407: how much defence
  procurement uses the defence directive.
- Andås, H. (2016), *Tenders in European Defence Procurement: selective TED Publication Survey
  2015*, FFI report 16/02114: a survey of TED award notices for defence and security.
- Forman, G. (2008), "Quantifying counts and costs via classification", *Data Mining and
  Knowledge Discovery* 17: the classify, count and correct family that the estimator belongs to.
- Angelopoulos, A. et al. (2023), "Prediction-powered inference", *Science* 382: inference from
  a small labelled sample beside many model predictions, the same setting.

Ares differs from the first two by measuring demand outside the defence code and directive,
across all of TED and every language, rather than describing notices that use them.

## Cite

See [CITATION.cff](CITATION.cff). Code under the MIT licence ([LICENSE](LICENSE)); TED and
PLACSP data are reused under their own terms (Commission Decision 2011/833/EU for TED).

## Limits

- One person labelled everything, quickly, and the relevant rate in the headline stratum
  differs between train and test (73% against 45%); agreement has not been measured yet.
  A blind re-label and a second-labeller page are ready (`make agreement-pages`).
- TED shows only notices above the EU thresholds or published voluntarily. Contracts exempt
  under Article 346 TFEU never appear.
- "Defence-relevant" includes support services bought for armed and state security forces
  (maintenance, construction, transport, fuel), as in the guideline. A weapons-only definition
  would give a lower share.
- Classifier misses outside the seed and expansion are invisible to the estimate.

Public data from TED and PLACSP. Only derived fields are published; every record links to its
source. No personal data. Intended use: market and policy analysis.
