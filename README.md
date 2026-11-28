# Ares

How many of Europe's defence tenders sit outside CPV 35, the code analysts use to find them?

**64%** of defence-relevant notices on TED, the EU's procurement journal, carry no CPV 35 code
(95% interval 53% to 74%), across all 2,490,139 notices from January 2024 to November 2026 in
24 languages.

- Site: https://franciscopecora.github.io/ares/ (findings, and an explorer with a map and
  search over 57,585 flagged notices)
- The finding, in two pages: [docs/FINDING.md](docs/FINDING.md)
- Every number, generated from `eval/`: [docs/RESULTS.md](docs/RESULTS.md)
- Every missed target and why: [FAILURES.md](FAILURES.md)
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
   every model. The language model provides an English translation as a reading aid only (A20).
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
make site            # site/ only
make spain           # PLACSP, own table
```

## Limits

- One person labelled everything; agreement between labellers was not measured.
- TED shows only notices above the EU thresholds or published voluntarily. Contracts exempt
  under Article 346 TFEU never appear.
- "Defence-relevant" includes support services bought for armed and state security forces
  (maintenance, construction, transport, fuel), as in the guideline. A weapons-only definition
  would give a lower share.
- Classifier misses outside the seed and expansion are invisible to the estimate.

Public data from TED and PLACSP. Only derived fields are published; every record links to its
source. No personal data. Intended use: market and policy analysis.
