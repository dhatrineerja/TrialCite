# TrialCite: Data Sources, Terms and Provider Limits

Plan Stage 0 needs these facts written down before any build work starts. Each entry shows the date it was checked and its source. Limits change, so check again before any stage that depends on them, and add a new dated row rather than overwriting the old one.

**Status key:** ✅ checked from an official source · ⚠️ partly checked or unofficial source · ❌ not yet checked (needs you)

**Last full check:** 17 Dec 2026

---

## Summary: what this changes in the plan

| # | Finding | Effect | Action |
|---|---|---|---|
| 1 | **Free Hugging Face accounts can no longer create Docker Spaces** (PRO, $9/month, is required) | The planned "FastAPI in Docker on Hugging Face Spaces" is no longer free | **Resolved 18 Dec 2026:** ADR-0011 picks a free Gradio Space on ZeroGPU; tested, 5 of 5 checks pass |
| 2 | Gemini free tier: Google may use inputs to improve its products, and human reviewers may read them. Apps that serve users in the **EEA, Switzerland or UK** must use paid services | Gemini can't be a free fallback for a public app open to those regions | Decided in ADR-0012: geo-limited live backup, skipped for those regions |
| 3 | Neon free tier: **1 GB per project** (the report assumed 500 MB), pgvector included | More room than planned. Breast cancer fits easily | Scope stays breast cancer; wider oncology possible with per-trial vectors |
| 4 | ClinicalTrials.gov terms require **stating modifications** and showing the processed date | The app must say how trial text was changed (split into rules, fields extracted) | Stage 6 UI task (added to the plan) |
| 5 | Vercel Hobby is **personal or non-commercial use only** | Fine for an unpaid, non-commercial project | No paid features, ads or charges on the site |
| 6 | Llama 3.1 is gated, and its acceptable-use policy covers medical and health uses | Extra compliance work for no gain | Use Qwen2.5-7B-Instruct (Apache-2.0) for extraction |
| 7 | Langfuse Hobby: 50k units a month; every trace, observation and score counts | Benchmark runs could use up the month's quota | Trace live traffic to the cloud; trace benchmark runs on a sample only, or self-host Langfuse locally |
| 8 | Groq free plan: **100 requests and 200K tokens per day per model** (checked 18 Dec 2026) | About 5 full queries a day per model; benchmark runs don't fit | One call per trial, not per rule; cache everything; rotate models; evaluation on Kaggle or over several days ([Section 6](#6-llm-providers)) |
| 9 | Gemini free tier: Flash models allow only 20 requests a day; Flash Lite 500; **Gemma 4 allows 14.4K a day** but only 16K tokens a minute (checked 18 Dec 2026) | Gemma 4 through the Gemini API is the only free quota large enough for benchmark runs | Gemma 4 for offline evaluation; Flash Lite as a live backup after Groq, never for EEA, Swiss, UK or unknown-country visitors (ADR-0012) |
| 10 | Kaggle: 30 GPU hours and 20 TPU hours (checked 18 Dec 2026; reset period not shown) | Enough for Stage 4 extraction and for building the benchmark index | Build the `bench_2021` index on Kaggle (ADR-0010 option A) |

---

## 1. ClinicalTrials.gov: terms ✅

**Source:** https://clinicaltrials.gov/about-site/terms-conditions. The wording was copied by the owner from the live page on 17 Dec 2026. **Last updated on January 31, 2023.**

Key clauses (verbatim):

> Downloading ClinicalTrials.gov data indicates your acceptance of the following Terms and Conditions. These Terms and Conditions apply to all data obtained from ClinicalTrials.gov, independent of format and method of acquisition.

> In any publication or distribution of these data, you should:
> - Attribute the source of the data as ClinicalTrials.gov
> - Update the data such that they are current at all times
> - Clearly display the date the data were processed by ClinicalTrials.gov
> - State any modifications made to the content of the data, along with a complete description of the modifications

> You shall not assert any proprietary rights to any portion of the database, or represent the database or any part thereof to anyone as other than a United States Government database.

> You shall not use any email addresses extracted from our database for marketing or other promotional purposes.

> The ClinicalTrials.gov data carry an international copyright outside the United States and its Territories or Possessions. Some ClinicalTrials.gov data may be subject to the copyright of third parties; you should consult these entities for any additional terms of use.

