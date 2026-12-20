# TrialCite architecture

How TrialCite is put together: the parts of the system, the RAG pipeline step by step, where generative AI is used, the planned agent, and what a user goes through.

TrialCite finds recruiting clinical trials for a (fictional) patient description. It checks every eligibility rule of each trial it finds, and every verdict it shows quotes the rule and the patient text. It is a research project, not medical advice ([SAFETY.md](SAFETY.md)).

**Status, 20 Dec 2026.** Stages 0 to 2 are built, and Stage 3 (evaluation) is in progress. The diagrams below show built parts with solid borders and planned parts with dashed borders. The stage that will add each planned part is given next to it ([PLAN.md](PLAN.md)).

| Part | Status | Where |
|---|---|---|
| Ingest from ClinicalTrials.gov | Built (Stage 1) | `ingest/`, `db/` |
| Chunking and embeddings | Built (Stage 2) | `retrieval/chunks.py`, `retrieval/embed.py`, `retrieval/index.py` |
| Fixed RAG pipeline | Built (Stage 2) | `matcher/pipeline.py` |
| Citation check | Built (Stage 2) | `matcher/cite.py` |
| LLM fallback chain | Built (Stage 2) | `matcher/llm.py` |
| Evaluation: own set and TREC benchmark | In progress (Stage 3) | `eval/` |
| Rule extraction on a free GPU (Kaggle) | Planned (Stage 4) | `extract/`, `notebooks/` |
| Reranker and agent | Planned (Stage 5) | `retrieval/`, `agent/` |
| API and website | Planned (Stage 6) | `api/`, `web/` |
| Daily refresh and monitoring | Planned (Stage 7) | `.github/workflows/` |

---

## 1. System architecture

```mermaid
flowchart LR
    subgraph sources["Public sources"]
        CTG["ClinicalTrials.gov API v2"]
        TREC["TREC Clinical Trials<br/>2021 and 2022 (NIST)"]
    end

    subgraph offline["Offline jobs (laptop, GitHub Actions)"]
        ING["Ingest<br/>fetch, parse, clean,<br/>split rules"]
        IDX["Index<br/>chunk and embed<br/>(bge-small, CPU)"]
        BENCH["Benchmark build<br/>same parser and model"]
        KAG["Rule extraction<br/>Kaggle GPU (Stage 4)"]:::planned
        REF["Daily refresh<br/>(Stage 7)"]:::planned
    end

    subgraph storage["Storage"]
        LIVE[("Live index<br/>Neon Postgres + pgvector<br/>2,453 breast cancer trials")]
        BDB[("Benchmark index<br/>local Docker Postgres<br/>375,580 trials")]
        CACHE[("LLM answer cache<br/>SQLite")]
    end

    subgraph core["Query pipeline (Python)"]
        PIPE["Fixed RAG pipeline<br/>matcher/pipeline.py"]
        AGENT["Agent loop<br/>step cap (Stage 5)"]:::planned
        RR["Reranker<br/>(Stage 5)"]:::planned
    end

    subgraph llm["LLM providers (ADR-0012)"]
        GROQ["Groq<br/>gpt-oss-120b, gpt-oss-20b,<br/>qwen3.8-27b"]
        GEM["Google Gemini API<br/>Flash Lite (live)<br/>Gemma 4 (offline eval)"]
    end

    subgraph front["Front end"]
        CLI["Command line<br/>python -m matcher"]
        API["FastAPI in a Gradio Space<br/>(Stage 6, ADR-0011)"]:::planned
        WEB["Next.js site on Vercel<br/>(Stage 6)"]:::planned
    end

    EVAL["Evaluation<br/>eval/ (Stage 3)"]
    LF["Langfuse traces<br/>(Stage 5)"]:::planned

    CTG --> ING --> LIVE
    LIVE --> IDX --> LIVE
    TREC --> BENCH --> BDB
    REF -.-> ING
    KAG -.-> LIVE

    CLI --> PIPE
    WEB -.-> API -.-> PIPE
    API -.-> AGENT
    PIPE --> LIVE
    AGENT -.-> PIPE
    AGENT -.-> RR
    PIPE --> GROQ
    PIPE --> GEM
    PIPE <--> CACHE
    AGENT -.-> LF

    EVAL --> PIPE
    EVAL --> BDB

    classDef planned stroke-dasharray: 5 5,fill:#f6f6f6,color:#555
```

