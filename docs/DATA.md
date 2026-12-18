# TrialCite: Data Sources, Terms and Provider Limits

Plan Stage 0 needs these facts written down before any build work starts. Each entry shows the date it was checked and its source. Limits change, so check again before any stage that depends on them, and add a new dated row rather than overwriting the old one.

**Status key:** ✅ checked from an official source · ⚠️ partly checked or unofficial source · ❌ not yet checked (needs you)

**Last full check:** 17 Dec 2026

---

## Summary: what this changes in the plan

| # | Finding | Effect | Action |
|---|---|---|---|
| 1 | **Free Hugging Face accounts can no longer create Docker Spaces** (PRO, $9/month, is required) | The planned "FastAPI in Docker on Hugging Face Spaces" is no longer free | **Blocker for Stage 6.** Choose a host in ADR-0011 (options in [Section 7](#7-hugging-face-spaces-blocker)) |
| 2 | Gemini free tier: Google may use inputs to improve its products, and human reviewers may read them. Apps that serve users in the **EEA, Switzerland or UK** must use paid services | Gemini can't be a free fallback for a public app open to those regions | Geo-limit the fallback, or keep Gemini for offline use only (ADR-0012) |
| 3 | Neon free tier: **1 GB per project** (the report assumed 500 MB), pgvector included | More room than planned. Breast cancer fits easily | Scope stays breast cancer; wider oncology possible with per-trial vectors |
| 4 | ClinicalTrials.gov terms require **stating modifications** and showing the processed date | The app must say how trial text was changed (split into rules, fields extracted) | Stage 6 UI task (added to the plan) |
| 5 | Vercel Hobby is **personal or non-commercial use only** | Fine for an unpaid, non-commercial project | No paid features, ads or charges on the site |
| 6 | Llama 3.1 is gated, and its acceptable-use policy covers medical and health uses | Extra compliance work for no gain | Use Qwen2.5-7B-Instruct (Apache-2.0) for extraction |
| 7 | Langfuse Hobby: 50k units a month; every trace, observation and score counts | Benchmark runs could use up the month's quota | Trace live traffic to the cloud; trace benchmark runs on a sample only, or self-host Langfuse locally |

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
| Production models | `llama-3.1-8b-instant`, `llama-3.3-70b-versatile`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b` | ✅ |
| **Free-plan rate limits** | **Not confirmed.** The public page has separate Free and Developer tabs, and the table that loaded was labelled as Developer base limits. Read the Free numbers from your console | ❌ **You:** console.groq.com → Settings → Limits |
| Data retention | "By default, Groq does not retain customer data for inference requests"; abuse logs are kept up to 30 days; Zero Data Retention available | ✅ |
| Training on inputs | No statement that API inputs are used for training. The Services Agreement and DPA were not read | ⚠️ |
| Notes | Limits apply per organisation; cached tokens don't count towards limits | ✅ |

### Gemini ⚠️

**Sources:** https://aistudio.google.com/docs/rate-limits, /docs/pricing, /docs/terms (terms effective March 23, 2026). The old ai.google.dev URLs redirect here.

| Item | Value | Status |
|---|---|---|
| Free-tier limits for text models (Flash etc.) | **Not listed on the public page**; it says to see the per-project limits in AI Studio | ❌ **You:** aistudio.google.com → rate limits |
| Limit scope | Per project, not per key; daily limits reset at midnight Pacific | ✅ |
| Use of inputs, free tier | "Content used to improve our products"; "human reviewers may read, annotate, and process your API input and output"; "Do not submit sensitive, confidential, or personal information to the Unpaid Services." | ✅ |
| Use of inputs, paid tier | Not used to improve products | ✅ |
| **Region rule** | Apps made available to users in the **EEA, Switzerland or UK must use Paid Services** | ✅ |
| Age | Users of the API must be 18 or older | ✅ |
| Purpose | For developers building for "professional or business purposes, not for consumer use" | ✅ |

**Effect:** Fictional patients only is already a rule; it is now required, not just recommended. For the public demo, either serve the Gemini fallback only outside the EEA, Switzerland and UK (using Vercel's geolocation headers), or drop Gemini from the live path and use a second Groq model as the fallback. Record the choice in ADR-0012.

## 7. Hugging Face Spaces (blocker)

**Sources:** https://huggingface.co/docs/hub/spaces-overview, /docs/hub/spaces-gpus, /docs/hub/spaces-sdks-docker, https://huggingface.co/pricing, https://huggingface.co/pro, the huggingface/skills repository on GitHub.

| Item | Value |
|---|---|
| Free CPU Basic | 2 vCPU, 16 GB RAM, 50 GB disk (**not persistent**) |
| Sleep | Free `cpu-basic` Spaces sleep after 48 h idle; a visit wakes them |
| **Docker Spaces** | "Gradio and Docker Spaces run on compute and require a paid plan to create: PRO for personal accounts…" PRO costs $9/month |
| Free exception | Free personal accounts "can still host up to 2 Gradio Spaces running on ZeroGPU" (the HF skills doc adds: a verified email and an account older than 30 days) |
| Secrets | Set in Space settings; for Docker, build secrets are at `/run/secrets/<NAME>` and runtime secrets are environment variables |

**Options for ADR-0011 (none verified yet):**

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

## 10. Kaggle GPU ❌

Not checked: the quota is only shown in your account. **You:** kaggle.com → Settings, or the notebook editor's accelerator panel. Record the weekly GPU hours here.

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

## Still open (needs you)

| # | Check | Where |
|---|---|---|
| 1 | Groq free-plan limits for the chosen model | console.groq.com → Settings → Limits |
| 2 | Gemini free-tier limits for Flash models | aistudio.google.com → rate limits |
| 3 | Kaggle weekly GPU hours | Kaggle settings |
| 4 | Choose the hosting option (ADR-0011) | Decision |
