# Tenderscope

What share of defence-relevant European procurement notices sit outside CPV division 35?

**Status: week 1.** Ingestion works. No notice is labelled, so there is no result yet. Raw route
counts in [docs/pool_report.md](docs/pool_report.md) are not the answer.

```
make all          # lint, tests, schema, pool backfill (resumable), report
make data-daily   # trailing 7 days
make data-full    # all 2.5M notices, hours
make checks       # live access checks
```

- [SPEC.md](SPEC.md): definitions, estimator, targets. Committed before pipeline code.
- [docs/access_checks.md](docs/access_checks.md): what each source allows.

## Limits

- TED shows only above-threshold or voluntarily published notices. Much defence spending is
  exempt (for example Article 346 TFEU) and never appears.
- Single-valued totals only: notices with several values are left null until week 5.
- Classifier misses outside the pool and the expansion are invisible to the estimate.

Intended use: market and policy analysis from public notices.
