# TrialCite evaluation report

**Version:** 1 (Stage 3, `v0.3-eval`), 28 December 2026. All own-set and benchmark runs are finished; the third AI labeller has done 57 of 70 pairs (Section 4). Every figure names its results file.

**What this is not:** clinical validation. The cases are invented, the labels come from one labeller (so far), and the benchmark is a research test set.

## 1. Summary so far

| | Filter-only baseline | Fixed RAG (v0.2-rag) |
|---|---|---|
| Own set, NDCG@10 | 0.500 | **0.632** |
| Own set, P@10 (eligible) | 0.363 | **0.439** |
| Own set, pooled recall@10 | 0.567 | **0.680** |
| Own set, excluded trials in top 10 | **0.090** | 0.178 |
| LLM calls per case (search only) | 0 | 1 |
| Latency per case, p50 / p95 | 8.8 s / 12.9 s | 5.9 s / 7.6 s |
| TREC 2021 (dev), nDCG@10 / P@10 | keyword on the raw topic: 0.008 / 0.004; on the parsed query: 0.121 / 0.089 | **0.299 / 0.213** |
| TREC 2022 (test), nDCG@10 / P@10 | keyword on the parsed query: 0.133 / 0.104 | **0.346 / 0.274** (6th-best of 11 teams in 2022: 0.453 / 0.322; ours is a floor, Section 6.3) |
| Per-rule verdicts: error when answering, citation faithfulness | n/a | 0.288, 0.790 (Section 7) |
| Excluded trials flagged as conflict | n/a | own set 14 of 28 (0.50); TREC 2021 54 of 86 (0.63) |

RAG finds more of the eligible trials and ranks them higher. It also brings more trials that the patient is clearly ruled out of: about 1.8 of its top 10 per case, against 0.9 for the baseline. That is the price of matching on meaning: those trials are about the right disease, which is why the per-rule check that follows search exists. Section 7 measures how well that check catches them.

## 2. Sets

| Set | Purpose | Size | Status |
|---|---|---|---|
| Own set v1 (`eval/datasets/own_v1/cases.jsonl`) | Realistic queries to the live product | 41 fictional cases: 10 easy, 8 synonym, 8 trap, 7 borderline, 4 missing details, 4 location | Frozen |
| TREC Clinical Trials 2021 | Dev set (tuning allowed) | 75 topics, 35,832 judgements | Index built (375,580 trials); retrieval runs done (Section 6) |
| TREC Clinical Trials 2022 | Held-out test (final numbers only) | 50 topics, 35,394 judgements | Same index; run once |

## 3. Systems

- **Filter-only baseline** (`eval/runners/baseline.py`): pattern rules pull age and sex from the text, the age and sex limits filter trials, then keyword search on the raw text ranks them. No LLM. No distance ranking.
- **Fixed RAG** (tag `v0.2-rag`, ADR-0003 to ADR-0005): an LLM reads the description into fields; age and sex filter; keyword, vector and distance ranks are fused (RRF). Per-rule verdicts are a separate step, run on a sample here (Section 7) to save quota.

Both own-set runs used the live index (2,453 recruiting breast cancer trials) on 18 Dec 2026, from commit `0de674a` plus the uncommitted Stage 3 runners.

## 4. Labels