**Main design choices.** Each is recorded in an ADR.

- **One disease area first.** v1 covers recruiting breast cancer trials, small enough for Neon's free 1 GB. The design does not tie anything to breast cancer: the area is a parameter (`--area`), and widening to more areas is Stage 9 ([ADR-0001](adr/0001-disease-area-and-scope.md)).
- **Postgres does both searches.** Keyword search (full text) and vector search (pgvector) run in the same database, so there is no separate vector store to keep in step ([ADR-0004](adr/0004-hybrid-search-and-fusion.md)).
- **Small CPU embedding model.** bge-small-en-v1.5 (384 dimensions) runs on the same CPU at query time as at index time, so query and index vectors always come from the same model ([ADR-0003](adr/0003-embedding-model-and-granularity.md)).
- **Free LLMs behind one interface, with fallback.** The order of models is configuration, and the system moves to the next model on a limit or an error ([ADR-0012](adr/0012-llm-fallback-policy.md)).
- **A separate benchmark index.** The TREC benchmark uses the 2021 trial snapshot in its own database, so benchmark and live data never mix ([ADR-0010](adr/0010-benchmark-index.md)).

---

## 2. The RAG pipeline, step by step

The built pipeline is **fixed**: the same steps run in the same order for every query. RAG here means: **retrieve** the trials and their rules from the index, then **generate** a verdict for each rule with an LLM, grounded in (and quoting) the retrieved text.

### 2.1 Indexing (offline, before any query)

```mermaid
flowchart LR
    A["ClinicalTrials.gov<br/>recruiting trials<br/>for the area"] --> B["Parse<br/>ingest/parse.py<br/>ages, sex, sites,<br/>phases, status"]
    B --> C["Clean<br/>ingest/clean.py"]
    C --> D["Split eligibility text<br/>into numbered rules<br/>ingest/criteria.py<br/>(keeps character offsets)"]
    D --> E[("trials, sites, rules<br/>in Postgres")]
    E --> F["Chunk<br/>retrieval/chunks.py<br/>title + conditions header,<br/>inclusion rules only,<br/>at most 6 chunks of 1,200 chars"]
    F --> G["Embed<br/>bge-small-en-v1.5<br/>384 dims, CPU"]
    G --> H[("chunk vectors<br/>pgvector")]
```

| Step | What it does | Why |
|---|---|---|
| Fetch | Downloads recruiting trials for one area from ClinicalTrials.gov API v2 | Live, public data; the data timestamp is recorded |
| Parse and clean | Extracts structured fields: age limits, sex, sites with coordinates, phases, status | These become hard filters, so the LLM never has to judge them |
| Split rules | Splits the eligibility text into numbered inclusion and exclusion rules, keeping each rule's start and end offset | Every verdict is per rule, and the citation check needs exact offsets |
| Chunk | Builds up to 6 chunks per trial (about 1.65 on average): a header of title and conditions, plus inclusion rules | Exclusion rules are never embedded, so "no prior chemotherapy" can't attract a query about chemotherapy |
| Embed | bge-small-en-v1.5 on CPU, 4.6 KB of vectors per trial | Small and free, and the same model embeds queries live |

### 2.2 Answering a query

