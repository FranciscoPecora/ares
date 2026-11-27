# Ares Project

What share of defence-relevant European procurement notices sit outside CPV division 35?

**Status: labelling.** All 2,490,139 TED notices since 2024 are downloaded and embeddings are
finishing. Results so far are in [docs/RESULTS.md](docs/RESULTS.md); H1 and H2 wait on the gold
labels. Raw counts in [docs/pool_report.md](docs/pool_report.md) and
[docs/analytics.md](docs/analytics.md) describe the seed set, not the answer. Spain's national
platform is in its own table: [docs/spain.md](docs/spain.md).

| Step | Command | Status |
|---|---|---|
| 30 practice labels, guideline v2 | `make practice` | done |
| Buyer list review | `make buyers-accept` | done, 231 buyers |
| Supplier pairs (the language model labels, human audit, A21) | `python -m src.pairs_llm` | done; Splink F1 0.81, see FAILURES.md |
| 600 relevance labels + capability tags | `make gold` (after embeddings) | next |
| Retrieval judgements, 40 queries | `make search-pool` (after embeddings) | next |
| Everything after the labels | `make results` | then |
| Daily job | push to GitHub; `.github/workflows/daily.yml` runs | to do |

Labels are made by a person, blind to every system. The label pages show a full English
translation by the language model as a reading aid (A20), never a label suggestion.

```
make all          # lint, tests, schema, pool backfill (resumable), report
make data-daily   # trailing 7 days
make data-full    # all 2.5M notices, hours
make checks       # live access checks
make analytics    # value, single-bid rate, days to award, cross-border share, HHI
make spain        # PLACSP feed (own table, never in a TED metric)
make site         # static search page in site/
```

- [SPEC.md](SPEC.md): definitions, estimator, targets. Committed before pipeline code.
- [docs/access_checks.md](docs/access_checks.md): what each source allows.

## Limits

- TED shows only above-threshold or voluntarily published notices. Much defence spending is
  exempt (for example Article 346 TFEU) and never appears.
- Single-valued totals only: notices with several values are left null until week 5.
- Classifier misses outside the pool and the expansion are invisible to the estimate.

Intended use: market and policy analysis from public notices.
