# Stage 1 checkpoint: Data ingestion

- Date / tag / commit: 18 Dec 2026 / `v0.1-data` / the commit this note is in
- Exit criteria:

  | Criterion | Result | Evidence |
  |---|---|---|
  | Trial count, storage size and bytes per trial recorded, with projected sizes for ADR-0001's levels 2-4 | Pass | [DATA.md, Section 13](../DATA.md#13-live-index-stage-1-snapshot-); [run 1 report](../ingest/2026-12-18-breast-cancer-run1.json) |
  | 20 random trials checked by hand: rules split correctly, offsets right | Pass | [Spot check](stage-1-spot-check.md): offsets right in 20 of 20; first pass by Claude, confirmed by the owner on 18 Dec 2026 (NCT07258563 and NCT05490433 compared with ClinicalTrials.gov) |
  | Re-running ingestion is idempotent | Pass | [Run 2 report](../ingest/2026-12-18-breast-cancer-run2.json): 2,453 unchanged, 0 new, 0 changed; database tests `test_insert_then_rerun_is_unchanged` and `test_batch_mixes_new_changed_and_unchanged` |

- Key numbers:
  - 2,453 recruiting breast cancer trials; 48,083 rules (19.6 per trial; 1.2% with no section); 30,054 sites. ClinicalTrials.gov data timestamp `2026-12-17T10:00:07`.
  - 48.1 MB on Neon (19.6 KB per trial: text 5.2 KB, keyword search 6.7 KB). 0 offset mismatches across all rules.
  - First load 67 s, re-run 40 s, from the owner's machine to AWS US East 1.
  - Projected: all cancer ~370 MB without vectors, ~1.5-2.1 GB with one vector per rule; everything recruiting ~1.3 GB without vectors.
  - Tests: 46 (37 unit tests, 9 database tests run in CI against Postgres 17 + pgvector).
- What went wrong and what changed:
  - One transaction per trial took over 2 s per trial over the network; batching 200 trials per transaction in pipeline mode fixed it.
  - The spot check found two splitter problems (heading preambles became rules; punctuation-only lines joined rules); both fixed with tests.
  - A database test assumed "pregnancy" and "pregnant" share a stem; they don't in Postgres's English stemmer.
  - The first, stopped load left one unfinished row in `ingest_runs` (run 1); harmless.
- Carried over to Stage 2:
  - Measure vector storage for real (Stage 1 only estimates it), and choose per-rule or per-trial vectors with that number (ADR-0003).
  - Add a cleaned form of rule text (markdown escapes, repeated HTML entities) for display and matching, keeping the exact text for quotes.
  - Treat parent rules as context, not as conditions: some sources indent unrelated rules (NCT05490433).
  - Non-eligibility text (withdrawal criteria, notes) sometimes becomes rules; expect *unknown* verdicts for these.
  - Keyword search doesn't connect word forms such as "pregnancy" and "pregnant"; embeddings should.
