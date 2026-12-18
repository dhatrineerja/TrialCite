# 0004: Hybrid search and rank fusion

- Date: 18 Dec 2026
- Status: accepted (owner, 18 Dec 2026)
- Context: Stage 2 must find the trials worth checking for a patient before the LLM reads any rules, because each trial checked costs one LLM call and the free Groq quota allows ~3 trial checks a minute per model (ADR-0012). Keyword search finds exact terms ("HER2", "pembrolizumab") but misses paraphrases ("had chemo" against "prior chemotherapy"). Vector search finds paraphrases but blurs exact terms and numbers.
- Options considered:
  1. **Keyword only** (Postgres full-text, already built in Stage 1). Cheapest, but weak on paraphrase.
  2. **Vector only** (pgvector). Weak on drug names, gene names and stage numbers.
  3. **Both, fused by Reciprocal Rank Fusion (RRF).** Each ranker gives its top 50; a trial's score is the sum of 1 / (60 + rank) over the lists it appears in. Needs no score scaling or tuning between rankers.
  4. **Both, fused by a weighted sum of scores.** Needs the two score scales tuned against each other, which needs labelled data we don't have until Stage 3.
- Decision: **Option 3.**
  - **Hard filters first, in SQL:** overall status RECRUITING, the patient's age within the trial's limits, the patient's sex allowed. A limit the trial doesn't state never excludes it. Distance is to the nearest open site (recruiting, not yet recruiting, or by invitation); a `--max-km` limit is optional.
  - **The city is placed using the coordinates of trial sites already in the index**, not an outside geocoding service, so no patient text leaves the system for this. An unknown city turns off distance and says so.
  - **The keyword query** is the patient's condition, stage, biomarkers and treatments joined by OR (never the free text, never the location). It matches each trial's title and conditions (weight 2) plus its best-matching inclusion or unspecified rule. **Exclusion rules are left out of the ranking on both sides**, so a trial isn't pulled up by "no prior chemotherapy" for a patient who had chemotherapy. They are still all checked by the matcher.
  - **The vector query** is the same text, with bge's query prefix. A trial's score is its best chunk's cosine similarity (ADR-0003).
  - **Distance reorders, it doesn't select.** When the patient's city is placed, the trials either ranker found are also ranked by distance to their nearest open site, and that list joins the fusion. A nearby trial about something else can't enter because it's near. (First run without this: a trial 11,360 km away came 4th for a patient in Chicago.)
  - **Small query expansion:** stage numbers in both spellings ("stage 3" ↔ "stage III") and long forms of a few short words patients use ("chemo" → "chemotherapy").
  - RRF with k = 60, top 50 from each ranker; ties by NCT ID so results are repeatable.
- Evidence: tests/test_search_db.py (filters, distance, the relevant trial ranked first by both rankers); Checkpoint 2 example in docs/checkpoints/stage-2.md.
- Consequences:
  - Ranking can be measured and changed in Stage 3 (own cases and the TREC benchmark): weighted fusion, more candidates or a reranker can be compared against this baseline.
  - Every hit records its keyword, vector and distance ranks, so the evaluation can report what each ranker contributes.
  - Age and sex filtering depends on the structured fields ClinicalTrials.gov gives. A rule that only appears in the criteria text (for example "postmenopausal") is left to the matcher.