- **Pool:** the union of each system's top 10 for every case: 702 (case, trial) pairs, 159 distinct trials. 118 pairs were found by both systems, 292 by each alone.
- **Grades** (`eval/labels/GUIDE.md`): 2 = eligible as far as the text shows; 1 = a rule clearly rules the patient out; 0 = not relevant. Result: 269 eligible, 90 excluded, 343 not relevant (after one correction, below).
- **Labeller:** Claude Opus 5.5 (`eval/labels/own_v1/trials.jsonl`), reading the full eligibility text of each trial. Uncertain grades carry a note, and the guide says to take the lower grade when unsure.
- **Check (AI labellers, not a human).** Instead of a second person, independent models from other families graded the same random 70 pairs (`blind_sheet.csv`) from the guide's Section 3, seeing only the case and the trial text, never these labels (`python -m eval.labels.ai_check`, `eval/labels/own_v1/ai_trials.jsonl`, `eval/results/own_v1-label-agreement.json`). Figures are on the labels as they were **before** anyone saw the AI grades:

  | Pair (70 rows) | Exact grade: agreement, kappa | Eligible vs not: agreement, kappa |
  |---|---|---|
  | Claude vs gpt-oss-120b (OpenAI) | 0.64, 0.47 | 0.83, 0.65 |
  | Claude vs Qwen 3.8 27B (Alibaba) | 0.69, 0.54 | 0.87, 0.73 |
  | gpt-oss-120b vs Qwen 3.8 27B | 0.73, 0.59 | 0.84, 0.67 |
  | Claude vs Gemma 4 31B (Google), **57 rows** | 0.82, 0.72 | 0.95, 0.89 |
  | gpt-oss-120b vs Gemma 4 31B, 57 rows | 0.72, 0.59 | 0.91, 0.82 |
  | Qwen 3.8 27B vs Gemma 4 31B, 57 rows | 0.68, 0.54 | 0.89, 0.77 |

  Gemma had graded 57 of the 70 pairs by 28 Dec 2026, held up by Google's capacity limits. Its rows are not directly comparable with the 70-row ones, because they cover only part of the sample. The two paragraphs below were written from the two complete labellers; Gemma's disagreements have not been reviewed one by one.

  What it shows: on **eligible or not**, the line P@10 and recall use, Claude agrees with each model about as well as the two models agree with each other (kappa 0.65-0.73, "substantial"). On the **exact grade**, agreement is moderate, and almost all of the gap is one boundary: Claude graded 30 of the 70 pairs not relevant, the models 14 and 20, giving "excluded" instead. Most of those are trials for a receptor subtype the patient doesn't have (a triple-negative trial for a HER2-positive patient). Claude followed TREC, where a trial for a condition the patient doesn't have is not relevant; the guide's wording ("about this patient's situation") allowed both readings, so it was clarified afterwards (GUIDE.md 3.1). This boundary moves NDCG and excluded@10, not P@10 or recall.

  **Review.** Claude then read the 12 pairs where both models agreed with each other but not with Claude. One label was wrong and was corrected: X06, an exercise trial that excludes "inability to physical exertion", for a patient with grade 3 nerve damage in her feet (2 → 1). The other 11 stayed, because the guide decides them: in 3 the models treated facts the case doesn't state as failures (Section 3.1: unknown never lowers a grade); in 3 they graded a hair-loss treatment trial for women on endocrine therapy as relevant for patients whose case doesn't mention hair loss (3.1: treatment-tied trials need the case to mention it); and 5 were the subtype or setting boundary above. All figures in this report use the corrected label; the change moved RAG's P@10 from 0.441 to 0.439.

  **Limits of this check.** It is agreement between language models, not a human or clinical check, and models can share blind spots. High agreement shows the labels are consistent, not that they are right.
- Labels carry the trial's content hash, so a label goes stale if the trial text changes. None of the scored hits were stale.

## 5. Own set: retrieval

Scored with `python -m eval.runners.score` (file `eval/results/own_v1-scores-2026-12-18.json`). The NDCG, P@10 and recall figures match `ir_measures` to three decimals.

| Group (cases) | System | P@10 | NDCG@10 | Recall@10 (pooled) | Excluded@10 |
|---|---|---|---|---|---|
| All (41) | Filter-only | 0.363 | 0.500 | 0.567 | 0.090 |
| | RAG | 0.439 | 0.632 | 0.680 | 0.178 |
| Easy (10) | Filter-only | 0.340 | 0.471 | 0.581 | 0.080 |
| | RAG | 0.420 | 0.634 | 0.702 | 0.160 |
| Synonym (8) | Filter-only | 0.325 | 0.455 | 0.438 | 0.075 |
| | RAG | 0.475 | 0.644 | 0.734 | 0.163 |
| Trap (8) | Filter-only | 0.300 | 0.543 | 0.621 | 0.225 |
| | RAG | 0.338 | 0.628 | 0.646 | 0.362 |
| Borderline (7) | Filter-only | 0.243 | 0.373 | 0.619 | 0.043 |
| | RAG | 0.271 | 0.459 | 0.669 | 0.129 |
| Missing details (4) | Filter-only | 0.800 | 0.805 | 0.632 | 0.000 |
| | RAG | 0.875 | 0.891 | 0.676 | 0.025 |
| Location (4) | Filter-only | 0.400 | 0.491 | 0.525 | 0.050 |
| | RAG | 0.475 | 0.650 | 0.608 | 0.125 |