> These terms and conditions are in effect as long as the user retains any of the data obtained from ClinicalTrials.gov.

The terms also state that no warranty is given and no liability is accepted.

**How TrialCite complies**

| Requirement | Implementation |
|---|---|
| Name ClinicalTrials.gov as the source | Footer, every trial card, README |
| Keep the data current | Daily refresh (Stage 7); trials that are no longer recruiting are removed or marked |
| Show the processed date | Each trial card shows its last-update date from ClinicalTrials.gov and the date TrialCite last synced it |
| State modifications | A "How this data was processed" page explains criteria splitting, structured field extraction and AI-generated verdicts. Each trial links to the unmodified record on ClinicalTrials.gov |
| No proprietary claims | README and site: "Trial data is from ClinicalTrials.gov, a U.S. Government database" |
| Contact emails | Never stored in our index and never displayed. Location contacts are dropped during ingestion |
| Benchmark snapshot (2021) | Used offline only; never published or shown in the app (see Section 3) |

## 2. ClinicalTrials.gov: API v2 ✅ / ⚠️

| Item | Value | Status | Source |
|---|---|---|---|
| API version | 2.0.5 | ✅ | `GET /api/v2/version`, 17 Dec 2026 |
| Data timestamp | 2026-12-16T10:00:05 (the data is refreshed daily) | ✅ | Same call |
| API key | Not needed (all test calls worked without one) | ✅ | Tested |
| Max page size | 1,000 ("It will be coerced down to 1,000, if greater than that.") | ✅ | OpenAPI spec, https://clinicaltrials.gov/api/oas/v2 |
| Pagination | `nextPageToken` / `pageToken` | ✅ | Tested |
| Rate limit | **No official figure found** (not in the OpenAPI spec). Third-party docs say about 50 requests per minute per IP | ⚠️ | Unofficial |
| Policy | Pause about 2 s between requests, retry with backoff on HTTP 429, and fetch only changed trials in the daily refresh | n/a | Our choice |

## 3. Scope and storage test

A live pull of **recruiting breast cancer trials** (`query.cond=breast cancer`, `filter.overallStatus=RECRUITING`) on 17 Dec 2026:

| Measure | Value |
|---|---|
| Trials | **2,454** (3 pages of up to 1,000) |
| Eligibility text | Mean 2,574 bytes; median 1,541; max 20,087; **6.3 MB in total** |
| Selected fields as JSON (title, summary, conditions, phase, eligibility, locations) | 12.1 MB in total |
| Rules (bullet lines in the criteria) | Mean 19 per trial, median 15; **about 46,700 in total** |
| Trial sites | 30,011 |

For comparison, the same query counts other recruiting trials: lung cancer 2,335; "cancer" 18,919.

Recounted 18 Dec 2026: breast cancer 2,453; "cancer" 18,927; diabetes 1,972; heart failure 1,010; Alzheimer's 605; **everything recruiting 65,331**. The widening path built on these counts is in [ADR-0001](adr/0001-disease-area-and-scope.md#widening-path-owner-widening-is-a-real-goal-18-dec-2026).

**Storage estimate on Neon (1 GB per project).** These are estimates; measure the real size in Stage 1.

| Item | Breast cancer | All "cancer" (×7.7) |
|---|---|---|
| Trial text and fields | ~15-25 MB | ~120-200 MB |
| Full-text search index | ~20-30 MB | ~150-250 MB |
| Embeddings, one per rule (384-dim float32, ~1.5 KB each) plus HNSW index | ~70 MB + ~70-140 MB | ~550 MB + ~550 MB-1.1 GB ❌ does not fit |
| Embeddings, one per trial chunk (~5 per trial) | ~18 MB + index | ~140 MB + index |
| **Total** | **~200-300 MB ✅** | Fits only with per-trial vectors or `halfvec` |

**Decision (proposed for ADR-0001):** Start with **breast cancer** (2,454 trials). Widen to all oncology later only with per-trial vectors or `halfvec`. Note: `query.cond` also matches trials that cover several tumour types alongside breast cancer, which is fine.

## 4. TREC Clinical Trials benchmark ✅

