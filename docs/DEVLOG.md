# TrialCite development log

One entry per working session, newest first.

## 2026-12-28 (Stage 3)

- Did:
  - Restarted the three jobs that stopped when the laptop shut down on 22 Dec, and finished two: the exclusion check (54 of 86 excluded trials flagged, 35 of 113 eligible ones wrongly flagged, one unreadable answer left out) and the raw-text keyword baseline on 2021 (nDCG@10 0.008).
  - Added Gemma's 57 of 70 label pairs to EVAL_REPORT Section 4: 95% agreement with Claude on eligible or not (kappa 0.89).
  - Closed Stage 3 and tagged `v0.3-eval`, with the owner's go-ahead.
  - Kept the benchmark working files (TREC grades, topic text) out of git.
- Learned:
  - The raw-text keyword baseline is weak because of its ranker: `ts_rank_cd` ignores word rarity and text length, so one trial was in the top 10 for 58 of 75 patients. BM25 would be a fairer baseline.
- Blocked on: nothing. The last 13 Gemma pairs wait on Google's busy free API, but don't hold anything up.
- Next: Stage 4, extracting structured rule fields on Kaggle's free GPU.

## 2026-12-20 to 21 (Stage 3, in progress)

- Did:
  - Finished the fixed-RAG benchmark runs: TREC 2021 (dev) nDCG@10 0.299, P@10 0.213; TREC 2022 (test, run once) 0.346, 0.274.
  - Added `--system keyword-query` to the benchmark runner: keyword search on the query and age/sex the RAG run already parsed, no new LLM calls. It isolates what vector search adds (nDCG@10 0.121 against RAG's 0.299 in 2021, 0.133 against 0.346 in 2022). The raw-text keyword run continues on 2021 only, at the owner's choice.
  - Started the exclusion check on 2021 (200 trials from RAG's top 10s), at the owner's go-ahead: 178 done by 22 Dec, 47 of 77 excluded trials flagged as conflicts and 32 of 100 eligible ones.
  - Compared 2022 with the published TREC 2022 results (overview, Table 4) and wrote EVAL_REPORT Section 6; drafted the Stage 3 checkpoint note.
- Learned:
  - Google's free Gemini API can refuse both offline models ("high demand") for hours. The RAG 2021 run failed at topic 50 on it; the runner and the exclusion check now wait 5 minutes between tries, for up to about 12 hours.
  - The laptop sleeps with the lid closed even with a keep-awake script, so overnight jobs pause until it opens.
  - TREC's P@10 counts eligible trials only; a first draft used eligible-or-excluded and was corrected before writing.
  - About half of RAG's top 10 was never judged by TREC, so the benchmark numbers are lower bounds.
- Blocked on: Google's busy free API (exclusion check, Gemma label check).
- Next: finish the exclusion check, the raw-text keyword run and the Gemma check; put their final figures in the report; tag `v0.3-eval` when the owner agrees.

## 2026-12-19 evening to 20 (Stage 3, in progress)

- Did:
  - Replaced the owner's blind label check with an AI label check (`eval/labels/ai_check.py`), at the owner's request: gpt-oss-120b and Qwen 3.8 27B graded all 70 blind pairs, and Gemma 4 has 37 so far. Reviewed the 12 pairs where both models disagreed with Claude: one label corrected (X06, 2 → 1), the subtype-as-setting rule clarified in the guide. Results in EVAL_REPORT Section 4. Committed 5ee97e3.
  - Finished embedding the benchmark index: all 375,580 trials, about 4.4 GB, at 02:35 on 20 Dec.
  - Started the keyword baseline (resumed at topic 7) and the fixed-RAG benchmark runs, 2021 then 2022.
  - Wrote `docs/ARCHITECTURE.md` (system architecture, RAG pipeline step by step, generative AI use, the planned agent, user flow, deployment, evaluation). The plan had it due in Stage 2; it was written late.
  - Restructured `docs/PLAN.md` (v1.3): status board, one layout per stage, Stage 5 split into reranker, tools, loop and ablation. Then checked the work so far against the plan and fixed the gaps: this log, the changelog, who made the labels, the architecture doc's late date, and an estimated-cost field in benchmark results. Committed 171bb87 and this.
- Learned:
  - The AI labellers agree with Claude on eligible-or-not about as well as with each other (kappa 0.65-0.73); most exact-grade disagreement is one boundary, a trial for a subtype the patient doesn't have.
  - Gemma 4 on the free Gemini API often answers "high demand" (HTTP 503) for long stretches; the checker now waits and retries. Groq's 200K-tokens-a-day limit needed the same treatment.
  - Alone, the keyword baseline takes about 2-4 minutes a topic, not the 4-12 it took next to embedding.
- Blocked on: nothing; benchmark runs in progress.
- Next: score keyword and RAG on both years, the exclusion check (after the owner's go-ahead), Gemma's last rows, EVAL_REPORT Section 6, checkpoint note and `v0.3-eval`.

## 2026-12-18 to 19 (Stage 3, in progress)

- Did:
  - Own set: 41 fictional cases in six categories, labelling guide, pooled labels for 702 trial pairs, filter-only and fixed-RAG runs and scores (RAG: NDCG@10 0.632 vs 0.500).
  - Per-rule verdicts on a random 123-pair sample; labelled a seeded half (62 pairs, 2,183 rules) and checked every met / not-met quote. Error when answering 0.288 after the citation check, 0.376 before it.
  - Benchmark index (ADR-0010 option A): the full 27 April 2021 snapshot in Docker Postgres, 375,580 trials, every judged trial present. Embedding and the keyword baseline are running.
  - Added `python -m eval own | bench` (and a Makefile) to reproduce each run, and `eval.benchmark.exclusion` for the grade-1 check.
  - Committed and pushed the work so far (4858bc1, CI green).
- Learned:
  - The matcher's main error is overreach, not contradiction: of 67 wrong answers only 9 say the opposite of the label. It also inverts some "must not" rules, which the citation check cannot catch.
  - Postgres keyword ranking with a paragraph-long OR query is slow at 375k trials (~4-12 min per topic, depending on load). Short queries take ~12 s.
  - Embedding on this laptop is CPU-bound at ~500 trials a minute alone (4 of 8 cores), ~300 alongside the keyword run: about 12 hours for the snapshot. Laptop sleep stops the jobs; both resume.
  - Groq's free per-minute limits make a 123-trial verdict run take hours, and the fallback chain mixes three models into one result set.
- Blocked on: embedding (for the RAG benchmark runs); the owner's blind labels (for agreement).
- Next: keyword and RAG benchmark scores, exclusion check, agreement, checkpoint note and `v0.3-eval`.

## 2026-12-18 (Stage 2)

- Did:
  - Built the fixed pipeline: cleaned text with a map back to original offsets (`ingest/clean.py`), LLM chain with fallback, region rule and prompt cache (`matcher/llm.py`), patient parser, citation checker, per-rule matcher, SQL filters and hybrid search (`db/retrieval.py`, `retrieval/`), and the `python -m matcher` demo.
  - Schema v2: `trial_chunks` with 384-d vectors. Embedded all 2,453 trials: 4,051 chunks, 11.2 MB.
  - Ran the Checkpoint 2 example; fixed four problems it showed (distance, stage spelling, grouped rules, display) and one the tests showed (near-exact quotes changing numbers).
  - Wrote ADR-0003 (embeddings), 0004 (hybrid search) and 0005 (citation check); the owner accepted all three.
- Learned:
  - Measured vectors are 4.6 KB per trial, not the ~30 KB estimated for per-rule vectors: all cancer fits the free database.
  - 29% of rules are nested or in cohorts; treating them as required makes false conflicts, so they now never decide status alone.
  - A read in a non-autocommit psycopg connection keeps a transaction open; later `conn.transaction()` blocks become savepoints and nothing commits.
  - Neon's pooler keeps prepared statements across client connections, which breaks tests that recreate the schema.
- Blocked on: nothing.
- Next: Stage 3 (evaluation set and baselines).

## 2026-12-18 (Stage 1)

- Did:
  - Built ingestion: API client (`ingest/ctgov.py`), trial parser that drops contacts (`ingest/parse.py`), rule splitter with exact offsets (`ingest/criteria.py`), the database module (`db/`), and the `python -m ingest` command with a storage report.
  - Tests: 46 (9 need a database; they run in CI against Postgres 17 + pgvector, and passed once against a temporary database on Neon).
  - Set up Neon (Postgres 17, AWS US East 1) and loaded 2,453 breast cancer trials, 48,083 rules, 30,054 sites; 48 MB. A second run changed nothing.
  - Spot-checked 20 random trials; fixed two splitter problems it found.
- Learned:
  - Writing one trial per transaction from the owner's machine to US East took over 2 s per trial (about 8 round trips each). Batching 200 trials per transaction in pipeline mode brought the full load to 67 s.
  - Neon's pooled connection holds sessions open, so dropping a database needs `WITH (FORCE)`.
  - Postgres's English stemmer gives "pregnancy" and "pregnant" different stems; keyword search alone won't connect them, which is a reason for the embeddings in Stage 2.
  - All cancer (level 2) is ~370 MB without vectors but ~1.5-2.1 GB with one vector per rule, so widening needs per-trial vectors or `halfvec`, as ADR-0001 expected.
  - Eligibility text contains markdown escapes and repeatedly encoded HTML entities; kept as is for exact quotes.
  - The owner confirmed the spot check (NCT07258563, NCT05490433); wrote the Stage 1 checkpoint and tagged `v0.1-data`.
- Blocked on: nothing.
- Next: Stage 2, the fixed RAG pipeline.

## 2026-12-18

- Did:
  - Re-ran the hosting test locally from a fresh venv: 5 of 5 checks pass; 380 MB memory; search about 2.3 s, nearly all of it reranking; startup 48.5 s.
  - Ran Part 2 on a private free ZeroGPU Space: 5 of 5 checks pass; search 0.48 s on the server, 1.2-1.5 s round trip; 22 s to answer after a restart; no GPU quota used. Wrote ADR-0011 (accepted: ZeroGPU Space, HF PRO as fallback) and deleted the test Space.
  - Recorded Groq, Gemini and Kaggle free-tier limits from the owner's accounts (DATA.md, Sections 6 and 10).
  - Re-read the NIST licence page and the TREC 2022 page for ADR-0002.
  - Wrote ADR-0001 (breast cancer scope), ADR-0002 (TREC benchmark and terms) and ADR-0012 (LLM fallback); the owner accepted all three. ADR-0001 now states that the code stays disease-agnostic. ADR-0012 was revised the same day: Gemini Flash Lite is a live backup after Groq, except for EEA, Swiss, UK or unknown-country visitors (~15 → ~115 searches a day).
  - Counted recruiting trials for wider scopes (65,331 in total; 18,927 cancer) and wrote the widening path into ADR-0001: four levels, design rules for Stage 1, and a new stretch Stage 9 (all cancer, `v1.1-oncology`) in PLAN.md.
  - Wrote `docs/SAFETY.md`.
  - Added the repository layout, `pyproject.toml` (ruff, mypy, pytest), a placeholder test and the CI workflow.
  - Pushed; CI green on its first run. Wrote the Stage 0 checkpoint and tagged `v0.0-groundwork`.
- Learned:
  - Groq's free plan allows only 100 requests and 200K tokens per day per model. One LLM call per rule is not possible; the matcher must check all of a trial's rules in one call, and the benchmark can't run on the free plan in one go. Groq's Llama chat models are enterprise-only, so the free models are gpt-oss-120b, gpt-oss-20b and qwen3.8-27b.
  - Gemini's Flash models allow only 20 requests a day, but Gemma 4 through the Gemini API allows 14.4K, which makes it the practical choice for offline benchmark runs (ADR-0012).
  - Kaggle gives 30 GPU hours, enough for Stage 4 extraction and for building the 2021 benchmark index.
  - The NIST licence page could only be read in fragments by the fetch tool; the owner copied the full wording into ADR-0002 by hand. It asks that anyone distributing NIST data include a set statement, so NIST files stay out of the repo and are downloaded by scripts.
  - On ZeroGPU, `PORT` is 7861 and already taken by the platform; the app must listen on `GRADIO_SERVER_PORT` or 7860. `gradio_client` 2.0 renamed `hf_token` to `token`.
- Blocked on: nothing.
- Next: Stage 1, data ingestion, following ADR-0001's design rules.

## 2026-12-17

- Did: Wrote the build plan, pitch and data checks; ran Part 1 of the ZeroGPU hosting test locally (5 of 5 checks pass).
- Learned: Free Hugging Face accounts can no longer create Docker Spaces; Gemini's free tier can't serve EEA, Swiss or UK users.
- Blocked on: nothing.
- Next: Stage 0 decisions and CI.