How to read it:

- **Pooled recall** counts only the eligible trials that one of these two systems found. A trial neither found is not in the pool, so real recall is lower. It is a fair comparison between the two systems, not an absolute figure.
- **Synonyms** are where RAG gains most (recall 0.438 → 0.734): the baseline's keywords miss "TNBC" for "triple negative" and similar wording.
- **Traps** have the most excluded trials in the top 10 for both systems: the patient has the right disease but a rule rules them out (pregnancy, heart failure, active hepatitis B, ECOG 3). Search can't see those rules, and isn't meant to. The verdict step is.
- **Missing details** score high because a case that says only "breast cancer" leaves almost every breast cancer trial possible.
- Only the top 10 was kept for each case, so recall@50 can't be computed on the own set yet.

### Parser (RAG only)

Fields read correctly from the 41 descriptions: age 100%, sex 95.1%, city 100%, missing-detail flags 97.6%. The two sex misses:

- **B05:** a transgender man on testosterone was read as "male", which filters out women-only trials that may still apply. The safe reading is to leave sex open and let the rules decide.
- **M02:** "my mom" left sex empty instead of female. This is harmless, because no filter applied.

## 6. TREC benchmark

### 6.1 Set-up

Per ADR-0010 (option A), the full 27 April 2021 snapshot is loaded into a local Postgres (`bench_2021`), with the same parser, rule splitter and embedding model as the live index: **375,580 trials** (the expected count), 0 parse failures, 4,960,463 rules, all embedded (20 Dec 2026), and every judged trial from both years present (DATA.md Section 15).

The recruiting and location filters are off; the age and sex limits stay on. Runner: `python -m eval.benchmark.run --year 2021|2022 --system keyword|keyword-query|rag`, scored with `ir_measures`. Results files record `index: bench_2021`, the design option, the filters that were off, the split, the query source, LLM calls, tokens and cost. 2021 is the dev split; 2022 was run once, for final numbers, with nothing tuned on it.

Three systems:

| System | Query | Ranking | LLM calls |
|---|---|---|---|
| **RAG** (fixed pipeline, `v0.2-rag`) | The LLM parses each topic into age, sex and a short search query | Keyword top 50 + vector top 50, fused by RRF (so at most 100 results, often fewer when the two lists overlap) | 1 per topic (offline chain, ADR-0012) |
| **Keyword on the parsed query** (`keyword-query`) | The same query, age and sex that the RAG run parsed, reused from its progress file | Keyword search only, top 100 | 0 new |
| **Keyword on the raw topic** (`keyword`) | The whole topic paragraph, no age or sex filter | Keyword search only, top 100 | 0 |

The first two differ only in the ranker, so their gap is what vector search and fusion add. The third is the "no AI at all" baseline. It is slow at this size (one long OR query over 375k trials took a median of 8.7 minutes a topic on the laptop, and over 2 hours at worst), so it was run on 2021 only (Section 6.5).

### 6.2 Results

TREC grades: 2 = eligible, 1 = excluded, 0 = not relevant. nDCG@10 uses the grades as gains (as the TREC overview does). **P@10 counts eligible only**, as TREC does; "P@10, eligible or excluded" is our second figure. Unjudged trials count as not relevant.

