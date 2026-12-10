.PHONY: confirm-sample confirm-score refresh writeup agreement-pages trends results results-doc classify-dev classify-test share spain analytics suppliers-cities suppliers-pairs suppliers-link suppliers-score search-pool search-score tags freshness site buyers buyers-accept embed practice gold all lint test schema data data-daily data-full report checks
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

# Week 2, in order: buyers, (review by hand), buyers-accept, data-full, embed, gold.
buyers:
	$(UV) run python -m src.buyers
buyers-accept:
	$(UV) run python -m src.buyers accept
embed:
	$(UV) run python -m src.embed
practice:
	$(UV) run python -m src.translate practice
	$(UV) run python -m src.gold practice
	open data/label/practice.html
gold:
	$(UV) run python -m src.gold sample
	$(UV) run python -m src.translate sample
	$(UV) run python -m src.gold pages

# Weeks 3 to 6.
spain:
	$(UV) run python -m src.placsp --days 2
analytics:
	$(UV) run python -m src.analytics
suppliers-cities:
	$(UV) run python -m src.suppliers cities
suppliers-pairs:
	$(UV) run python -m src.suppliers pairs
	open data/label/suppliers.html
suppliers-link:
	$(UV) run python -m src.suppliers link
suppliers-score:
	$(UV) run python -m src.suppliers score
search-pool:
	$(UV) run python -m src.search pool
	open data/label/retrieval.html
search-score:
	$(UV) run python -m src.judge_llm apply
	$(UV) run python -m src.search score
freshness:
	$(UV) run python -m src.freshness
site:
	$(UV) run python -m src.site

# Week 3, after labels: tune on train, score test once, then the headline.
classify-dev:
	$(UV) run python -m src.classify dev
classify-test:
	$(UV) run python -m src.classify test
share:
	$(UV) run python -m src.classify share

# After the 600 labels and the retrieval judgements: everything that turns labels into results.
# Labels go to gold/labels-train.json, gold/labels-test.json, gold/retrieval_labels.json.
results:
	$(UV) run python -m src.gold ids
	$(UV) run python -m src.llm relevance --ids data/ids/test.txt
	$(UV) run python -m src.llm tags --ids data/ids/test.txt
	$(UV) run python -m src.classify test
	$(UV) run python -m src.classify share
	$(UV) run python -m src.classify caps
	$(UV) run python -m src.search score
	$(UV) run python -m src.spain
	$(UV) run python -m src.analytics
	$(UV) run python -m src.trends
	$(UV) run python -m src.site
	$(UV) run python -m src.results
agreement-pages:
	$(UV) run python -m src.gold agreement
writeup:
	$(UV) run python -m src.writeup
confirm-sample:
	$(UV) run python -m src.refresh
	$(UV) run python -m src.gold confirm
confirm-score:
	$(UV) run python -m src.confirm
refresh:
	$(UV) run python -m src.ingest --scope full
	$(UV) run python -m src.embed
	$(UV) run python -m src.refresh
	$(UV) run python -m src.titles
trends:
	$(UV) run python -m src.trends
results-doc:
	$(UV) run python -m src.results
