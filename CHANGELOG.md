# Changelog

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
