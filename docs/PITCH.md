# TrialCite

### Cited eligibility matching for clinical trials

**Describe a patient. Get the recruiting trials they may qualify for. See exactly which rule each one passes or fails, quoted from the source.**

*By Dhatri Neerja · Open source · Research project · Not medical advice*

---

## The problem

A patient with few treatment options may have a suitable clinical trial nearby and never hear about it.

- ClinicalTrials.gov lists hundreds of thousands of studies. Each has its own eligibility rules, written as free text.
- Doctors rarely have time to read through them.
- Trials, in turn, struggle to recruit.

Existing tools filter on the listed fields: age, sex, condition, location. But the rules that decide eligibility, such as disease stage, earlier treatments and test results, live in the criteria text, which those tools do not read.

## The solution

TrialCite reads the criteria text.

1. **Describe the patient in plain English**, for example: *"58-year-old woman in Chicago with stage 3 breast cancer, already had chemo."*
2. **TrialCite shortlists recruiting trials** using filters (status, age, sex, distance), then hybrid keyword and meaning-based search, then a reranker.
3. **Each eligibility rule is marked *met*, *not met* or *unknown***, with a quote from the trial's own text and a link to the source.
4. **No quote, no verdict.** If the system cannot cite the text, it says *unknown* instead of guessing.

A doctor can check each match in minutes, not hours.

## Who it is for

| User | What they get |
|---|---|
| Doctors | A shortlist they can check quickly, rule by rule |
| Trial coordinators | A faster way to pre-screen candidates |
| Patients and families | A starting point for a conversation with their doctor |

TrialCite speeds up a doctor's check. It does not make decisions.

## What makes it different

Patient-to-trial matching is an active research area. TrialCite does not claim to beat it; it fills the gaps between research code and real tools.

| Existing work | What it does | What TrialCite adds |
|---|---|---|
| TrialGPT (NCBI, *Nature Communications*) | Research framework for LLM-based retrieval, per-criterion matching and ranking | A free, deployed app with a doctor-facing view of source quotes |
| ClinicalTrials.gov MCP servers | Filter trials by age, sex, condition, location | Reads and checks the eligibility text itself |
| Commercial pre-screening connectors | Pre-screen by age, sex, condition | Open source with a published evaluation |

**Five things set it apart:**

1. **Reads the eligibility text.** A one-off GPU job turns criteria text into structured fields, so many rules are checked by fast filters before any live AI call.
2. **Cited or unknown.** Every verdict quotes the source, or the answer is *unknown*.
3. **Measured, with an ablation.** Results are published for a filter-only baseline, a fixed pipeline and an agentic version. The simpler version ships unless the agent finds more correct trials.
4. **Tested on a public benchmark** (TREC Clinical Trials track, also used by TrialGPT) as well as its own test cases, so others can compare.
5. **Built to run free.** Caching, a step cap on the agent and an automatic switch between two AI providers keep a free-tier app reliable.

## How it works

```
 ClinicalTrials.gov ──► Daily refresh ──► GPU extraction (one-off) ──► Trial index
                       (GitHub Actions)        (Kaggle)              (Postgres + pgvector)
                                                                            ▲
 User ──► Website ──► Agent API ──► Filters → Hybrid search → Reranker ─────┘
         (Next.js)   (FastAPI)            │
                         │                ▼
                         ├──► LLM: per-rule verdicts with quotes (Groq, Gemini fallback)
                         └──► Tracing of every step (Langfuse)
```

Background jobs build the index; the live app only reads it, so searches stay fast and free AI quotas are protected.

## Proof it works

Every number below will come from a results file in the repository, tied to a specific code version and data snapshot. They are blank until measured.

| Metric | Filter-only | Fixed pipeline | Agentic |
|---|---|---|---|
| Right trial in shortlist (recall@10) | [X]% | [X]% | [X]% |
| Verdicts matching a human label | n/a | [X]% | [X]% |
| Quotes that support the verdict | n/a | [X]% | [X]% |
| Answers marked *unknown* | n/a | [X]% | [X]% |
| Wrong answers when not *unknown* | n/a | [X]% | [X]% |
| Cost per query | $[X] | $[X] | $[X] |

**Scale:** [X] recruiting trials indexed · [X]-case test set · [X]% fewer live AI calls thanks to GPU extraction.

## Safety

- Fictional patients only. Free AI tiers may use inputs, so no real medical data is ever entered.
- A "not medical advice" notice on every result.
- Benchmark results are not clinical validation, and are never presented as such.

## Technology

All on free tiers: Python, FastAPI, Docker, Hugging Face Spaces, Next.js on Vercel, Postgres with pgvector on Neon, open embedding and reranking models on CPU, Kaggle GPUs for bulk work, Groq with Gemini fallback, Ragas and Langfuse for evaluation and tracing, GitHub Actions for CI and daily refresh.

## Status and roadmap

| Milestone | Status |
|---|---|
| Data and fixed pipeline | Planned |
| Evaluation set and baselines | Planned |
| GPU extraction, reranker, agent | Planned |
| Public deployment | Planned |
| Daily refresh, tests, alerts | Planned |
| Final evaluation report and demo video | Planned |

Full build plan, checkpoints and evidence rules: [PLAN.md](PLAN.md).

**Beyond medicine:** the same architecture works on SEC EDGAR filings for finance use cases.

---

**Links** (added as they go live): Live demo · Repository · Evaluation report · Demo video · Kaggle notebook