```mermaid
flowchart TD
    IN["Patient description<br/>(free text, fictional)"] --> P1

    subgraph S1["Step 1: understand (LLM)"]
        P1["Parse patient<br/>matcher/patient.py<br/>age, sex, place, condition,<br/>stage, treatments, other facts"]
        P1 --> V1{"Age, sex and<br/>condition present?"}
    end
    V1 -- "no" --> ASK["Stop and ask<br/>follow-up questions"]
    V1 -- "yes" --> F1

    subgraph S2["Step 2: retrieve (no LLM)"]
        F1["Hard filters in SQL<br/>area, recruiting site,<br/>age and sex limits,<br/>optional max distance"]
        F1 --> Q1["Expand query<br/>stage 3 to stage III,<br/>chemo to chemotherapy"]
        Q1 --> K1["Keyword rank<br/>Postgres full text<br/>top 50"]
        Q1 --> E1["Vector rank<br/>best chunk cosine<br/>top 50"]
        K1 --> R1["Reciprocal rank fusion<br/>keyword + vector + distance<br/>k = 60"]
        E1 --> R1
        R1 --> T1["Top k trials<br/>(default 5)"]
    end

    T1 --> G1

    subgraph S3["Step 3: generate (LLM)"]
        G1["One call per trial<br/>matcher/verdicts.py<br/>every rule: met, not met<br/>or unknown, with a quote<br/>from the rule and the patient"]
        G1 --> C1["Citation check<br/>matcher/cite.py<br/>quotes must exist in the text;<br/>near matches may not change<br/>a number or a negation"]
        C1 --> D1{"Both quotes<br/>verified?"}
        D1 -- "no" --> U1["Verdict forced<br/>to unknown"]
        D1 -- "yes" --> K2["Verdict kept"]
    end

    U1 --> O1
    K2 --> O1
    O1["Rank: possible matches first,<br/>then conflicts;<br/>search order kept within each"] --> OUT["Ranked trials with<br/>cited per-rule verdicts"]
```

| # | Step | Module | Uses an LLM? | Guard |
|---|---|---|---|---|
| 1 | Parse the patient description into fields | `matcher/patient.py` | Yes, 1 call | An age is kept only if that number appears in the text. If age, sex or condition is missing, the pipeline stops and asks instead of guessing |
| 2 | Hard filters: area, open recruiting site, age and sex limits, optional distance | `db/retrieval.py` | No | The city is placed using trial site coordinates already in the index, so no outside geocoding service sees the query |
| 3 | Expand the query (stage numbers, short forms) | `retrieval/search.py` | No | |
| 4 | Keyword rank (top 50) and vector rank (top 50) over the filtered trials | `db/retrieval.py` | No | Exact vector search, no approximate index |
| 5 | Fuse the ranks with reciprocal rank fusion; distance only reorders trials that relevance already picked | `retrieval/search.py` | No | A nearby trial about something else can't enter the list just because it is near |
| 6 | Load the rules of the top k trials | `db/retrieval.py` | No | |
| 7 | Judge every rule of each trial: met, not met or unknown, with a quote from the rule and a quote from the patient description | `matcher/verdicts.py` | Yes, 1 call per trial (3 trials at a time) | At most 60 rules per call; rules past 60 are reported as not checked |
| 8 | Citation check on both quotes | `matcher/cite.py` | No | A verdict with a quote that isn't found becomes *unknown* (goal G2: cited or unknown) |
| 9 | Status per trial: *conflict* if a verified verdict goes against the patient, otherwise *possible match*; possible matches are listed first | `matcher/verdicts.py`, `matcher/pipeline.py` | No | Rules nested under a cohort label are shown, but don't make a conflict, because they may be one option among several |

A query costs **1 + k LLM calls** (6 with the default k = 5). Everything else runs in the database or in plain Python.

---

## 3. Where generative AI is used

TrialCite uses LLMs for two narrow jobs, reading the patient description and judging rules, and checks both outputs with ordinary code.

| Job | Input | Output | How the output is checked |
|---|---|---|---|
| Patient parsing | The free-text description | JSON fields | Validated against the description: no age unless the number is in the text; missing key fields stop the search |
| Rule verdicts | The description and one trial's numbered rules | One JSON entry per rule: verdict, rule quote, patient quote, reason | The citation check verifies both quotes; unverified verdicts become *unknown* |

