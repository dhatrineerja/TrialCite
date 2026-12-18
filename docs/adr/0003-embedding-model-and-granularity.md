# 0003: Embedding model and what gets embedded

- Date: 18 Dec 2026
- Status: accepted (owner, 18 Dec 2026)
- Context: Stage 2's vector search needs an embedding model that runs on CPU in the free API host (ADR-0011), so live queries are embedded by the same model as the index, without a paid API. The Stage 1 estimate for one vector per rule was ~30 KB per trial plus an index: ~200-270 MB for breast cancer and ~1.5-2.1 GB for all cancer, over Neon's free 1 GB (DATA.md, Section 13).
- Options considered:
  1. **One vector per rule.** Finest matching, but ~10× the storage, and it would embed exclusion rules, which point the wrong way (see below).
  2. **One vector per trial** (title + conditions). Smallest, but misses details that only appear in the rules (stage, prior treatment, biomarkers).
  3. **A few chunks per trial:** the title and conditions, then the inclusion rules packed into chunks of up to ~1,200 characters, at most 6 chunks. A trial's score is its best chunk.
  - Models: **BAAI/bge-small-en-v1.5** (384 dimensions, MIT, ~130 MB, runs on CPU through fastembed/ONNX) against larger models (bge-base 768-d, e5-large) that need more memory and time on a free CPU, and against hosted embedding APIs that send text out and have quotas.
- Decision: **Option 3 with bge-small-en-v1.5.**
  - **Exclusion rules are never embedded.** A trial that excludes "prior chemotherapy" would otherwise look similar to a patient who had chemotherapy. Exclusion rules are all still checked by the matcher (ADR-0005).
  - Text is cleaned before embedding (markdown escapes, repeated HTML entities); stored rules keep the exact original for quotes.
  - **Exact search, no ANN index.** Search runs only over trials that pass the filters (a few thousand chunks), so an exact scan is fast enough and gives repeatable results. Add HNSW only if a wider index makes it slow.
  - Chunks record the model and the trial's content hash; `python -m retrieval.index` re-embeds only trials that changed.
- Evidence (measured 18 Dec 2026, [report](../ingest/2026-12-18-breast-cancer-embeddings.json)): 2,453 trials → **4,051 chunks (1.65 per trial)**; `trial_chunks` table **11.2 MB, 4.6 KB per trial** (vectors 6.2 MB, text 3.4 MB). Building took 811 s from the owner's machine. Search tests: tests/test_search_db.py.
- Consequences:
  - Projected with the measured 4.6 KB per trial: **all cancer ~87 MB of vectors (~460 MB with text and keyword search), everything recruiting ~300 MB (~1.6 GB in all)**. All cancer now fits Neon's free 1 GB with vectors included, which per-rule vectors would not have.
  - A full index build takes ~0.33 s per trial; level 4 (65,331 trials) would need ~6 hours, so builds must stay incremental and resumable (they are).
  - Matching detail lives in the per-rule LLM check, not in the vectors. Stage 3 measures whether per-rule vectors would improve recall enough to be worth their cost.
  - Changing the model means re-embedding everything; the stored model name makes old chunks easy to find.