| Run | Topics | nDCG@10 | P@10 | P@10, eligible or excluded | Recall@50 | Recall@100 | Judged@10 | Excluded in top 10 |
|---|---|---|---|---|---|---|---|---|
| RAG, 2021 (dev) | 75 | **0.299** | **0.213** | **0.355** | **0.160** | **0.215** | 0.421 | 1.4 |
| Keyword on parsed query, 2021 | 75 | 0.121 | 0.089 | 0.161 | 0.083 | 0.141 | 0.199 | 0.7 |
| Keyword on raw topic, 2021 | 75 | 0.008 | 0.004 | 0.011 | 0.004 | 0.009 | 0.019 | 0.1 |
| RAG, 2022 (test) | 50 | **0.346** | **0.274** | **0.394** | 0.182 | 0.260 | 0.532 | 1.2 |
| Keyword on parsed query, 2022 | 50 | 0.133 | 0.104 | 0.160 | 0.069 | 0.134 | 0.246 | 0.6 |

Files: `eval/results/trec2021-rag-2026-12-21.json`, `trec2021-keyword-query-2026-12-21.json`, `trec2021-keyword-2026-12-28.json`, `trec2022-rag-2026-12-21.json`, `trec2022-keyword-query-2026-12-21.json`, with the `.run` files beside them. Recall counts eligible trials only.

What it shows:

- **Vector search more than doubles the keyword ranker on the same query**, on both years (2021: nDCG@10 0.30 vs 0.12, P@10 0.21 vs 0.09; 2022: 0.35 vs 0.13, 0.27 vs 0.10). Patients' wording rarely matches trial wording word for word; vectors close that gap, as on the own set's synonym cases.
- **Like on the own set, RAG brings more excluded trials** (1.2 to 1.4 per top 10 against 0.6 to 0.7): trials about the right disease that a rule rules the patient out of. That is what the verdict step is for (Section 6.4).
- **Judged@10 is low** (0.42 and 0.53): about half of RAG's top 10 was never judged by TREC, because the system did not exist when the pool was built. Those count as not relevant, so every figure here is a **floor**.
- **Recall@100 is unequal**: RAG returns fewer than 100 trials for most topics (the union of two top-50 lists), the keyword runs almost always 100.

### 6.3 Against published results (2022 only)

