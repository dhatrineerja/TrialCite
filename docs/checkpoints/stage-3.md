# Stage 3 checkpoint: Evaluation set and baselines

- Date / tag / commit: 28 Dec 2026 / `v0.3-eval` / the commit this note is in. Closed with the owner's go-ahead.
- Exit criteria (PLAN.md, Checkpoint 3):

  | Criterion | Result | Evidence |
  |---|---|---|
  | One command reproduces each baseline run on the own set and on the benchmark | Pass, one command per run; the whole `bench` chain was run in steps, not in one go | `python -m eval own`, `python -m eval bench`, `python -m eval.benchmark.run` |
  | Benchmark index built from the 27 April 2021 snapshot; count matches | Pass | 375,580 trials, all embedded ([DATA.md, Section 15](../DATA.md)) |
  | Every judged trial found in the index | Pass | Same |
  | Results files for filter-only and fixed RAG on both sets, recording index, design, filters off and split | Pass, with one gap: the raw-text keyword baseline covers 2021 only (owner's decision). RAG and keyword on the parsed query cover both years | `eval/results/` |
  | ADR-0002 and ADR-0010 accepted | Pass | `docs/adr/` |
  | Labelling guide and agreement check | Pass, with AI labellers instead of a human (stated in the report) | `eval/labels/GUIDE.md`, [EVAL_REPORT.md, Section 4](../EVAL_REPORT.md) |

- Key numbers ([EVAL_REPORT.md](../EVAL_REPORT.md)):
  - Own set (41 fictional cases, live index): RAG P@10 0.439, nDCG@10 0.632; filter-only 0.363, 0.500.
  - TREC 2021 (dev, 75 topics): RAG nDCG@10 0.299, P@10 0.213; keyword on the same parsed query 0.121, 0.089; keyword on the raw topic 0.008, 0.004.
  - TREC 2022 (test, 50 topics, run once): RAG nDCG@10 0.346, P@10 0.274; keyword on the parsed query 0.133, 0.104. For scale, the 6th-best of 11 teams in 2022 scored 0.453 / 0.322; ours is a floor, because about half our top 10 was never judged.
  - Per-rule verdicts (own set sample): error when answering 0.288; citation faithfulness 0.790.
  - Excluded trials flagged as a conflict: own set 0.50 (14 of 28); TREC 2021 0.63 (54 of 86), with 0.31 of eligible trials wrongly flagged.
  - Cost: $0; every LLM call on free tiers.
- What went wrong and what changed:
  - **No human labeller.** The owner chose AI labellers over hand labelling. Claude's labels were checked against three other model families; the report says this is agreement between models, not a clinical check.
  - **The raw-text keyword baseline was too slow at 375k trials** (median 8.7 minutes a topic, over 2 hours at worst). A second keyword run on the RAG-parsed query was added, which isolates what vector search adds; the raw-text run was kept for 2021 only (owner's decision, 21 Dec 2026).
  - **The raw-text baseline turned out weak:** Postgres's ranking ignores word rarity and text length, so one trial reached the top 10 for 58 of 75 patients. The report warns against reading the gap as "what AI adds"; BM25 would be a fairer baseline and was not tested.
  - **Google's free API was "busy" for hours.** The RAG 2021 run stopped at topic 50 when both offline models refused; the runner now waits out busy periods (up to about 12 hours) instead of failing.
  - **The laptop slept with the lid closed**, pausing jobs overnight; every job resumes where it stopped.
  - **A first draft of the 2022 comparison used the wrong P@10** (eligible or excluded); TREC's P@10 counts eligible only, and the report uses that.
  - **ARCHITECTURE.md was written late** (20 Dec, in this stage, not Stage 2), and the plan was restructured (v1.3).
- Not finished when the stage closed:
  - Gemma 4 label check: 57 of 70 pairs (agrees with Claude on eligible or not in 95% of them). The owner chose not to wait for the rest; they can be added to the report later.
  - Optional variance runs (not done).
- Carried over to Stage 4 and 5:
  - Excluded trials still reach the top 10 (1.2 to 1.4 per topic on TREC); structured rule fields (Stage 4) and a reranker (Stage 5) target this.
  - Verdict overreach and negation slips (own set, Section 7) are the main per-rule errors.
