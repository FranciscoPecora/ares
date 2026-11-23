.PHONY: all lint test schema data data-daily data-full report checks
UV ?= uv

# End to end: pool, report. `data` takes a while on first run and resumes.
all: lint test schema data report

lint:
	$(UV) run ruff check src tests
	$(UV) run ruff format --check src tests

test:
	$(UV) run pytest -q

schema:
	$(UV) run python -m src.models

# Every pool notice (seed + collection routes) since scope.start.
data:
	$(UV) run python -m src.ingest --scope pool

# Trailing days only, re-fetched (what the cron runs).
data-daily:
	$(UV) run python -m src.ingest --scope pool --daily

# All 2.5M notices, for the embedding expansion. Hours; resumable.
data-full:
	$(UV) run python -m src.ingest --scope full

report:
	$(UV) run python -m src.report

checks:
	$(UV) run python -m src.checks
