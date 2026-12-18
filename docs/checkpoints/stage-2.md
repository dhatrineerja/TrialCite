# Stage 2 checkpoint: Fixed RAG pipeline

- Date / tag / commit: 18 Dec 2026 / `v0.2-rag` / the commit this note is in
- Exit criteria:

  | Criterion | Result | Evidence |
  |---|---|---|
  | The example query returns ranked trials with cited verdicts | Pass | [Sample output](../media/2026-12-18-stage-2-example.txt): 5 trials checked; every met or not met verdict shows a quote from the rule and one from the patient description |
  | No *met* or *not met* verdict reaches the output without a verified quote | Pass | `tests/test_cite.py::test_no_met_or_not_met_without_verified_quotes`; `tests/test_retrieval.py::test_invented_quotes_are_downgraded_and_cannot_conflict` |
  | Fallback works when the main LLM is forced to fail | Pass | `tests/test_llm.py::test_main_model_forced_to_fail_falls_back`; region rule tested for EEA, Swiss, UK and unknown countries |

- Decisions: ADR-0003 (embeddings), ADR-0004 (hybrid search) and ADR-0005 (citation check) accepted by the owner, 18 Dec 2026.
- Pipeline: patient text → parser (LLM, fields checked against the text) → SQL filters (recruiting, age, sex, distance) → keyword + vector + distance ranks fused by RRF → one LLM call per trial for all its rules → citation check → status.
- Key numbers:
  - Example query: 2,363 of 2,453 trials pass the filters; 6 LLM calls (1 parse + 5 trials), all on Groq's free models.
  - Embeddings: 4,051 chunks, 11.2 MB, 4.6 KB per trial ([DATA.md, Section 14](../DATA.md#14-live-index-stage-2-embeddings-)). All cancer (level 2) now projects to ~460 MB in total, inside Neon's free 1 GB.
  - Tests: 103 (89 unit tests; 14 database tests, run in CI and once against a temporary database on Neon).
- What went wrong and what changed:
  - **Distance didn't rank:** first run put a trial 11,360 km away 4th for a patient in Chicago. Distance now reorders the trials relevance found (ADR-0004).
  - **"stage 3" didn't match "Stage III"**, nor "chemo" "chemotherapy", in keyword search: small query expansion added.
  - **Every rule was treated as required.** A trial listing cancer types ("one of: bladder, breast, lung…") was marked as a conflict 34 times because the patient's cancer wasn't lung, bladder and so on. Nested and cohort rules now never make a conflict on their own (ADR-0005). Cost: real conflicts inside the patient's own cohort aren't flagged (NCT05334069 requires no prior treatment for patients with cancer and shows as a possible match).
  - **The near-exact quote matcher accepted "aged 21" for a rule saying "aged 18".** Near-exact matches now must keep every number and negation, with a test.
  - **The display showed an exclusion rule that wasn't met as a problem.** Verdicts are now shown by their effect ("ok" or "CONFLICT").
  - **The first embedding run lost 900 trials of work:** one read left a transaction open, so each batch was only a savepoint, and Neon closed the long transaction. The index builder and demo now use autocommit; each batch commits.
  - Locally, the database tests failed through Neon's pooled connection, because recreating the schema changes the vector type's id and the pooler keeps prepared statements. Local runs use the direct host; CI uses a fresh Postgres.
- Seen in the output, not fixed (for Stage 3 to measure):
  - Short descriptions leave most rules unknown (54 of 55 for the top trial). That's the intended behaviour, but it makes "possible match" weak evidence.
  - Some reasoning is loose though the quotes are real: "Plan to be treated with neoadjuvant chemotherapy" judged not met from "already had chemo". The citation check proves the words exist, not the logic.
  - Ranking still favours broad multi-cancer trials (first hit is a HER2 solid-tumour trial, without the patient's HER2 status known).
- Carried over to Stage 3:
  - Labelled cases to measure ranking, verdict accuracy, the downgrade rate and the cost of the grouping rule.
  - Filter-only baseline against this pipeline.
