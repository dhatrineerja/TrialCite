# Shortcuts for machines with make. On Windows without make, run the commands directly.
PYTHON ?= python

.PHONY: test lint own bench

test:
	$(PYTHON) -m pytest -q

lint:
	ruff check . && ruff format --check . && mypy

# Own evaluation set: filter-only and fixed RAG on the live index, then scores.
own:
	$(PYTHON) -m eval own

# TREC benchmark (ADR-0010): download, load, embed, run and score. Needs Docker
# Postgres at BENCH_DATABASE_URL; resumable, so it can be re-run after a stop.
bench:
	$(PYTHON) -m eval bench