Full details are in [PLAN.md, Stage 3b](PLAN.md#benchmark-facts-checked-17-dec-2026).

| Item | Value |
|---|---|
| Corpus | ClinicalTrials.gov snapshot, April 27, 2021; 375,580 trials (ir_datasets; the overview paper says 375,581) |
| 2021 | 75 topics; 35,832 judgements |
| 2022 | 50 topics; 35,394 judgements |
| Licence (topics, judgements) | NIST: free to use, change and share; name NIST as the source; note changes |
| `qrels2021.txt` SHA-256 | `ba7a2cddc90285e75cd76adcd483394a6c9bacf7017113222058ba6537e6d8ac` |
| `qrels2022.txt` SHA-256 | `e569a531489e03f7b1fab03fe169c8ea66f4a59e8180fa9858b1a6e4bdcb0c5c` |
| Use | Offline evaluation only; corpus never committed or published |

## 5. Neon (Postgres + pgvector) ✅

**Sources:** https://neon.com/pricing (updated 2026-12-14), https://neon.com/docs/introduction/plans (updated 2026-12-16), https://neon.com/docs/extensions/pgvector (updated 2026-11-29).

| Item | Free plan |
|---|---|
| Price | $0; permanent, no card needed |
| Storage | **1 GB per project**, 20 GB per account; writes fail past the cap |
| Compute | 100 CU-hours per project per month, autoscaling up to 2 CU (8 GB RAM); compute is suspended until next month if used up |
| Scale to zero | After 5 minutes idle; **cannot be disabled** (expect a short cold start) |
| Network transfer | 5 GB per project per month; past it, compute is suspended (HTTP 402) |
| Projects | 100 |
| pgvector | "available on every Neon plan with no add-on"; HNSW up to 2,000 dims (`vector`) or 4,000 (`halfvec`) |
| Inactivity | Free projects are not paused for inactivity |

## 6. LLM providers

### Groq ⚠️

**Sources:** https://console.groq.com/docs/rate-limits, /docs/models, /docs/your-data, https://groq.com/privacy-policy (effective Nov 12, 2025).

| Item | Value | Status |
|---|---|---|
| Production models | `llama-3.1-8b-instant`, `llama-3.3-70b-versatile`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b` (the two Llama models are enterprise-only; see below) | ✅ |
| **Free-plan rate limits** | See the table below (read by the owner from console.groq.com → Settings → Limits, 18 Dec 2026) | ✅ |
| Data retention | "By default, Groq does not retain customer data for inference requests"; abuse logs are kept up to 30 days; Zero Data Retention available | ✅ |
| Training on inputs | No statement that API inputs are used for training. The Services Agreement and DPA were not read | ⚠️ |
| Notes | Limits apply per organisation; cached tokens don't count towards limits | ✅ |

**Free-plan limits (owner's console, 18 Dec 2026)**

| Model | Requests / min | Requests / day | Tokens / min | Tokens / day |
|---|---|---|---|---|
| `openai/gpt-oss-120b` | 10 | 100 | 8K | 200K |
| `openai/gpt-oss-20b` | 10 | 100 | 8K | 200K |
| `qwen/qwen3.8-27b` | 10 | 100 | 8K | 200K |
| `openai/gpt-oss-safeguard-20b` | 3 | 100 | 2K | 200K |
| `allam-2-7b` | 10 | 100 | 6K | 500K |
| `meta-llama/llama-prompt-guard-2-22m` | 10 | 100 | 15K | 500K |
| `meta-llama/llama-prompt-guard-2-86m` | 10 | 100 | 15K | 500K |

`llama-3.1-8b-instant` and `llama-3.3-70b-versatile` are **enterprise-only**, not on the free plan (owner's console, 18 Dec 2026). The `llama-prompt-guard` rows above are prompt-safety classifiers, not chat models.

**Effect: this is the tightest limit in the project.** 100 requests and 200K tokens a day per model is far below what one-call-per-rule needs (top 10 trials × ~19 rules ≈ 190 calls per query). Plan for:

- **One LLM call per trial**, checking all its rules at once: about 10 calls and roughly 30-40K tokens per query, so only **about 5 full queries a day per model** at 200K tokens.
- Stage 4's structured fields must remove as many rules from the live LLM path as possible (goal G1 now matters for capacity, not only quality).
- **Benchmark runs can't use Groq's free plan at scale** (125 topics × 10 trials ≈ 1,250 calls). Cache every call, run the benchmark over several days, or run an open model on Kaggle for evaluation.
- Spreading load across models with separate quotas (for example gpt-oss-120b, then gpt-oss-20b, then qwen3.8-27b) multiplies daily capacity; this feeds ADR-0012.
- The live demo needs the response cache and the sample queries on the home page.

### Gemini ⚠️

**Sources:** https://aistudio.google.com/docs/rate-limits, /docs/pricing, /docs/terms (terms effective March 23, 2026). The old ai.google.dev URLs redirect here.

| Item | Value | Status |
|---|---|---|
| Free-tier limits for text models (Flash etc.) | See the table below (read by the owner from AI Studio → rate limits, 18 Dec 2026) | ✅ |
| Limit scope | Per project, not per key; daily limits reset at midnight Pacific | ✅ |
| Use of inputs, free tier | "Content used to improve our products"; "human reviewers may read, annotate, and process your API input and output"; "Do not submit sensitive, confidential, or personal information to the Unpaid Services." | ✅ |
| Use of inputs, paid tier | Not used to improve products | ✅ |
| **Region rule** | Apps made available to users in the **EEA, Switzerland or UK must use Paid Services** | ✅ |
| Age | Users of the API must be 18 or older | ✅ |
| Purpose | For developers building for "professional or business purposes, not for consumer use" | ✅ |

**Free-tier limits, text and embedding models (owner's AI Studio, 18 Dec 2026)**

| Model | Category | Requests / min | Tokens / min | Requests / day |
|---|---|---|---|---|
| Gemma 4 31B | Other models | 30 | 16K | **14.4K** |
| Gemma 4 26B | Other models | 30 | 16K | **14.4K** |
| Gemini 3.5 Flash Lite | Text-out | 15 | 250K | 500 |
| Gemini 3.1 Flash Lite | Text-out | 15 | 250K | 500 |
| Gemini 2.5 Flash Lite | Text-out | 10 | 250K | 20 |
| Gemini 4 Hydrogen | Text-out | 5 | 250K | 20 |
| Gemini 3.8 Flash | Text-out | 5 | 250K | 20 |
| Gemini 3.6 Flash | Text-out | 5 | 250K | 20 |
| Gemini 3 Flash | Text-out | 5 | 250K | 20 |
| Gemini Embedding 1 / 2 | Other models | 100 | 30K | 1K |
| Gemini 4 Neon, Gemini 4 Carbon, Gemini 3.1 Pro, Gemini 2 Flash, Gemini 2 Flash Lite | Text-out | 0 (not on the free tier) | 0 | 0 |

No daily token limit is shown. Audio, image, live and agent models are left out because TrialCite doesn't use them.

**Effect on capacity:**

- The Flash models (20 requests a day) are too small to matter. The **Flash Lite models (500 a day)** are 5× Groq's daily request limit.
- **Gemma 4 (14.4K requests a day)** is the only free quota big enough for benchmark runs. Its 16K tokens a minute is the bottleneck: at about 4K tokens per trial check that is about 4 calls a minute, so a 1,250-call benchmark run takes about 5-6 hours. That's slow but workable offline with caching.
- Gemma's open-weight licence (Gemma Terms of Use) is **not checked yet**. Through the API, the Gemini API terms above apply; check the Gemma terms before running Gemma on Kaggle.

**Effect:** Fictional patients only is already a rule; it is now required, not just recommended. For the public demo, either serve the Gemini fallback only outside the EEA, Switzerland and UK (using Vercel's geolocation headers), or drop Gemini from the live path and use a second Groq model as the fallback. Record the choice in ADR-0012.

## 7. Hugging Face Spaces (blocker, resolved by ADR-0011)

**Sources:** https://huggingface.co/docs/hub/spaces-overview, /docs/hub/spaces-gpus, /docs/hub/spaces-sdks-docker, https://huggingface.co/pricing, https://huggingface.co/pro, the huggingface/skills repository on GitHub.

| Item | Value |
|---|---|
| Free CPU Basic | 2 vCPU, 16 GB RAM, 50 GB disk (**not persistent**) |
| Sleep | Free `cpu-basic` Spaces sleep after 48 h idle; a visit wakes them |
| **Docker Spaces** | "Gradio and Docker Spaces run on compute and require a paid plan to create: PRO for personal accounts…" PRO costs $9/month |
| Free exception | Free personal accounts "can still host up to 2 Gradio Spaces running on ZeroGPU" (the HF skills doc adds: a verified email and an account older than 30 days) |
| Secrets | Set in Space settings; for Docker, build secrets are at `/run/secrets/<NAME>` and runtime secrets are environment variables |

**Result (18 Dec 2026):** option 2 was tested on a free account and works: 5 of 5 checks, custom FastAPI routes included ([spikes/zerogpu-hosting/RESULTS.md](../spikes/zerogpu-hosting/RESULTS.md)). Chosen in [ADR-0011](adr/0011-api-host.md).

**Options for ADR-0011 (as considered):**

1. **HF PRO ($9/month).** The original design works unchanged, but "fully free" no longer holds. Say so honestly in the README and pitch.
2. **A Gradio Space on ZeroGPU (free).** Wrap the API in a Gradio app; Gradio is built on FastAPI and exposes an API. This needs a spike: confirm that ZeroGPU Spaces accept CPU-only apps and custom routes.
3. **Another free container host.** Candidates such as Google Cloud Run or Render have not been checked; free-tier RAM may be too small for the reranker.
4. **Split the work.** Do retrieval in Postgres (keyword search and pgvector) and embed queries on a lightweight host. Drop the cross-encoder reranker unless the ablation shows it is worth paying for.

## 8. Vercel Hobby ✅

**Sources:** https://vercel.com/docs/plans/hobby (updated 2026-11-12), /docs/limits (2026-09-16), /docs/limits/fair-use-guidelines (2026-11-12), Terms of Service (https://vercel.com/legal/terms; last updated June 1, 2026, per forum quotes of Section 4).

| Item | Value |
|---|---|
| **Use** | "Hobby plan use is limited to personal or non-commercial use." Commercial use needs Pro or Enterprise |
| Functions | Up to 300 s duration, 2 GB and 1 vCPU; 1,000,000 invocations, 4 active CPU-hours, 360 GB-hours a month |
| Bandwidth | 100 GB Fast Data Transfer; 10 GB Fast Origin Transfer; 1,000,000 CDN requests a month |
| Other | 100 deployments a day; 1 h of runtime logs; 45 min build limit |
| Overage | Vercel can pause a Hobby team that goes over; typically for up to 30 days |

**Effect:** Fine for an unpaid, non-commercial project. Don't add ads, payments or client work to this deployment.

## 9. Langfuse Hobby ✅

**Source:** https://langfuse.com/pricing (no date on page).

| Item | Value |
|---|---|
| Included | 50k units a month; "Each trace, observation, score, and facet result counts as one unit." |
| Data access | 30 days |
| Users | 2 |
| Rate limits | Ingestion 1,000 requests a minute; general API 30 a minute |

**Budget:** At roughly 15-25 units per agentic query, 50k units is about 2,000-3,000 live queries a month. A full benchmark run (125 topics × 10 trials × ~19 rules) would use most of the month. Send benchmark traces to a local self-hosted Langfuse, or sample them.

## 10. Kaggle GPU ✅

**Source:** the owner's Kaggle account → Settings → Quotas, read 18 Dec 2026.

| Quota | Limit | Used on 18 Dec 2026 |
|---|---|---|
| Kaggle GPU | **30 hours** | 0 |
| Kaggle TPU | 20 hours | 0 |
| Private datasets | 214.75 GB | 63.37 MB |
| Private models | 214.75 GB | 0 |
| Daily AI Models | $10.00 | $0.00 |
| Monthly AI Models | $100.00 | $0.00 |

The screen doesn't say how often the GPU and TPU hours reset. Kaggle has described them as weekly; confirm with the (i) tooltip next to each quota.

**Effect:**

- **Stage 4 fits easily.** Embedding 2,454 trials and running Qwen2.5-7B over about 46,700 rules (batched per trial) should take a few GPU hours, not 30. Measure it in Stage 4.
- **The benchmark index can be built here.** Embedding the 375k-trial 2021 snapshot on a GPU is a one-off job, well within one week's hours. The 1.7 GB corpus fits easily in private datasets.
- **An open model on Kaggle is another way to run the benchmark,** without any API's daily request limit (see ADR-0012).
- **"AI Models" credits ($10 a day, $100 a month): not checked.** It isn't clear which models they cover, whether they can be called from outside a notebook, or what the terms say about inputs. If they cover hosted LLM calls, they could pay for evaluation runs. Read Kaggle's documentation before relying on them.

## 11. Model licences ✅

**Source:** Hugging Face model cards, read 17 Dec 2026; fastembed supported-models list.

| Role | Model | Licence | Size / dims | fastembed | Verdict |
|---|---|---|---|---|---|
| Embedding (live + index) | `BAAI/bge-small-en-v1.5` | MIT ("can be used for commercial purposes free of charge") | 33.4M; 384-d; 512 tokens | Yes | **Default choice** |
| Embedding | `sentence-transformers/all-MiniLM-L6-v2` | Apache-2.0 | 22.7M; 384-d; 256 tokens | Yes | Smaller fallback |
| Embedding | `nomic-ai/nomic-embed-text-v1.5` | Apache-2.0 | 0.1B; 768-d (Matryoshka down to 64); 8,192 tokens | Yes | Long inputs; needs `trust_remote_code` |
| Embedding (biomedical) | `ncbi/MedCPT-Query-Encoder` + `ncbi/MedCPT-Article-Encoder` | Public domain | 0.1B each; 768-d | No (use transformers/ONNX) | **Ablation candidate** |
| Reranker | `BAAI/bge-reranker-base` | MIT | 0.3B (~1 GB) | Yes | Quality option; heavy for a small host |
| Reranker | `cross-encoder/ms-marco-MiniLM-L6-v2` (fastembed: `Xenova/ms-marco-MiniLM-L-6-v2`) | Apache-2.0 | 22.7M (~80 MB) | Yes (Xenova port) | **Default for a small host** |
| Reranker (biomedical) | `ncbi/MedCPT-Cross-Encoder` | Public domain | n/a | No | Ablation candidate |
| Extraction LLM (Kaggle) | `Qwen/Qwen2.5-7B-Instruct` | Apache-2.0 | 7.6B; 128k context | n/a | **Default choice** |
| Extraction LLM | `mistralai/Mistral-7B-Instruct-v0.3` | Apache-2.0 | 7B | n/a | Alternative |
| Extraction LLM | `meta-llama/Llama-3.1-8B-Instruct` | Llama 3.1 Community License; gated; "Built with Llama" required; acceptable-use policy covers health uses | 8B | n/a | **Avoid** |

The MedCPT model cards add: outputs are "not intended for direct diagnostic use or medical decision-making without review and oversight by a clinical professional", which matches our safety notice.

## 12. Prior work ✅

| Item | Value |
|---|---|
| TrialGPT (github.com/ncbi-nlp/TrialGPT) | NCBI public domain notice ("United States Government Work"); free to use; cite Jin et al., *Matching Patients to Clinical Trials with Large Language Models* |
| Note | Its pipeline needs OpenAI or Azure OpenAI keys. To compare, use its published numbers on the same TREC split and cite them; don't rerun it |

---

## 13. Live index: Stage 1 snapshot ✅

**Source:** ClinicalTrials.gov API v2, `query.cond=breast cancer`, `filter.overallStatus=RECRUITING`. Loaded 18 Dec 2026; ClinicalTrials.gov data timestamp `2026-12-17T10:00:07`. Database: Neon free plan, Postgres 17.12, AWS US East 1. Reports: [run 1](ingest/2026-12-18-breast-cancer-run1.json), [run 2](ingest/2026-12-18-breast-cancer-run2.json).

| Measure | Value |
|---|---|
| Trials | 2,453 |
| Rules | 48,083 (19.6 per trial): 24,962 inclusion, 22,544 exclusion, 577 unspecified (1.2%) |
| Trial sites | 30,054 (contact details dropped) |
| Trials with no rules | 0 |
| Rules whose offsets don't match the stored text | 0 |
| Load time | 67 s for a first load from the owner's machine to US East (batches of 200 trials) |
| Re-run | 40 s; all 2,453 unchanged, nothing rewritten, none missing (idempotent) |

**Storage (measured after run 1):**

| Part | Size | Per trial |
|---|---|---|
| `rules` table (text, `tsvector` column, GIN and other indexes) | 33.9 MB | 13.8 KB |
| `trials` table (incl. full criteria text) | 7.9 MB | 3.2 KB |
| `locations` table | 5.9 MB | 2.4 KB |
| `trial_areas`, `ingest_runs` | 0.4 MB | 0.2 KB |
| **All tables** | **48.1 MB** | **19.6 KB** |
| Whole database (incl. system catalogs) | 56.4 MB | |
| *of which:* raw text | 12.7 MB | 5.2 KB |
| *of which:* keyword search (`tsvector` columns 9.1 MB + GIN indexes 7.2 MB) | 16.4 MB | 6.7 KB |
| Vectors | **not yet stored** (Stage 2). Estimate: one 384-dim float32 per rule ≈ 30 KB per trial, plus an HNSW index | ≈ 60-90 KB |

The tables grow by a few MB on each re-run (51.0 MB after run 2), because Postgres keeps old row versions until autovacuum reclaims them.

**Projected sizes for ADR-0001's widening levels** (text and keyword index measured per trial; vectors estimated):

| Scope | Trials | Text + keyword | With one vector per rule | Fits Neon's free 1 GB? |
|---|---|---|---|---|
| Breast cancer (level 1) | 2,453 | 48 MB | ~200-270 MB | Yes |
| All cancer (level 2) | 18,927 | ~370 MB | ~1.5-2.1 GB | Only **without** per-rule vectors: per-trial vectors or `halfvec` needed, as ADR-0001 expected |
| Everything recruiting (level 4) | 65,331 | ~1.3 GB | ~5-7 GB | No, even without vectors: split across projects or a paid database |

**Not stored, by design:** contact names, emails and phone numbers (`centralContacts`, `overallOfficials`, each site's `contacts`). Checked after loading: no eligibility text contains an email address; 13 site names contain "@", all meaning "at" (for example "DFCI @ Foxborough").

**Text kept exactly as published.** Eligibility text includes markdown escapes (`\>`, `\<`) and repeatedly encoded HTML entities (`&amp;amp;gt;`). Rules keep the exact text so quotes can be checked against offsets; Stage 2 adds a cleaned form for display and matching.

## 14. Live index: Stage 2 embeddings ✅

**Measured 18 Dec 2026** ([report](ingest/2026-12-18-breast-cancer-embeddings.json)). Model `BAAI/bge-small-en-v1.5` (384 dimensions, MIT licence) through fastembed on CPU. Chunks hold a trial's title, conditions and inclusion rules (never exclusion rules), up to ~1,200 characters each and 6 per trial ([ADR-0003](adr/0003-embedding-model-and-granularity.md)).

| Measure | Value |
|---|---|
| Chunks | 4,051 for 2,453 trials (1.65 per trial) |
| `trial_chunks` table | 11.2 MB (4.6 KB per trial): vectors 6.2 MB, text 3.4 MB |
| Index | none: exact search over the filtered trials |
| Build time | 811 s from the owner's machine (~0.33 s per trial); re-runs embed only changed trials |

This replaces Section 13's estimate (~30 KB per trial for one vector per rule, plus an index).

**Projected sizes with the measured vectors:**

| Scope | Trials | Text + keyword | Vectors | Total | Fits Neon's free 1 GB? |
|---|---|---|---|---|---|
| Breast cancer (level 1) | 2,453 | 48 MB | 11 MB | ~60 MB | Yes |
| All cancer (level 2) | 18,927 | ~370 MB | ~87 MB | ~460 MB | Yes |
| Everything recruiting (level 4) | 65,331 | ~1.3 GB | ~300 MB | ~1.6 GB | No: split across projects or a paid database |

**Rule structure that matters for matching:** 14,013 of 48,083 rules (29%), in 922 trials, are nested under another rule or belong to a cohort (a label heading, or an inline "label:" prefix repeated across rules). Such rules are often alternatives, so the matcher never marks a trial as a conflict from them alone ([ADR-0005](adr/0005-citation-check.md)).

## 15. Benchmark index (TREC 2021 snapshot) ✅ loaded, embedding

**Built 18 Dec 2026** ([report](ingest/bench-2021-build.json)) per [ADR-0010](adr/0010-benchmark-index.md) option A. Local Docker Postgres 17.12 with pgvector 1.0.0 (`pgvector/pgvector:pg17`, database `bench_2021`), never the live Neon database. Same parser (`eval/benchmark/snapshot.py` maps the 2021 XML onto the Stage 1 trial record), the same rule splitter and the same embedding model as the live index. Offline evaluation only; the snapshot is never shown in the app.

| Measure | Value |
|---|---|
| Snapshot | ClinicalTrials.gov, 27 April 2021, `public.xsd` XML, from trec-cds.org |
| Trials loaded | **375,580** (expected 375,580 per ir_datasets, 375,581 per the 2022 overview): matches |
| Parse failures | 0; 932 trials have no eligibility text |
| Rules | 4,960,463 |
| Judged trials missing from the index | 0 of 26,162 (2021) and 0 of 26,585 (2022) |
| Database size before embedding | 3.29 GB |
| Load time | 1,555 s from the owner's machine |
| Not stored | site contacts (names, emails, phones); sites themselves are not read, as topics have no location |

**Files and checksums** (downloaded 18 Dec 2026, `data/bench/manifest.json`; not committed):

| File | Bytes | SHA-256 |
|---|---|---|
| `ClinicalTrials.2021-04-27.part1.zip` | 382,792,518 | `4caa9579290adaa974efae6f5be170c8964c0fb5d110c1bdb935b331d0bf3ec2` |
| `ClinicalTrials.2021-04-27.part2.zip` | 378,478,271 | `6f4800b0c9e57af5bcef039c2d0661b2c5e844bb5025f959d7a940c03c2d902d` |
| `ClinicalTrials.2021-04-27.part3.zip` | 375,998,752 | `1190a5bd629d011dc7011b42b92f94cb7ec0ec21522bafb7701aaee826a42fce` |
| `ClinicalTrials.2021-04-27.part4.zip` | 360,825,058 | `d10ecad6993dea01e9f581e0104cdff6cd8120d0bc851de87d088cf799a7dd98` |
| `ClinicalTrials.2021-04-27.part5.zip` | 296,625,845 | `17c773184de8fea9cfcac5cd0cca45c816f4c4ac7568d35d7b0873f63bfc1602` |
| `topics2021.xml` | 64,618 | `94bda921ce7c40a0353f251abb2ea938c77331759a9f83a36abd145ab5840aca` |
| `topics2022.xml` | 32,423 | `c5d37709ba14f6cb341b0bea35a7f43bd1cf93647f939659667975229a7abe91` |
| `qrels2021.txt` | 676,496 | `ba7a2cddc90285e75cd76adcd483394a6c9bacf7017113222058ba6537e6d8ac` |
| `qrels2022.txt` | 666,030 | `e569a531489e03f7b1fab03fe169c8ea66f4a59e8180fa9858b1a6e4bdcb0c5c` |

**Licences:** topics and judgements are NIST works (nist.gov/open/license): name NIST as the source and note changes. Trial text is ClinicalTrials.gov data (Section 1); the snapshot is not redistributed because it can't be kept current. Cite the TREC 2021 and 2022 Clinical Trials overviews (Roberts et al.).

**Search cost at this size:** with no recruiting filter, every query considers all 375,580 trials. Keyword search with a short parsed query takes ~12 s; with a whole topic as the query (~77 OR terms) it takes ~265 s, almost all of it ranking ~5M rules. Fine for an overnight benchmark run, but too slow for a live index of this size.

## Still open (needs you)

Groq, Gemini and Kaggle limits were all recorded on 18 Dec 2026 (Sections 6 and 10).

| # | Check | Blocks Stage 0? | Needed by | Where |
|---|---|---|---|---|
| 1 | Hugging Face terms for CPU-only apps on ZeroGPU; idle time before sleep; several users at once | No | Stage 6, before going live (ADR-0011) | huggingface.co/terms-of-service; load test |
| 2 | Gemma Terms of Use. Only matters if Gemma is downloaded and run on Kaggle; through the Gemini API, the Gemini terms apply | No | Stage 3, if that route is chosen | ai.google.dev/gemma/terms |
| 3 | Kaggle GPU reset period (weekly?) | No | Stage 4, only if a job needs most of the 30 h | Kaggle → Settings → Quotas, (i) tooltip |
| 4 | What Kaggle's "AI Models" credits cover, and their terms | No | Stage 3, if Gemma is too slow or not good enough | Kaggle → Settings → Quotas, (i) tooltip; Kaggle docs |
