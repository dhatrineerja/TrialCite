# TrialCite: Build Plan

> **Cited eligibility matching for clinical trials.**
> Describe a fictional patient, get a shortlist of recruiting trials, and see each eligibility rule marked *met*, *not met* or *unknown*, with a quote from the source text.

| | |
|---|---|
| **Project name** | TrialCite |
| **Owner** | Dhatri Neerja |
| **Plan version** | 1.2, 18 Dec 2026 (Stage 0 decisions: ADR-0001, 0002, 0012; widening path and stretch Stage 9) |
| **Companion document** | [PITCH.md](PITCH.md) |
| **Status** | Stage 2 complete (18 Dec 2026); Stage 3 next |

**Not medical advice.** TrialCite is a research project. It uses fictional patients only. It helps a doctor check trials faster and does not make decisions.

---

## Contents

1. [Goals and non-goals](#1-goals-and-non-goals)
2. [What "done" means](#2-what-done-means)
3. [How the work is proven](#3-how-the-work-is-proven)
4. [Repository layout](#4-repository-layout)
5. [Stages and checkpoints](#5-stages-and-checkpoints)
6. [Evaluation protocol](#6-evaluation-protocol)
7. [Timeline](#7-timeline)
8. [Risks](#8-risks)
9. [Decision log](#9-decision-log)
10. [Documentation checklist](#10-documentation-checklist)
11. [Progress tracker](#11-progress-tracker)

---

## 1. Goals and non-goals

### Goals

| # | Goal | How it is measured |
|---|---|---|
| G1 | Read the eligibility text itself, not only the listed fields | Share of rules checked by structured filters before any live LLM call |
| G2 | Cited or unknown: every *met* or *not met* call quotes the source | Citation faithfulness; zero uncited verdicts in the UI |
| G3 | Measured with an ablation: filter-only vs fixed RAG vs agentic | Published table across all three versions |
| G4 | Tested on a public benchmark and on our own set | TREC Clinical Trials results plus own set results |
| G5 | Runs reliably on free tiers | Cost per query, fallback success rate, cache hit rate |
| G6 | Deployed and usable by anyone | Live URL, sample queries, uptime notes |

### Non-goals

- Clinical validation, or any claim of clinical use.
- Covering all 500,000+ studies in v1. v1 scope is **recruiting breast cancer trials** (ADR-0001). Widening is a real goal, planned in stages after v1 (see [Stage 9](#stage-9-stretch-widen-the-scope) and ADR-0001's widening path); the design must not block it.
- Beating TrialGPT. We claim it only if both run on the same benchmark under the same conditions.
- Handling real patient data. Fictional patients only, everywhere, including logs and tests.

---

## 2. What "done" means

The project is done when all of these are true:

- [ ] A public URL takes a patient description and returns ranked trials with per-rule verdicts and quotes.
- [ ] Every verdict shown is *met*, *not met* (each with a quote) or *unknown*.
- [ ] The "not medical advice" notice appears on every result.
- [ ] An evaluation report compares filter-only, fixed RAG and agentic versions on our set and a public benchmark.
- [ ] The report covers retrieval recall, per-criterion accuracy, citation faithfulness, abstention and cost per query.
- [ ] The index refreshes daily without manual steps, and failures raise an alert.
- [ ] Anyone can reproduce the evaluation from the repository with one command and their own API keys.
- [ ] The README, architecture notes, decision records, evaluation report and demo video are published.
- [ ] Every `[X]` is filled in from results files.

---

## 3. How the work is proven

Each claim about this project must point to evidence that a stranger can check. This section sets the rules.

### 3.1 Evidence rules

1. **Every number has a source file.** Each metric in the README or pitch links to a results file in `eval/results/` that names the git commit, date, model, dataset version and config.
2. **Every stage ends with a git tag** (for example `v0.2-rag`) and a short checkpoint note in `docs/checkpoints/`.
3. **Every design choice has a decision record** in `docs/adr/`, including choices that were rejected.
4. **Failures are kept.** Negative results, such as the agent not beating the fixed pipeline, go into the evaluation report, not out of it.
5. **Demos are recorded.** Each deploy-ready stage adds screenshots or a short screen recording to `docs/media/`.
6. **Traces are shareable.** Langfuse traces for the sample queries are exported (or linked if public) so reviewers can see why the agent acted.

### 3.2 Evidence by artefact

| Artefact | Where it lives | What it proves |
|---|---|---|
| Git tags and GitHub releases | Repository | Work was done in stages, in order |
| Checkpoint notes | `docs/checkpoints/` | What each stage achieved and what it missed |
| Development log | `docs/DEVLOG.md` | Steady progress, problems met and how they were solved |
| Decision records | `docs/adr/` | Engineering judgement, trade-offs considered |
| Evaluation results | `eval/results/*.json` and `docs/EVAL_REPORT.md` | Every published metric |
| CI runs and badges | GitHub Actions | Tests pass; refresh job runs daily |
| Kaggle notebook | Public Kaggle link plus copy in `notebooks/` | GPU extraction and embedding were done as described |
| Langfuse traces | Exported JSON in `docs/traces/` | Agent behaviour is observable |
| Screenshots and video | `docs/media/` and a 2-3 minute demo video | The app works end to end |
| Live demo | Vercel URL | It is deployed |
| Pitch | `docs/PITCH.md` | The project can be explained in two minutes |

### 3.3 Results file format

Each evaluation run writes one JSON file:

```json
{
  "run_id": "2027-01-20_fixed-rag_own-set",
  "git_sha": "abc1234",
  "date": "2027-01-20",
  "pipeline": "fixed-rag",
  "dataset": "own-set-v1",
  "n_cases": 0,
  "index_snapshot": "2027-01-18",
  "llm": "provider/model-name",
  "embedding_model": "name",
  "reranker": "name or none",
  "metrics": {
    "recall_at_10": null,
    "criterion_accuracy": null,
    "citation_faithfulness": null,
    "abstention_rate": null,
    "error_rate_when_answering": null,
    "cost_per_query_usd": null,
    "p50_latency_s": null
  },
  "notes": ""
}
```

---

## 4. Repository layout

```
trialcite/
├── README.md                  # What it is, live link, results table, how to run
├── LICENSE
├── CHANGELOG.md               # One entry per tagged release
├── .github/workflows/
│   ├── ci.yml                 # Lint, type check, tests on every push
│   ├── refresh.yml            # Daily index refresh
│   └── eval.yml               # Manual or weekly evaluation run
├── ingest/                    # ClinicalTrials.gov download and parsing
├── db/                        # The only module that talks to Postgres (schema, writes, storage report)
├── extract/                   # Eligibility-text-to-fields logic (shared with Kaggle)
├── retrieval/                 # Filters, hybrid search, reranker
├── matcher/                   # Per-criterion verdicts, citation checker
├── agent/                     # Agent loop, tools, step cap
├── api/                       # FastAPI app mounted in Gradio (ZeroGPU Space), rate limits, cache, LLM fallback
├── web/                       # Next.js site
├── notebooks/                 # Kaggle notebook copies
├── eval/
│   ├── datasets/              # Own set (fictional) and benchmark loaders
│   ├── labels/                # Human labels and labelling guide
│   ├── runners/               # One command per pipeline version
│   └── results/               # JSON results, never edited by hand
├── tests/
└── docs/
    ├── PLAN.md                # This file
    ├── PITCH.md
    ├── ARCHITECTURE.md
    ├── EVAL_REPORT.md
    ├── DATA.md                # Sources, licences, snapshot dates
    ├── SAFETY.md              # Scope, disclaimer, privacy rules
    ├── DEVLOG.md
    ├── adr/                   # 0001-*.md, 0002-*.md, ...
    ├── checkpoints/           # stage-0.md ... stage-8.md
    ├── traces/
    └── media/
```

---

## 5. Stages and checkpoints

Each stage has a goal, tasks, a checkpoint (exit criteria that must all pass) and the evidence to commit. Do not start a stage until the previous checkpoint passes, except where noted.

The order follows the source report's build plan, with a set-up stage before it and a publishing stage after it.

---

### Stage 0: Groundwork

**Goal:** Remove unknowns before writing pipeline code.

**Tasks**

- [x] Create the public repository with the layout above, a licence and CI running lint and an empty test.
  - *18 Dec 2026: repository public; layout, `pyproject.toml` and `.github/workflows/ci.yml` (ruff, mypy, pytest) added and passing locally. CI green on GitHub on `ebaa113`.*
- [x] Choose the disease area and write it down (ADR-0001). Proposed: breast cancer, then widen to oncology if storage allows.
  - *[ADR-0001](adr/0001-disease-area-and-scope.md) accepted 18 Dec 2026. Breast cancer is the first data set only; the code stays disease-agnostic. Measured 17 Dec 2026: 2,454 recruiting breast cancer trials, about 46,700 rules, an estimated 200-300 MB on Neon (1 GB limit). See [DATA.md, Section 3](DATA.md#3-scope-and-storage-test).*
- [x] Check current free-tier limits on each provider's own dashboard: Groq, Gemini, Neon, Kaggle GPU hours, Hugging Face Spaces, Vercel Hobby, Langfuse Hobby. Record the figures and the date checked in `docs/DATA.md`. The source report notes that several of these were unconfirmed.
  - *Public pages checked 17 Dec 2026; see [DATA.md](DATA.md). Groq, Gemini and Kaggle limits recorded from the owner's accounts on 18 Dec 2026. Small follow-ups (Kaggle reset period and AI Models credits; Gemma terms) are listed in DATA.md "Still open".*
- [x] **Choose the API host (ADR-0011).** Free Hugging Face accounts can no longer create Docker Spaces. Options are in [DATA.md, Section 7](DATA.md#7-hugging-face-spaces-blocker).
  - *[ADR-0011](adr/0011-api-host.md) accepted 18 Dec 2026: a free Gradio Space on ZeroGPU with FastAPI routes; 5 of 5 checks passed on the Space ([RESULTS.md](../spikes/zerogpu-hosting/RESULTS.md)). HF PRO is the fallback.*
- [x] **Choose the LLM fallback policy (ADR-0012).** Gemini's free tier can't serve users in the EEA, Switzerland or UK, and Google may use inputs to improve its products.
  - *[ADR-0012](adr/0012-llm-fallback-policy.md) accepted 18 Dec 2026: Groq first, then Gemini Flash Lite except for EEA, Swiss, UK or unknown-country visitors; Gemma 4 for offline evaluation.*
- [x] Check access and terms for the TREC Clinical Trials track data (2021/2022) and record what is allowed (ADR-0002). If access fails, pick an alternative public set and record why.
  - *Checked on 17 Dec 2026; see the [benchmark facts in Stage 3](#benchmark-facts-checked-17-dec-2026). Access is public with no sign-up. Before you rely on these facts, re-open the NIST licence and the ClinicalTrials.gov terms pages, copy their exact wording into ADR-0002, and record the date you did it.*
  - *[ADR-0002](adr/0002-public-benchmark-and-terms.md) accepted 18 Dec 2026. Full NIST wording copied 18 Dec 2026; ready to accept.*
- [x] Write [`docs/SAFETY.md`](SAFETY.md): fictional patients only, the disclaimer wording, and that free LLM tiers may use inputs.
- [x] Start [`docs/DEVLOG.md`](DEVLOG.md).

**Checkpoint 0** (tag `v0.0-groundwork`)

- [x] Repository public, CI green.
- [x] Disease area, benchmark access and provider limits recorded with dates.
- [x] Safety rules written.

**Evidence:** `docs/DATA.md`, `docs/SAFETY.md`, ADR-0001, ADR-0002, `docs/checkpoints/stage-0.md`.

---

### Stage 1: Data ingestion

**Goal:** A clean local copy of recruiting trials for the chosen area.

**Tasks**

- [x] Download recruiting trials for the area from the ClinicalTrials.gov API. The condition query is configuration, not code, and every stored trial records the area it was fetched for (ADR-0001 design rules).
- [x] Store per trial: NCT ID, title, conditions, phase, status, age limits, sex, locations with coordinates where available, last-update date, and the full eligibility criteria text. **Drop contact names, emails and phone numbers.** ClinicalTrials.gov's terms forbid using extracted emails for marketing, and TrialCite doesn't need them.
- [x] Use API pages of up to 1,000 trials, pause about 2 s between requests, and retry with backoff on HTTP 429. There is no official rate limit (see DATA.md, Section 2).
- [x] Split eligibility text into inclusion and exclusion rules, each with a stable ID and character offsets into the original text (needed for citations later).
- [x] Load into Postgres with pgvector on Neon, through one database module that takes the area as input. Measure storage used, and **record bytes per trial** for text, keyword index and vectors separately, so wider scopes can be costed.
  - *18 Dec 2026: 48.1 MB, 19.6 KB per trial (text 5.2 KB, keyword search 6.7 KB). Vectors aren't stored until Stage 2, so their size is an estimate (~30 KB per trial per-rule, plus index); Stage 2 must measure it. See [DATA.md, Section 13](DATA.md#13-live-index-stage-1-snapshot-).*
- [x] Write `docs/DATA.md`: source, query used, snapshot date, row counts, storage used.
- [x] Unit tests for parsing, including messy criteria text (nested bullets, no headings, mixed languages) and **criteria from outside oncology** (for example diabetes and cardiology), so the splitter isn't tuned to cancer trials.

**Checkpoint 1** (tag `v0.1-data`)

- [x] Trial count, storage size and bytes per trial recorded, with the projected size of ADR-0001's levels 2-4.
- [x] A random sample of 20 trials checked by hand: rules split correctly and offsets point at the right text.
  - *18 Dec 2026 ([spot check](checkpoints/stage-1-spot-check.md)): offsets right in 20 of 20, two splitter fixes made; confirmed by the owner.*
- [x] Re-running ingestion is idempotent.
  - *Run 2: all 2,453 unchanged, nothing rewritten ([report](ingest/2026-12-18-breast-cancer-run2.json)); also covered by database tests.*

**Evidence:** row counts, storage figure, the 20-trial spot check table, parser tests.

---

### Stage 2: Fixed RAG pipeline

**Goal:** The simplest complete pipeline: patient text in, cited verdicts out.

**Tasks**

- [x] Patient parser: turn free text into structured fields (age, sex, location, condition, stage, prior treatments). Ask for missing key fields rather than guessing.
  - *`matcher/patient.py`: an age is kept only if that number is in the text; missing age, sex or condition stops the search with questions (`--allow-missing` overrides).*
- [x] Structured filters: recruiting status, age, sex, distance from location.
  - *In SQL (`db/retrieval.py`); the city is placed from trial site coordinates already in the index, so no outside geocoding.*
- [x] Hybrid search: keyword (Postgres full-text) plus embeddings (pgvector) with a simple score fusion. Use a small CPU embedding model so live queries match the index.
  - *bge-small-en-v1.5 on 1.65 chunks per trial, exclusion rules never embedded ([ADR-0003](adr/0003-embedding-model-and-granularity.md)); RRF of keyword, vector and (within those) distance ranks ([ADR-0004](adr/0004-hybrid-search-and-fusion.md)). Measured vector storage: 4.6 KB per trial.*
- [x] Per-criterion matcher: for each rule of the top trials, the LLM returns *met*, *not met* or *unknown* with a quote.
  - *Two quotes per verdict, one from the rule and one from the patient description; up to 60 rules per call (`matcher/verdicts.py`).*
- [x] Citation checker: verify the quote exists in the trial text (exact or near-exact match against stored offsets). If it fails, force the verdict to *unknown*.
  - *Both quotes checked; near-exact matches may not change a number or a negation ([ADR-0005](adr/0005-citation-check.md)).*
- [x] LLM order per ADR-0012: Groq models (gpt-oss-120b → gpt-oss-20b → qwen3.8-27b), then Gemini Flash Lite, moving on at limits or errors; log which model answered. One call per trial checks all of its rules. Keep the provider behind one interface so the order is configuration.
  - *`matcher/llm.py`, with a prompt cache so re-runs cost no quota. Gemini only with a `--country` outside the EEA, Switzerland and UK.*
- [x] Simple command-line demo.
  - *`python -m matcher "<fictional patient>" [--country US] [--k 5] [--verbose] [--json]`.*

**Checkpoint 2** (tag `v0.2-rag`)

- [x] The example query from the report ("58-year-old woman in Chicago with stage 3 breast cancer, already had chemo") returns ranked trials with cited verdicts.
  - *18 Dec 2026: [sample output](media/2026-12-18-stage-2-example.txt); 5 trials checked, every met or not met verdict quoted; see the [checkpoint note](checkpoints/stage-2.md).*
- [x] No *met* or *not met* verdict reaches the output without a verified quote (covered by a test).
  - *`tests/test_cite.py::test_no_met_or_not_met_without_verified_quotes`, plus tests that invented quotes can't create a conflict.*
- [x] Fallback works when the main LLM is forced to fail (covered by a test).
  - *`tests/test_llm.py::test_main_model_forced_to_fail_falls_back`; in the live run the chain also moved on from gpt-oss-120b, so answers came from all three Groq models.*

**Evidence:** sample output saved to `docs/media/`, tests, ADR on embedding model choice, ADR on score fusion.

---

### Stage 3: Evaluation set and baselines

**Goal:** Measure before improving. This is the stage that separates the project from existing demos.

**Tasks**

- [x] Own set: write 30-50 fictional patient cases covering easy, borderline and tricky cases (missing details, synonyms such as "heart attack" vs "myocardial infarction", exclusion traps).
- [x] Label relevant trials per case, and label a sample of per-criterion verdicts by hand. Write the labelling guide in `eval/labels/GUIDE.md`.
- [ ] Public benchmark: build a separate **benchmark index** (see Stage 3b below) and load the TREC topics and judgements into it.
- [x] Filter-only baseline: structured filters plus keyword search, no LLM.
- [ ] Run filter-only and fixed RAG on both sets and save results files.
- [x] Measure cost per query and latency.
- [x] First draft of `docs/EVAL_REPORT.md`.

#### Stage 3b: Benchmark index

**Why it is needed.** The TREC judgements refer to an **April 27, 2021 snapshot** of ClinicalTrials.gov, covering every condition and every recruiting status. The live index holds only recruiting trials in one disease area, as they are today. Most trials that TREC judged are missing from the live index, and their text has changed since 2021. Scoring the live index against TREC would give meaningless numbers, so the benchmark runs on its own index built from the snapshot.

##### Benchmark facts (checked 17 Dec 2026)

| Item | Value | Source |
|---|---|---|
| Corpus | ClinicalTrials.gov snapshot from April 27, 2021, in XML (ClinicalTrials.gov `public.xsd` schema), 5 zip parts of about 282-365 MB each (about 1.7 GB in all) | trec-cds.org 2021 and 2022 pages |
| Corpus size | 375,580 trials (ir_datasets); the 2022 overview paper says 375,581 | ir-datasets.com; overview paper |
| 2021 topics | 75 synthetic patient descriptions | NIST `topics2021.xml` |
| 2021 judgements | 35,832 judgements on 26,162 distinct trials: 24,243 not relevant (0), 6,019 excluded (1), 5,570 eligible (2) | Counted from NIST `qrels2021.txt` |
| 2022 topics | 50 synthetic patient descriptions | NIST `topics2022.xml` |
| 2022 judgements | 35,394 judgements on 26,585 distinct trials: 28,419 not relevant (0), 3,036 excluded (1), 3,939 eligible (2) | Counted from NIST `qrels2022.txt` |
| Both years combined | 48,714 distinct judged trials, of which 16,574 were graded excluded or eligible at least once | Counted |
| Judgement file format | `topic 0 NCT-ID grade` | NIST qrels files |
| Checksums (SHA-256) | `qrels2021.txt` `ba7a2cdd…6e8ac`; `qrels2022.txt` `e569a531…0c5c` (full values go in `docs/DATA.md`) | Computed |
| Access | Public download from NIST and trec-cds.org; no sign-up or agreement found | Pages above |
| Licence (topics, judgements) | data.gov lists the NIST licence (nist.gov/open/license): works by NIST employees are not under US copyright; modifying and redistributing are allowed; NIST must be named as the source; changes must be noted; provided as is | data.gov catalog; NIST licence page |
| Licence (trial text) | ClinicalTrials.gov terms: name ClinicalTrials.gov as the source, keep the data current, and show the date ClinicalTrials.gov processed it. Some content may be under third-party copyright, and the data is under international copyright outside the US. The latest revision found is January 2023 | ClinicalTrials.gov terms page (from search excerpts; read in full and confirm) |
| Loader | `ir_datasets`: documents in `clinicaltrials/2021`; queries and judgements in `clinicaltrials/2021/trec-ct-2021` and `clinicaltrials/2021/trec-ct-2022` | ir-datasets.com |
| Citation | Roberts K, Demner-Fushman D, Voorhees EM, Bedrick S, Hersh WR. *Overview of the TREC 2022 Clinical Trials Track.* TREC 2022 proceedings, NIST. Cite the 2021 overview as well if you use 2021 data | NIST proceedings |

**What this means for the repository**

- **Don't commit the corpus.** It is about 1.7 GB, and the ClinicalTrials.gov terms ask anyone who redistributes the data to keep it current, which a 2021 snapshot can't be. Scripts download it from the source instead.
- Downloading the judgement and topic files in scripts is the simplest option. The NIST licence allows them to be redistributed, but they are small and easy to fetch.
- **Never show the snapshot in the live app.** It contains closed and outdated trials. Use it for offline evaluation only.

**Tasks**

- [x] Write ADR-0010 to choose the benchmark index design:
  - **Option A (preferred): the full snapshot, indexed offline.** Index all ~375k trials in a local Postgres with pgvector (in Docker), or in a Kaggle notebook, but not on the free Neon tier. Treat trials nobody judged as not relevant, which is standard TREC practice. This is the only setup that allows a fair comparison with published TREC and TrialGPT numbers.
  - **Option B (fallback): only the judged trials,** about 48.7k across both years. This is cheaper, but recall comes out higher than it really is, because every candidate was already picked by the participants' systems. If you use it, label every result "judged-only subset" and do not compare it with published numbers.
- [x] `eval/benchmark/download.py`: download the 5 corpus zips, the topics and the judgements; check them against the stored checksums; and record the download date.
- [x] `eval/benchmark/build_index.py`: parse the snapshot XML with the **same** Stage 1 parser and criteria splitter, and embed with the **same** model as the live index. Write to a separate database or schema called `bench_2021`, so it can never mix with the live index.
- [ ] Turn TREC topics into the patient-input format the pipeline expects. Keep the original text, and log any parsing failures.
- [ ] Map TREC grades onto the evaluation:
  - Retrieval: count grade 2 (eligible) as relevant. Report a second figure that also counts grade 1 (excluded) as relevant.
  - Exclusion checking: for trials graded 1, check whether the matcher marks at least one exclusion rule *not met*. This tests the "reads the eligibility text" claim directly.
- [x] Turn off the filters that don't apply to the benchmark: location, and "recruiting only". TREC topics have no location, and the snapshot holds every status. Record which filters were off in each results file.
- [x] Use the official TREC measures from the overview paper, such as NDCG@10 and P@10, alongside recall@k. Score with `trec_eval` or `ir_measures`, so the numbers are comparable.
- [x] Split the topics: use the 2021 topics (75) as the dev set for tuning, and keep the 2022 topics (50) held out for final results only. Record the split in ADR-0010.
- [ ] Budget LLM calls. Per-criterion checks on 50+ topics × top-k trials use a lot of free quota. Cache every LLM call by (trial, rule, patient) and cap k (for example, k = 10 for the criterion stage). Put the call count and estimated cost in the results file.
- [x] Add `make bench`, which runs download → build → run → score, so anyone can reproduce the benchmark from a clean machine.
- [x] Add a "Benchmark index" section to `docs/DATA.md`: snapshot date, counts, checksums, licence wording, and the date you checked it.

**Checkpoint 3** (tag `v0.3-eval`)

- [ ] One command reproduces each baseline run on the own set and on the benchmark.
- [x] The benchmark index is built from the April 27, 2021 snapshot. Its trial count matches the expected corpus size (375,580 or 375,581), or the difference is explained.
- [x] Every judged trial ID in both judgement files is found in the benchmark index, or the missing ones are listed.
- [ ] Results files exist for filter-only and fixed RAG on both sets. Each file records `index: bench_2021`, the design option (A or B), the filters that were off, and the dev or test split.
- [ ] ADR-0002 (terms) and ADR-0010 (benchmark index design) are accepted.
- [ ] Labelling guide and agreement check written (if a second person labels a subset, report agreement; if not, say so).

**Evidence:** `eval/results/*.json`, `docs/EVAL_REPORT.md` v1, labelling guide, the benchmark section in `docs/DATA.md`, ADR-0010.

---

### Stage 4: Kaggle GPU job

**Goal:** Use free GPU time for the bulk work so the live app stays on CPU.

**Tasks**

- [ ] Kaggle notebook that embeds all trials and runs an open LLM to turn eligibility rules into structured fields (minimum and maximum age, cancer stage, biomarkers, prior treatments required or excluded, performance status).
- [ ] Save checkpoints often, since sessions time out.
- [ ] Load results into the index with a version number.
- [ ] Check extraction quality on a hand-labelled sample of rules; report precision per field.
- [ ] Update the matcher so rules covered by structured fields are checked by filters first, and only the rest go to the live LLM.
- [ ] Re-run the evaluation; record the change in live LLM calls per query.

**Checkpoint 4** (tag `v0.4-extract`)

- [ ] Public Kaggle notebook link in the README.
- [ ] Extraction precision reported per field.
- [ ] Reduction in live LLM calls per query measured (this fills an `[X]` in the pitch).
- [ ] No drop in criterion accuracy versus Stage 3, or the drop is reported and explained.

**Evidence:** notebook, extraction quality table, new results files.

---

### Stage 5: Reranker and limited agent

**Goal:** Add the smarter parts only if they help, and prove it either way.

**Tasks**

- [ ] Add a CPU reranker over the top 30-50 candidates. Measure the change in recall and latency.
- [ ] Agent loop with a fixed step cap and these tools: ask a follow-up question, rewrite or widen the search, rerank, check criteria, and look up PubMed for drug or condition background.
- [ ] Trace every agent step in Langfuse.
- [ ] Run the full ablation: filter-only, fixed RAG, fixed RAG + reranker, agentic, on both sets.
- [ ] Decide which version ships, by the rule in the source report: keep the simpler version unless the agent finds more correct trials. Record the decision as an ADR.

**Checkpoint 5** (tag `v0.5-agent`)

- [ ] Ablation table complete in `docs/EVAL_REPORT.md`.
- [ ] Step cap tested: the agent cannot exceed it.
- [ ] Shipping decision recorded with the numbers behind it.

**Evidence:** ablation table, Langfuse trace exports for 3-5 sample queries, ADR on the shipping decision.

---

### Stage 6: Deployment

**Goal:** A public, reliable demo on free tiers.

**Tasks**

- [ ] FastAPI deployed as a Gradio Space on ZeroGPU (ADR-0011): listen on `GRADIO_SERVER_PORT` or 7860, not `PORT`; keep the unused `@spaces.GPU` stub. Before going live, read Hugging Face's terms for CPU-only apps on ZeroGPU and load-test with several users; if either fails, move to HF PRO and update "everything runs free" in the README and pitch.
- [ ] Next.js site on Vercel: patient input, trial list, per-rule verdicts with highlighted quotes and links to the trial page on ClinicalTrials.gov.
- [ ] "Not medical advice" notice on every result; a banner saying to use fictional patients only.
- [ ] Credit "ClinicalTrials.gov" as the data source and show each trial's last-processed date, as ClinicalTrials.gov's terms require.
- [ ] Add a "How this data was processed" page that **states the modifications** (rules split out, fields extracted, AI verdicts added), as the terms require. Each trial links to its unmodified record.
- [ ] Apply ADR-0012's region rule: never call Gemini for visitors from the EEA, Switzerland or UK, or whose country is unknown; test it.
- [ ] Response cache, per-user rate limits, step cap, and switching between models (Groq, then Gemini Flash Lite where allowed).
- [ ] If both LLMs fail, show a clear message and cached sample results.
- [ ] Sample queries on the home page.
- [ ] Secrets only in GitHub, Vercel and Hugging Face secret settings; run a secret scan.
- [ ] Handle the Space sleeping when idle (show a "waking up" state; a restart took 22 s in the hosting test). Measure how long an idle ZeroGPU Space waits before it sleeps.

**Checkpoint 6** (tag `v0.6-deploy`)

- [ ] Live URL works from a fresh browser.
- [ ] Forced failure of both LLMs shows the fallback message and cached samples.
- [ ] Rate limit triggers as expected.
- [ ] Screenshots and a first screen recording committed.

**Evidence:** live URL, `docs/media/`, `docs/ARCHITECTURE.md` updated with the deployed diagram.

---

### Stage 7: Operations

**Goal:** It keeps working without you.

**Tasks**

- [ ] GitHub Actions daily refresh: fetch new or changed trials only, re-embed and re-extract on CPU (or queue for the next Kaggle run if too many), mark closed trials as not recruiting.
- [ ] Failure alerts for the refresh job (GitHub notification or email).
- [ ] Test suite: parsing, filters, citation checker, fallback, rate limit, step cap; API contract tests.
- [ ] Weekly or manual evaluation workflow that writes a results file.
- [ ] Monitor usage against free quotas.

**Checkpoint 7** (tag `v0.7-ops`)

- [ ] Seven consecutive successful daily refreshes visible in Actions history.
- [ ] A deliberate refresh failure raises an alert.
- [ ] CI badge green; test coverage reported.

**Evidence:** Actions history, CI badges, alert screenshot.

---

### Stage 8: Publish and showcase

**Goal:** Make the work easy for anyone, such as an engineer, a researcher or a clinician, to verify.

**Tasks**

- [ ] Final `docs/EVAL_REPORT.md` with all five metrics across all versions, limitations, and a clear statement that results are not clinical validation.
- [ ] README: one-line pitch, live link, demo GIF, results table with links to results files, architecture diagram, how to reproduce, safety notice.
- [ ] 2-3 minute demo video.
- [ ] Short write-up (blog post) about what worked, what did not, and the ablation result.
- [ ] Fill in every `[X]` from results files.
- [ ] Final release `v1.0` with a changelog.
- [ ] Optional: finance variant note (same architecture over SEC EDGAR filings) as a design sketch, not a build.

**Checkpoint 8** (tag `v1.0`)

- [ ] Every item in [Section 2](#2-what-done-means) ticked.
- [ ] A person outside the project can follow the README and reproduce one evaluation run.

**Evidence:** release page, video link, write-up link, final evaluation report.

---

### Stage 9 (stretch): Widen the scope

**Goal:** Move from breast cancer to all cancer (ADR-0001, level 2) without losing quality, then decide on further areas. Start only after `v1.0`.

**Tasks**

- [ ] Using Stage 1's bytes per trial, choose the storage layout that fits all cancer (about 18,900 trials) in Neon's free 1 GB: one vector per trial chunk, `halfvec`, or both. Record it as a new ADR.
- [ ] Re-run ingestion and Kaggle extraction for all cancer; check GPU hours against Kaggle's quota before starting.
- [ ] Add fictional cases for other cancers to the own set (new version; keep the old version frozen).
- [ ] Re-run the evaluation on the own set and the TREC benchmark; compare with v1.
- [ ] Decide on level 3 (several areas, one Neon project each, routed by condition) in a new ADR, with costs from the measurements.

**Checkpoint 9** (tag `v1.1-oncology`)

- [ ] All recruiting cancer trials searchable on the live site.
- [ ] Storage on Neon recorded and under the free limit.
- [ ] Evaluation shows no drop in criterion accuracy or citation faithfulness versus v1, or the drop is reported and explained.

**Evidence:** storage figure, results files for v1 and v1.1 side by side, the new ADRs.

---

## 6. Evaluation protocol

### 6.1 Datasets

| Set | Purpose | Size target | Notes |
|---|---|---|---|
| Own set v1 | Shows the product works for realistic queries | 30-50 cases | Fictional patients, hand labels, frozen once published |
| TREC Clinical Trials 2021 (dev) | Tuning on a public set | 75 topics, 35,832 judgements | Separate benchmark index built from the April 27, 2021 snapshot (Stage 3b) |
| TREC Clinical Trials 2022 (held-out test) | Lets others compare | 50 topics, 35,394 judgements | Same snapshot; used only for final numbers; also used in the TrialGPT paper |
| Extraction sample | Checks the Kaggle extraction | 100-200 rules | Hand labelled |

Freeze each set with a version number. Never tune on the test split; keep a small separate dev split for tuning.

### 6.2 Metrics

| Metric | Definition |
|---|---|
| Retrieval recall@k | Share of labelled relevant trials that appear in the top k (report k = 10 and 50) |
| Per-criterion accuracy | Share of verdicts (*met*, *not met*, *unknown*) that match the human label |
| Citation faithfulness | Share of quotes that both exist in the source and support the verdict (human or LLM-judge check, stated which) |
| Abstention rate | Share of verdicts that are *unknown* |
| Error rate when answering | Share of *met* or *not met* verdicts that are wrong |
| Cost per query | Tokens and estimated cost, plus count of LLM calls |
| Latency | p50 and p95 end-to-end time |

Report abstention and error rate together: a system that knows when it does not know is the safer one.

### 6.3 Versions compared

1. Filter-only baseline
2. Fixed RAG
3. Fixed RAG + reranker
4. Agentic

### 6.4 Honesty rules

- Do not claim to beat TrialGPT unless both ran on the same benchmark and split.
- Report variance where it is cheap to do so (for example, run LLM-based steps 3 times on a subset).
- Do not present benchmark results as clinical validation.

---

## 7. Timeline

An estimate for part-time work (about 10-15 hours a week). Adjust after Stage 0.

| Week | Stage | Checkpoint |
|---|---|---|
| 1 | 0 Groundwork | `v0.0-groundwork` |
| 2 | 1 Data ingestion | `v0.1-data` |
| 3-4 | 2 Fixed RAG pipeline | `v0.2-rag` |
| 5-6 | 3 Evaluation set and baselines | `v0.3-eval` |
| 7 | 4 Kaggle GPU job | `v0.4-extract` |
| 8-9 | 5 Reranker and agent | `v0.5-agent` |
| 10 | 6 Deployment | `v0.6-deploy` |
| 11 | 7 Operations | `v0.7-ops` |
| 12 | 8 Publish and showcase | `v1.0` |
| 13-14 | 9 Widen to all cancer (stretch) | `v1.1-oncology` |

Stage 3 usually takes longer than planned. If time runs short, cut the agent (Stage 5) before cutting evaluation (Stage 3).

---

## 8. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Free-tier limits change or are lower than expected | Medium | High | Check dashboards in Stage 0; caching; fallback; smaller scope |
| TREC data access or terms block use | Low (public download, NIST licence) | Medium | Confirm the terms in Stage 0; don't redistribute the corpus; fall back to another public set and say so |
| No free container host for the API (HF Docker needs PRO) | Confirmed | High | ADR-0011 in Stage 0; Gradio-on-ZeroGPU spike, or pay $9/month and say so |
| Gemini free tier not allowed for EEA, Swiss or UK users | Confirmed | Medium | ADR-0012: Gemini skipped for those regions and unknown countries; tested; VPN risk accepted |
| Langfuse quota used up by benchmark runs | High | Low | Sample benchmark traces, or self-host Langfuse locally for evaluation |
| Benchmark index too large for free hosting | High | Low | Index it offline (local Docker or Kaggle), never on Neon; fall back to the judged-only subset and label it as such |
| Benchmark scores mixed up with live-index scores | Medium | High | Separate `bench_2021` schema; every results file names its index |
| Index exceeds database storage | Medium | Medium | One disease area; smaller embeddings; measure in Stage 1 |
| Eligibility text too messy to split reliably | Medium | Medium | Hand spot checks; fall back to whole-text matching for bad cases |
| LLM quotes text that is not in the source | High | High | Citation checker forces *unknown*; tested |
| Agent adds cost without better results | Medium | Low | Ablation decides; ship the simpler version |
| Labelling takes too long | High | Medium | Start with 30 cases; label a sample of criteria, not all |
| Someone enters real patient data | Low | High | Banner, safety page, no storage of inputs beyond cache, no logging of raw inputs in production |
| Kaggle session timeouts | High | Low | Frequent checkpoints; resumable job |

---

## 9. Decision log

Record each decision as `docs/adr/NNNN-title.md` using this template:

```markdown
# NNNN: Title

- Date:
- Status: proposed | accepted | replaced by NNNN
- Context: what problem, what constraints
- Options considered: at least two, with trade-offs
- Decision:
- Evidence: links to results files or measurements
- Consequences: what this makes easier or harder
```

Planned decisions:

| ADR | Topic | Stage |
|---|---|---|
| 0001 | Disease area and scope | 0 |
| 0002 | Public benchmark and its terms | 0 |
| 0003 | Embedding model and dimensions | 2 |
| 0004 | Hybrid score fusion method | 2 |
| 0005 | Citation check method | 2 |
| 0006 | Extraction model and fields | 4 |
| 0007 | Reranker choice | 5 |
| 0008 | Ship fixed or agentic pipeline | 5 |
| 0009 | Caching and rate-limit policy | 6 |
| 0010 | Benchmark index design (full snapshot or judged-only) and dev/test split | 3 |
| 0011 | API host (HF PRO, Gradio on ZeroGPU, another host, or split design) | 0 |
| 0012 | LLM fallback policy: accepted, Groq then geo-limited Gemini Flash Lite live, Gemma 4 offline | 0 |

---

## 10. Documentation checklist

| Document | Created in stage | Updated in stages |
|---|---|---|
| README.md | 0 | Every stage; final in 8 |
| docs/PLAN.md | 0 | When scope changes |
| docs/PITCH.md | 0 | 8, with real numbers |
| docs/DATA.md | 0 | 1, 4, 7 |
| docs/SAFETY.md | 0 | 6 |
| docs/DEVLOG.md | 0 | Every working session |
| docs/ARCHITECTURE.md | 2 | 4, 5, 6 |
| docs/EVAL_REPORT.md | 3 | 4, 5, 8 |
| eval/labels/GUIDE.md | 3 | 3 |
| docs/adr/*.md | 0 | As decisions are made |
| docs/checkpoints/stage-N.md | End of each stage | n/a |
| CHANGELOG.md | 0 | Each tag |

**Checkpoint note template** (`docs/checkpoints/stage-N.md`):

```markdown
# Stage N checkpoint: name

- Date / tag / commit:
- Exit criteria: each item, pass or fail, with a link to evidence
- Key numbers:
- What went wrong and what changed:
- Carried over to next stage:
```

**Development log entry** (`docs/DEVLOG.md`):

```markdown
## 2027-01-05 (2.5 h)
- Did:
- Learned:
- Blocked on:
- Next:
```

---

## 11. Progress tracker

| Stage | Status | Tag | Date | Key result |
|---|---|---|---|---|
| 0 Groundwork | Done | `v0.0-groundwork` | 18 Dec 2026 | Hosting works free on ZeroGPU (5/5 checks); 4 ADRs accepted; CI green |
| 1 Data ingestion | Done | `v0.1-data` | 18 Dec 2026 | 2,453 trials, 48,083 rules, 48 MB; offsets exact; idempotent |
| 2 Fixed RAG | Not started | | | |
| 3 Evaluation | Not started | | | |
| 4 Kaggle job | Not started | | | |
| 5 Reranker and agent | Not started | | | |
| 6 Deployment | Not started | | | |
| 7 Operations | Not started | | | |
| 8 Publish | Not started | | | |
| 9 Widen scope (stretch) | Not started | | | |