### 3.1 LLM fallback chain

```mermaid
flowchart LR
    REQ["Prompt"] --> CA{"In the cache?"}
    CA -- "yes" --> ANS["Answer"]
    CA -- "no" --> M1["Groq<br/>gpt-oss-120b"]
    M1 -- "limit or error" --> M2["Groq<br/>gpt-oss-20b"]
    M2 -- "limit or error" --> M3["Groq<br/>qwen3.8-27b"]
    M3 -- "limit or error" --> RG{"User's country<br/>known and outside<br/>EEA, CH and UK?"}
    RG -- "yes" --> M4["Gemini<br/>Flash Lite"]
    RG -- "no" --> FAIL["No model available:<br/>the trial is shown<br/>without verdicts"]
    M4 -- "limit or error" --> FAIL
    M1 --> ANS
    M2 --> ANS
    M3 --> ANS
    M4 --> ANS
    ANS --> LOG["Model name logged<br/>with each verdict"]
```

- **Offline evaluation chain:** Gemma 4 31B, then Gemini Flash Lite, both through the Gemini API. This keeps benchmark runs off the live Groq quota.
- **Cache:** answers are cached by prompt in SQLite, so re-running an evaluation uses no quota.
- **Region rule:** Gemini is never called for users in the EEA, Switzerland or the UK, or whose country is unknown ([ADR-0012](adr/0012-llm-fallback-policy.md)).

---

## 4. The agentic version (planned, Stage 5)

The fixed pipeline always runs the same steps. The agent will decide which step to take next, within a fixed step cap, using the fixed pipeline's parts as tools. It ships only if it **finds more correct trials** than the fixed pipeline on the evaluation sets. Otherwise the simpler fixed pipeline ships, and the result goes into the evaluation report either way ([PLAN.md, Stage 5](PLAN.md#stage-5-reranker-and-limited-agent)).

```mermaid
flowchart TD
    START["Patient description"] --> PLAN["Agent: read the case,<br/>choose the next step"]
    PLAN --> CAP{"Step cap<br/>reached?"}
    CAP -- "yes" --> FIN
    CAP -- "no" --> TOOL{"Which tool?"}

    TOOL --> T1["Ask a follow-up question<br/>(missing or unclear facts)"]
    TOOL --> T2["Search<br/>rewrite or widen the query,<br/>relax a filter"]
    TOOL --> T3["Rerank<br/>CPU cross-encoder<br/>over the top 30 to 50"]
    TOOL --> T4["Check criteria<br/>per-rule verdicts<br/>+ citation check"]
    TOOL --> T5["Look up PubMed<br/>drug or condition background"]

    T1 --> OBS["Observe the result"]
    T2 --> OBS
    T3 --> OBS
    T4 --> OBS
    T5 --> OBS
    OBS --> TR["Trace the step<br/>(Langfuse)"]
    TR --> PLAN

    PLAN -- "enough cited verdicts" --> FIN["Final answer:<br/>ranked trials with<br/>cited per-rule verdicts"]

    classDef default stroke-dasharray: 5 5
```

What stays the same as in the fixed pipeline:

- **The citation check is not optional.** "Check criteria" always runs it, so the agent can't produce an uncited *met* or *not met*.
- **The hard filters stay in SQL.** The agent can widen a search but can't drop the recruiting-status filter.
- **The step cap is a hard limit,** covered by a test (Checkpoint 5), to bound cost and latency on free tiers.

The ablation compares four versions on both evaluation sets: filter only, fixed RAG, fixed RAG + reranker, and agentic. The filter-only and fixed RAG numbers are already in [EVAL_REPORT.md](EVAL_REPORT.md).

---

## 5. User flow

### 5.1 Today: command line (built)

