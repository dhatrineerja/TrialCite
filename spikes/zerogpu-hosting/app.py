"""TrialCite hosting test: can a free ZeroGPU Gradio Space serve our API?

What it does:
  * At startup, fetches a small sample of recruiting breast cancer trials live
    from the ClinicalTrials.gov API (no trial data is bundled in this repo).
  * Embeds them on CPU with fastembed (bge-small-en-v1.5) and reranks with a
    small cross-encoder (ms-marco-MiniLM-L-6-v2): the same CPU work the real API does.
  * Exposes the search three ways, so we can see which ones survive on ZeroGPU:
      1. Custom FastAPI routes:  GET /health, POST /search
      2. Gradio API endpoint:    /gradio_api/call/search  (and gradio_client)
      3. A small Gradio UI at /

Data source: ClinicalTrials.gov (a U.S. Government database). Trial text is
truncated for this test. Not medical advice; use fictional patients only.
"""

import json
import os
import platform
import time
import urllib.parse
import urllib.request

import gradio as gr
import numpy as np
import psutil
from fastapi import FastAPI
from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from pydantic import BaseModel

T0 = time.time()
ACCELERATOR = os.environ.get("ACCELERATOR", "none")  # "zero" on ZeroGPU per HF docs
N_TRIALS = int(os.environ.get("N_TRIALS", "300"))

# ZeroGPU may refuse to start an app with no @spaces.GPU function, so we
# declare a tiny one. It never runs during the CPU-only search.
try:
    import spaces  # installed on HF Spaces; optional locally

    @spaces.GPU(duration=5)
    def gpu_probe() -> str:
        return "gpu function ran"

    SPACES_PKG = True
except ImportError:  # local run
    SPACES_PKG = False


def fetch_trials(n: int) -> list[dict]:
    """Fetch up to n recruiting breast cancer trials from ClinicalTrials.gov."""
    params = {
        "query.cond": "breast cancer",
        "filter.overallStatus": "RECRUITING",
        "pageSize": str(min(n, 1000)),
        "fields": "NCTId,BriefTitle,EligibilityModule",
    }
    url = "https://clinicaltrials.gov/api/v2/studies?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "trialcite-hosting-test"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode("utf-8"))
    trials = []
    for s in data.get("studies", []):
        p = s["protocolSection"]
        trials.append(
            {
                "nct_id": p["identificationModule"]["nctId"],
                "title": p["identificationModule"].get("briefTitle", ""),
                "criteria": p.get("eligibilityModule", {}).get("eligibilityCriteria", ""),
            }
        )
    return trials


# ---- startup: data + models (CPU) ----
t = time.time()
TRIALS = fetch_trials(N_TRIALS)
FETCH_S = time.time() - t

t = time.time()
EMBEDDER = TextEmbedding("BAAI/bge-small-en-v1.5")
RERANKER = TextCrossEncoder("Xenova/ms-marco-MiniLM-L-6-v2")
LOAD_S = time.time() - t

t = time.time()
DOCS = [f"{x['title']}\n{x['criteria'][:1500]}" for x in TRIALS]
DOC_VECS = np.array(list(EMBEDDER.embed(DOCS)), dtype=np.float32)
DOC_VECS /= np.linalg.norm(DOC_VECS, axis=1, keepdims=True)
EMBED_S = time.time() - t
STARTUP_S = time.time() - T0


def search(query: str, k: int = 5) -> dict:
    """Embed -> cosine top 30 -> rerank -> top k, with timings."""
    k = max(1, min(int(k), 20))
    t0 = time.time()
    q = np.array(list(EMBEDDER.query_embed(query))[0], dtype=np.float32)
    q /= np.linalg.norm(q)
    top = np.argsort(-(DOC_VECS @ q))[:30]
    t1 = time.time()
    scores = list(RERANKER.rerank(query, [DOCS[i] for i in top]))
    order = np.argsort(-np.array(scores))[:k]
    t2 = time.time()
    return {
        "query": query,
        "results": [
            {
                "nct_id": TRIALS[top[j]]["nct_id"],
                "title": TRIALS[top[j]]["title"],
                "rerank_score": round(float(scores[j]), 4),
                "url": f"https://clinicaltrials.gov/study/{TRIALS[top[j]]['nct_id']}",
            }
            for j in order
        ],
        "timing_ms": {
            "retrieve": round((t1 - t0) * 1000, 1),
            "rerank": round((t2 - t1) * 1000, 1),
            "total": round((t2 - t0) * 1000, 1),
        },
        "source": "ClinicalTrials.gov",
        "notice": "Not medical advice. Fictional patients only.",
    }


def health() -> dict:
    vm = psutil.virtual_memory()
    return {
        "ok": True,
        "accelerator_env": ACCELERATOR,
        "spaces_pkg": SPACES_PKG,
        "python": platform.python_version(),
        "gradio": gr.__version__,
        "cpu_count": os.cpu_count(),
        "mem_total_gb": round(vm.total / 1e9, 2),
        "process_rss_mb": round(psutil.Process().memory_info().rss / 1e6, 1),
        "n_trials": len(TRIALS),
        "startup_s": {
            "total": round(STARTUP_S, 1),
            "fetch": round(FETCH_S, 1),
            "model_load": round(LOAD_S, 1),
            "embed_index": round(EMBED_S, 1),
        },
    }


# ---- Gradio UI + Gradio API endpoint ----
with gr.Blocks(title="TrialCite hosting test") as demo:
    gr.Markdown(
        "## TrialCite hosting test\n"
        "Data from ClinicalTrials.gov. **Not medical advice. Fictional patients only.**"
    )
    q_in = gr.Textbox(
        label="Fictional patient",
        value="58-year-old woman with stage 3 breast cancer, already had chemo",
    )
    k_in = gr.Number(label="k", value=5, precision=0)
    out = gr.JSON(label="Result")
    gr.Button("Search").click(search, [q_in, k_in], out, api_name="search")
    gr.Button("Health").click(health, None, out, api_name="health")


# ---- Custom FastAPI routes, with Gradio mounted at / ----
class SearchIn(BaseModel):
    query: str
    k: int = 5


api = FastAPI()


@api.get("/health")
def health_route():
    return health()


@api.post("/search")
def search_route(body: SearchIn):
    return search(body.query, body.k)


app = gr.mount_gradio_app(api, demo, path="/")

if __name__ == "__main__":
    import uvicorn

    # Gradio Spaces route outside traffic to GRADIO_SERVER_PORT (7860). On
    # ZeroGPU, PORT can point at a port the platform already uses (seen: 7861
    # "address already in use"), so it is only a last resort.
    port_env = {k: os.environ.get(k) for k in ("GRADIO_SERVER_PORT", "PORT")}
    print(f"port env: {port_env}", flush=True)
    port = int(port_env["GRADIO_SERVER_PORT"] or "7860")
    uvicorn.run(app, host="0.0.0.0", port=port)