The TREC 2022 overview (Roberts et al., [Overview of the TREC 2022 Clinical Trials Track](https://trec.nist.gov/pubs/trec31/papers/Overview_trials.pdf), Table 4) lists the best run of each team. Its measures match ours (nDCG@10 with eligible 2, excluded 1; P@10 with eligible only):

| | nDCG@10 | P@10 |
|---|---|---|
| Best team (h2oloo, query expansion plus monoT5 reranking) | 0.613 | 0.508 |
| 2nd (DOSSIER) | 0.557 | 0.456 |
| 6th of 11 teams (jbnu1) | 0.453 | 0.322 |
| **TrialCite RAG** (no reranker, no tuning) | **0.346** | **0.274** |

This is not a like-for-like ranking, and the gap is partly built in:

- The official runs were **in the judging pool** (depth 40), so their top 10 was almost fully judged. Ours is about half judged; unjudged trials score 0. A pooled system with our ranking would score higher; how much higher is unknown.
- The top runs rerank the candidates with neural models (monoT5, monoBERT and similar). TrialCite's fixed pipeline has no reranker (that is Stage 5).
- One LLM parse per topic, from free models.

Fair reading: TrialCite's fixed retrieval is below the middle of the 2022 field, as a lower bound. No 2021 comparison is given: the 2021 overview was not found on the TREC site (the trec30 proceedings index returned 404), so we report 2021 as our dev set only.

### 6.4 Exclusion check (2021)

`python -m eval.benchmark.exclusion --year 2021` takes up to 3 trials graded excluded and 3 graded eligible from each topic's RAG top 10 (200 in all) and runs the per-trial verdict step on them with the offline chain. A trial "flagged" means status "conflict": at least one rule cited as failed.

**Status: done** (28 Dec 2026, all 200 trials). One answer (a trial graded excluded) was not valid JSON and is left out, so 199 are scored. Figures (`eval/results/trec2021-exclusion-scores.json`):

| TREC grade | Trials | Flagged conflict | An exclusion rule cited as met |
|---|---|---|---|
| 1, excluded (should be flagged) | 86 | **0.63** (54) | 0.33 |
| 2, eligible (should not be) | 113 | 0.31 (35) | 0.12 |

The verdict step catches about 63% of the excluded trials that search lets through, but also flags almost a third of the eligible ones. On the own set the figures were 0.50 and 0.13 (Section 7). The TREC topics are longer and state more facts, which may explain why both are higher; the samples are small. 198 of the 200 answers came from Gemini 3.5 Flash Lite, because Gemma was busy.

### 6.5 The no-AI baseline is weak, and why

Keyword search on the raw topic scored close to zero (nDCG@10 0.008). The cause is the ranker, not only the lack of AI. Its 750 top-10 places went to just 156 different trials, and one trial (NCT00021567) was in the top 10 for 58 of the 75 patients. Postgres's `ts_rank_cd`, as used here, gives rare words no extra weight and does not adjust for text length, so with a paragraph-long OR query, long trials full of common words win for almost every patient.

What follows from that:

- **Don't read 0.299 against 0.008 as "what AI adds".** A standard keyword ranker such as BM25, which does weigh rare words and length, would very likely score higher than ours. It was not tested.
- The parsed-query run uses the same ranker, so the size of the gap to vector search in Section 6.2 also depends on it.
- Only 2% of this run's top 10 was judged, so its score is a lower bound too.

A BM25 baseline on the 2021 dev topics would be the fairer test, and is a candidate for Stage 5's ablation.

### 6.6 Models and cost

Parsing used Google's free API: for 2021 a mix of Gemma 4 31B and Gemini 3.5 Flash Lite (Gemma was often busy, and the chain falls back), for 2022 Flash Lite only. Which model parsed which topic was not recorded; the results file lists the models used. Calls: 125 parses (one per topic) and, for the exclusion check, one call per trial. Money: $0 (free tiers). Latency for a RAG topic (parse plus search on the laptop): p50 45 s / p95 257 s in 2021, 18 s / 78 s in 2022. The 2021 figure includes the laptop sharing the database with other runs.

## 7. Per-rule verdicts

**Sample.** 3 trials at random from each case's RAG top 5 (123 pairs, 53 distinct trials, seed 20261218), judged by the live verdict step (`eval/results/own_v1-verdicts.jsonl`). Labelling every rule of all 123 pairs was too much for one labeller, so, as the guide allows, a seeded random **half** was labelled: 62 pairs, 2,183 rules (`eval/labels/own_v1/rule_sample.txt`, `rules.jsonl`). Groq's free tier rate-limited the run, so the verdicts come from a mix of models in the fallback chain: gpt-oss-120b 53 pairs, gpt-oss-20b 48, qwen3.8-27b 22. Results are for that mix, not one model. Scores: `eval/results/own_v1-rule-scores.json`.

**Per rule** (labels: Claude, GUIDE.md Section 4; no second labeller has checked the per-rule labels):

| | After citation check (what users see) | Model's raw claim |
|---|---|---|
| Accuracy (all rules) | 0.835 | 0.831 |
| Abstention (said unknown) | 0.893 | 0.845 |
| Rules answered met / not met | 233 | 338 |
| Error when answering | **0.288** | 0.376 |
| Citation faithfulness (quotes support the verdict) | 0.790 (of 233) | n/a |

| Section | Rules | Accuracy | Abstention | Error when answering |
|---|---|---|---|---|
| Inclusion | 1,458 | 0.787 | 0.860 | 0.260 (of 204) |
| Exclusion | 725 | 0.931 | 0.960 | 0.483 (of 29) |

Verdict against label (after the check):

| Verdict ↓ / label → | met | not met | unknown |
|---|---|---|---|
| met | 105 | 2 | 25 |
| not met | 7 | 61 | 33 |
| unknown | 65 | 228 | 1,657 |

What this says:

- **The citation check earns its place.** It turns 105 raw answers into "unknown", and the error rate on what is left falls from 0.38 to 0.29, while overall accuracy is unchanged.
- **Direct contradictions are rare; overreach is the main error.** Only 9 answers say the opposite of the label (met vs not met). Most wrong answers (58 of 67) claim met or not met where the case text doesn't settle the rule: for example "already had chemo" read as "recommended chemotherapy", or "triple negative" read as "ER/PR 10% or less".
- **It misses most clear failures.** Of 291 rules the patient clearly fails, the verdict step names 61 (0.21); the rest it leaves unknown. Many are sub-rules of a cohort or option list, or rules decided by "without cancer". Missing a failure costs less than inventing one, since unknown never hides a trial, but it explains the next point.
- **Some errors are negation slips.** In one trial, "must **not** have metastatic disease" and "must **not** have had previous surgery" were judged not met for a stage II patient before surgery: the quotes were right, the conclusion inverted. The citation check cannot catch this, because it checks that the quotes exist, not what follows from them.
- **Exclusion rules are rarely answered** (29 of 725), and when they are, about half are wrong. Most of those answers quote the cancer under study as "another malignancy" or "prior history of breast cancer".

**Per trial** (all 123 pairs, against the trial grades of Section 4):

| Trial grade | Flagged "conflict" | "Possible match" |
|---|---|---|
| 2, eligible | 6 | 41 |
| 1, excluded | 14 | 14 |
| 0, not relevant | 25 | 23 |

The verdict step flags 14 of 28 excluded trials (0.50) as a conflict, and wrongly flags 6 of 47 eligible ones (0.13). So it catches about half of the trap trials that search lets through (Section 5), the gap that later stages target: structured rule fields checked by filters (Stage 4) and the reranker and limited agent (Stage 5).

## 8. Cost and latency

| | Filter-only | RAG search |
|---|---|---|
| LLM calls (41 cases) | 0 | 41, none cached |
| Models | none | `gpt-oss-120b` (Groq), with `gpt-oss-20b` as fallback |
| Tokens | 0 | 15,755 in, 7,291 out (about 384 in, 178 out per case) |
| Money | 0 | 0 (free tier) |
| Latency p50 / p95 | 8.8 s / 12.9 s | 5.9 s / 7.6 s |

The figures cover search only; the per-rule step adds one call per trial shown. The baseline is slower than RAG because a raw description becomes a long OR query, the same issue as in Section 6. Latency was measured from the owner's machine against the Neon database.

## 9. Limits

- 41 cases, one disease area. Category figures rest on 4 to 10 cases each.
- The labels come from a language model, checked only against other language models (Section 4); no human or clinician has checked them.
- Pool depth 10 from two systems: recall is relative to the pool.
- Single run: no repeated runs for variance yet (PLAN 7.4).
- Benchmark: TrialCite was not in the TREC judging pool, so about half its top 10 is unjudged and scored 0; benchmark figures are lower bounds (Section 6.3).
- Benchmark parsing used a mix of free models, and which model parsed which 2021 topic was not recorded.

## 10. How to reproduce

| What | Command | Needs |
|---|---|---|
| Own set, both systems, then scores | `python -m eval own` (or `make own`) | `DATABASE_URL`; Groq or Gemini key for RAG |
| Per-rule verdict sample | `python -m eval.runners.verdict_sample eval/results/own_v1-rag-<date>.json`, then `python -m eval.runners.score_rules` | same |
| Benchmark: download, load, embed, run, score | `python -m eval bench` (or `make bench`); `--steps`, `--years`, `--systems` pick parts | Docker Postgres at `BENCH_DATABASE_URL`; `GEMINI_API_KEY` for RAG |
| Benchmark exclusion check | `python -m eval.benchmark.exclusion --year 2021` | same |

Every step can be re-run after a stop: downloads resume, loading is skipped when the snapshot is already there, and embedding, topic runs and verdict runs continue where they stopped. LLM answers are cached by prompt.
