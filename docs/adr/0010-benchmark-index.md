# 0010: Benchmark index design

- Date: 18 Dec 2026
- Status: accepted (owner, 18 Dec 2026)
- Context: The TREC Clinical Trials 2021 and 2022 judgements (ADR-0002) refer to the ClinicalTrials.gov snapshot of 27 April 2021: 375,580 trials, every condition and every status. The live index holds only today's recruiting breast cancer trials, so scoring it against TREC would be meaningless. The benchmark needs its own index (PLAN, Stage 3b).
  - Measured on the owner's machine (18 Dec 2026): 52 GB free disk, 16 GB RAM, 8 CPU threads; no Docker or Postgres installed. bge-small embeds ~29 chunks a second on its CPU.
  - Measured on the live index: ~20 KB of text and keyword index per trial, plus 4.6 KB of vectors (DATA.md, Sections 13-14). The full snapshot is therefore ~8-10 GB, beyond any free hosted Postgres.
- Options considered:
  1. **A: the full snapshot, indexed locally.** Postgres 17 + pgvector in Docker on the owner's machine. Trials nobody judged count as not relevant (standard TREC practice). The only option comparable with published TREC and TrialGPT numbers.
  2. **B: only the ~48.7k judged trials,** on two free Neon projects (~0.6 GB each). No installs, but every candidate was already found by some participant's system, so recall is inflated and can't be compared with published numbers.
  3. B first, A later.
- Decision: **Option A** (owner, 18 Dec 2026).
  - **Database:** the `pgvector/pgvector:pg17` image (the same one CI uses), on `localhost`, database `bench_2021`, reached through `BENCH_DATABASE_URL`. It is never the live database, so benchmark trials can't mix with live ones.
  - **Same code as the live index:** the Stage 1 parser and rule splitter (snapshot XML converted to the same fields), the Stage 2 chunking and bge-small embeddings, the same `db` module.
  - **Build:** embedding the ~620k chunks takes ~6 hours on the owner's CPU; the build is incremental and resumable, so it can run overnight or in parts.
  - **Split:** 2021 topics (75) are the **dev** set for tuning; 2022 topics (50) are the **held-out test** set, used only for final numbers.
  - **Filters off for the benchmark:** location and recruiting status (topics have no location; the snapshot has every status). Age and sex stay on. Each results file records the filters that were off, `index: bench_2021`, `design: A` and the split.
  - **Grades:** relevant = grade 2 (eligible); a second figure also counts grade 1 (excluded). For grade-1 trials, also report whether the matcher marks at least one rule against the patient.
  - **Measures:** NDCG@10, P@10 and recall@10/50, scored with `ir_measures` so they match the official definitions.
  - **LLM:** per ADR-0012, Gemma 4 31B through the Gemini API for offline runs, every call cached; k is capped (10 trials per topic for the per-rule stage) and the call count goes in each results file.
- Evidence: TREC facts in PLAN, Stage 3b (checked 17 Dec 2026); machine and embedding speed above.
- Consequences:
  - The owner installs Docker Desktop once. The corpus zips (~1.7 GB) and the database stay on the owner's machine and are never committed (ADR-0002).
  - Anyone reproducing the benchmark needs Docker, ~12 GB of disk and several hours; `make bench` runs every step.
  - Results are comparable with published numbers only where the split, grades and measures match; the report states each difference.
