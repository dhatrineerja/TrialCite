# Changelog

## v0.3-eval (28 Dec 2026)

Stage 3 complete; see [docs/checkpoints/stage-3.md](docs/checkpoints/stage-3.md).

- Own evaluation set: 41 fictional cases, labelling guide, 702 trial labels and 2,183 per-rule labels (a seeded half of the verdict sample).
- Own-set results for the filter-only baseline and fixed RAG, per-rule verdict scores, and a first draft of `docs/EVAL_REPORT.md`.
- Benchmark index from the 27 April 2021 snapshot in local Docker Postgres (ADR-0010 option A): 375,580 trials, every judged ID present, all embedded (about 4.4 GB).
- Benchmark results (EVAL_REPORT Section 6): fixed RAG on TREC 2021 and 2022, keyword search on the same parsed query (`--system keyword-query`), and a comparison with the published TREC 2022 results. Also the raw-text keyword baseline (2021 only) and the 200-trial exclusion check.
- Benchmark runner and exclusion check wait out a busy free API (up to about 12 hours) instead of failing.
- Search can turn off the recruiting-only filter (for the benchmark); offline LLM chain for benchmark runs; `ir-measures` scoring; benchmark results record call counts, tokens and estimated cost.
- AI label check (`eval/labels/ai_check.py`): models from other families grade 70 blind pairs; agreement reported in `docs/EVAL_REPORT.md` Section 4, and one label corrected after review. The labels are Claude's, not hand-made, and the report says so.
- `python -m eval own | bench` and a Makefile to reproduce each run; `eval.benchmark.exclusion` for the exclusion check.
- `docs/ARCHITECTURE.md`: system design, RAG pipeline, planned agent and user flow, with diagrams.
- `docs/PLAN.md` v1.3: restructured, with a status board and Stage 5 split into steps.

## v0.2-rag (18 Dec 2026)

Stage 2 complete; see [docs/checkpoints/stage-2.md](docs/checkpoints/stage-2.md).

- Fixed RAG pipeline and `python -m matcher` demo: patient parser, SQL filters, hybrid keyword + vector search with RRF, one LLM call per trial, and a citation check on every met or not met verdict.
- LLM chain per ADR-0012 with fallback, region rule and prompt cache.
- Schema v2 with `trial_chunks`; 2,453 trials embedded (11.2 MB).
- ADR-0003 (embeddings), 0004 (hybrid search) and 0005 (citation check), accepted.

## v0.1-data (18 Dec 2026)

Stage 1 complete; see [docs/checkpoints/stage-1.md](docs/checkpoints/stage-1.md).

- Stage 1 ingestion: ClinicalTrials.gov client, trial parser (no contact details), rule splitter with exact offsets, `db` module and `python -m ingest`.
- First load on Neon: 2,453 recruiting breast cancer trials, 48,083 rules, 48 MB; re-runs are idempotent.
- CI runs database tests against Postgres 17 with pgvector.

## v0.0-groundwork (18 Dec 2026)

Stage 0 complete; see [docs/checkpoints/stage-0.md](docs/checkpoints/stage-0.md).


- Project set up: build plan, pitch, data and provider checks, and a local hosting test.
- Repository layout, CI (ruff, mypy, pytest) and a placeholder test.
- Decision records 0001 (breast cancer scope), 0002 (TREC benchmark and terms) and 0012 (Groq first, geo-limited Gemini backup), accepted.
- Widening path in ADR-0001 and a stretch Stage 9 (all cancer) in the plan.
- Hosting test on a free ZeroGPU Space (5 of 5 checks pass) and ADR-0011 (API host), accepted.
- Safety rules, development log, and Groq, Gemini and Kaggle free-tier limits.