```mermaid
flowchart TD
    U1["Write a fictional patient<br/>python -m matcher #quot;58-year-old woman<br/>in Chicago, stage 3 breast cancer,<br/>already had chemo#quot;"] --> U2{"Age, sex and<br/>condition given?"}
    U2 -- "no" --> U3["Shown the questions<br/>to answer"] --> U1
    U2 -- "yes" --> U4["Progress: reading, searching,<br/>checking trials rule by rule"]
    U4 --> U5["Ranked trials:<br/>NCT id, title, distance,<br/>possible match or conflict"]
    U5 --> U6["Per trial: met and not met<br/>rules with both quotes<br/>(--verbose adds unknown rules)"]
    U6 --> U7["Optional: --json for<br/>the full result"]
```

### 5.2 Planned: website (Stage 6)

```mermaid
flowchart TD
    W1["Open the site"] --> W2["Banner: fictional patients only,<br/>not medical advice"]
    W2 --> W3{"Type a description<br/>or pick a sample?"}
    W3 --> W4["Submit"]
    W4 --> W5{"Space asleep?"}
    W5 -- "yes" --> W6["'Waking up' state<br/>(about 20 s)"] --> W7
    W5 -- "no" --> W7{"Key facts missing?"}
    W7 -- "yes" --> W8["Follow-up question<br/>(age, sex, condition)"] --> W4
    W7 -- "no" --> W9{"Rate limit<br/>reached?"}
    W9 -- "yes" --> W10["Try-later message"]
    W9 -- "no" --> W11{"Any LLM<br/>available?"}
    W11 -- "no" --> W12["Clear message +<br/>cached sample results"]
    W11 -- "yes" --> W13["Trial list:<br/>possible matches first,<br/>distance, last-processed date"]
    W13 --> W14["Open a trial:<br/>every rule with its verdict,<br/>quotes highlighted in the<br/>rule and the description"]
    W14 --> W15["Link to the unmodified record<br/>on ClinicalTrials.gov"]
    W13 --> W16["'How this data was processed'<br/>page (required by the terms)"]

    classDef default stroke-dasharray: 5 5
```

---

## 6. Deployment (planned, Stage 6)

```mermaid
flowchart LR
    B["Browser"] --> V["Vercel<br/>Next.js site"]
    V --> S["Hugging Face Space<br/>Gradio on ZeroGPU<br/>FastAPI routes<br/>(CPU embedder, reranker)"]
    S --> N[("Neon Postgres<br/>+ pgvector")]
    S --> G["Groq"]
    S --> GM["Gemini<br/>(allowed regions only)"]
    S --> C[("Response cache,<br/>rate limits")]
    GH["GitHub Actions<br/>CI, daily refresh,<br/>weekly evaluation"] --> N

    classDef default stroke-dasharray: 5 5
```

Secrets live only in the GitHub, Vercel and Hugging Face secret settings, never in the repository. The hosting choice and its fallback (Hugging Face PRO) are in [ADR-0011](adr/0011-api-host.md).

---

## 7. Evaluation (in progress, Stage 3)

```mermaid
flowchart LR
    OWN["Own set<br/>41 fictional cases,<br/>702 labelled pairs"] --> RUN["eval runners<br/>python -m eval own"]
    TREC["TREC CT 2021 / 2022<br/>topics + judgements"] --> RUNB["python -m eval bench"]
    BDB[("Benchmark index")] --> RUNB
    RUN --> SYS["Systems:<br/>filter only, keyword,<br/>fixed RAG<br/>(+ reranker, agent: Stage 5)"]
    RUNB --> SYS
    SYS --> SC["Scores<br/>P@10, NDCG@10, recall,<br/>rule accuracy, conflict catch"]
    SC --> REP["eval/results/*.json<br/>→ EVAL_REPORT.md"]
```

Results files are written by code and never edited by hand. Results and limits are in [EVAL_REPORT.md](EVAL_REPORT.md).
