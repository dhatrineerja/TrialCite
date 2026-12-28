# Stage 3 checkpoint: Evaluation set and baselines

- Date / tag / commit: **draft**, 21 Dec 2026. The stage closes, and `v0.3-eval` is tagged, when the last runs finish (see "Still open") and the owner agrees.
- Exit criteria (PLAN.md, Checkpoint 3):

  | Criterion | Result | Evidence |
  |---|---|---|
  | One command reproduces each baseline run on the own set and on the benchmark | Own set: pass. Benchmark: retrieval runs pass; the raw-text keyword run is still going | `python -m eval own`, `python -m eval bench`, `python -m eval.benchmark.run` |
  | Benchmark index built from the 27 April 2021 snapshot; count matches | Pass | 375,580 trials, all embedded ([DATA.md, Section 15](../DATA.md)) |
  | Every judged trial found in the index | Pass | Same |
  | Results files for filter-only and fixed RAG on both sets, recording index, design, filters off and split | Own set: pass. Benchmark: RAG and keyword on the parsed query, both years; raw-text keyword (2021 only) still running | `eval/results/` |
  | ADR-0002 and ADR-0010 accepted | Pass | `docs/adr/` |
  | Labelling guide and agreement check | Pass, with AI labellers instead of a human (stated in the report) | `eval/labels/GUIDE.md`, [EVAL_REPORT.md, Section 4](../EVAL_REPORT.md) |

- Key numbers ([EVAL_REPORT.md](../EVAL_REPORT.md)):
  - Own set (41 fictional cases, live index): RAG P@10 0.439, nDCG@10 0.632; filter-only 0.363, 0.500.
  - TREC 2021 (dev, 75 topics): RAG nDCG@10 0.299, P@10 0.213; keyword on the same parsed query 0.121, 0.089.
  - TREC 2022 (test, 50 topics, run once): RAG nDCG@10 0.346, P@10 0.274; keyword on the parsed query 0.133, 0.104. For scale, the 6th-best of 11 teams in 2022 scored 0.453 / 0.322; ours is a floor, because about half our top 10 was never judged.
  - Per-rule verdicts (own set sample): error when answering 0.288; citation faithfulness 0.790.
  - Excluded trials flagged as a conflict: own set 0.50 (14 of 28); TREC 2021 0.61 (47 of 77) so far, with 0.32 of eligible trials wrongly flagged.
  - Cost: $0; every LLM call on free tiers.
- What went wrong and what changed:
  - **No human labeller.** The owner chose AI labellers over hand labelling. Claude's labels were checked against three other model families; the report says this is agreement between models, not a clinical check.
  - **The raw-text keyword baseline was too slow at 375k trials** (10 to 40 minutes a topic). A second keyword run on the RAG-parsed query was added, which isolates what vector search adds; the raw-text run continues on 2021 only (owner's decision, 21 Dec 2026).
  - **Google's free API was "busy" for hours.** The RAG 2021 run stopped at topic 50 when both offline models refused; the runner now waits out busy periods (up to about 12 hours) instead of failing.
  - **The laptop slept with the lid closed**, pausing jobs overnight; every job resumes where it stopped.
  - **A first draft of the 2022 comparison used the wrong P@10** (eligible or excluded); TREC's P@10 counts eligible only, and the report uses that.
  - **ARCHITECTURE.md was written late** (20 Dec, in this stage, not Stage 2), and the plan was restructured (v1.3).
- Still open:
  - Exclusion check, 2021: 178 of 200 trials.
  - Raw-text keyword baseline, 2021: 41 of 75 topics.
  - Gemma 4 label check: 51 of 70 pairs.
  - Optional variance runs (not done).
- Carried over to Stage 4 and 5:
  - Excluded trials still reach the top 10 (1.2 to 1.4 per topic on TREC); structured rule fields (Stage 4) and a reranker (Stage 5) target this.
  - Verdict overreach and negation slips (own set, Section 7) are the main per-rule errors.
