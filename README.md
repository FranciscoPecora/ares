# Tenderscope

What share of defence-relevant European procurement notices sit outside CPV division 35?

**Status: weeks 2 to 6 built, waiting on labels.** All 2,490,139 TED notices since 2024 are
downloaded; embeddings are running. No notice is labelled yet, so there is no result. Raw counts in
[docs/pool_report.md](docs/pool_report.md) and [docs/analytics.md](docs/analytics.md) describe the
seed set, not the answer.

What still needs a person (labels are made blind to every system, so they cannot be automated):

| Step | Command | Who |
|---|---|---|
| 30 practice labels, then guideline v2 | `make practice` | you |
| Review the buyer list | edit `gold/buyers.csv`, `make buyers-accept` | you |
| 600 relevance labels + capability tags | `make gold` (after embeddings) | you |
| 300 supplier pairs | `make suppliers-pairs` | you |
| Retrieval judgements, 40 queries | `make search-pool` (after embeddings) | you |
| LLM systems | put `ANTHROPIC_API_KEY` in `.env` | you |
| Daily job | push to GitHub; `.github/workflows/daily.yml` runs | you |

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
