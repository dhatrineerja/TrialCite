# Hosting test: Gradio on ZeroGPU (feeds ADR-0011)

**Question:** Can a free Hugging Face account host the TrialCite API as a Gradio Space on ZeroGPU, now that Docker Spaces need PRO?

**Status:** Part 1 (local) done, 17 Dec 2026. Part 2 (Space) needs a Hugging Face login.

## What the docs say (17 Dec 2026)

Source: https://huggingface.co/docs/hub/spaces-zerogpu and /spaces-overview.

| Question | Answer |
|---|---|
| Can free accounts host ZeroGPU Spaces? | Yes, up to 2, if the account has a verified email and is more than 30 days old |
| Which SDKs? | "exclusively compatible with the Gradio SDK" (Gradio 4+) |
| Can a free account use CPU Basic for Gradio? | No: Gradio and Docker Spaces on compute "require a paid plan to create" |
| CPU-only code outside `@spaces.GPU`? | Not stated explicitly; the docs imply it runs normally |
| CPU and RAM on ZeroGPU | **Not stated** (all Spaces default to 2 vCPU, 16 GB) |
| Custom FastAPI routes | **Not stated**: this is what the test checks |
| GPU quota (free) | 5 minutes a day (not needed for CPU work) |
| Usage policy | No "demos only" rule found on these pages; the Hub Terms of Service were not read |

## Test app

`app.py` fetches 300 recruiting breast cancer trials live from ClinicalTrials.gov, embeds them with `BAAI/bge-small-en-v1.5` (fastembed, CPU) and reranks the top 30 with `Xenova/ms-marco-MiniLM-L-6-v2`. It exposes the search as:

1. custom FastAPI routes (`GET /health`, `POST /search`), with Gradio mounted at `/`;
2. Gradio's HTTP API (`/gradio_api/call/search`);
3. `gradio_client`;
4. a Gradio UI.

It declares one tiny `@spaces.GPU` function in case ZeroGPU refuses apps that have none. `check.py` runs all five checks against any URL.

## Part 1: Local results (Windows, 8 logical CPUs, 17 GB RAM)

| Check | Result |
|---|---|
| 1. `GET /health` (custom route) | ✅ PASS |
| 2. `POST /search` (custom route) | ✅ PASS: ~2.9-3.3 s round trip |
| 3. Gradio HTTP API | ✅ PASS |
| 4. `gradio_client` | ✅ PASS (first run failed only because the Windows console can't print "✔"; passes with `PYTHONIOENCODING=utf-8`) |
| 5. Gradio UI | ✅ PASS |

| Measure | Value |
|---|---|
| Process memory (both models + 300 trials) | **393 MB** |
| Query embedding + vector search | **17 ms** |
| Rerank of 30 trials × 1,500 chars | **~3.0 s** (the slow part) |
| Startup | 85 s (of which 66 s was embedding 300 trials; in the real app this is done ahead of time on Kaggle) |

### Reranker speed (same machine, milliseconds)

| Trials reranked | 300 chars each | 800 chars | 1,500 chars |
|---|---|---|---|
| 10 | 313 | 615 | 1,214 |
| 30 | 820 | 1,923 | 3,478 |
| 50 | 1,358 | 3,199 | 5,397 |

**Takeaway:** memory is no problem; reranking time grows with the number of trials and the text length. On a 2-vCPU Space, expect it to be about 2-4× slower. Rerank short text (title, conditions and the key inclusion lines, about 300-800 characters) for 20-30 candidates, which keeps it at about 1-2 s locally. Re-measure on the Space.

## Part 2: On the Space (pending)

Steps:

1. Log in: `hf auth login` (create a **write** token at https://huggingface.co/settings/tokens).
2. `.venv\Scripts\python.exe deploy.py`: creates a **private** Space `<you>/trialcite-hosting-test` on ZeroGPU and uploads `app.py`, `requirements.txt` and `README.md`.
3. Wait for the build (Logs tab), then: `set HF_TOKEN=...` and `.venv\Scripts\python.exe check.py https://<you>-trialcite-hosting-test.hf.space`
4. Record the results below, then `deploy.py --delete`.

| Check | Result |
|---|---|
| Space created on ZeroGPU from a free account | |
| Build succeeds (`spaces`, `torch`, `fastembed`) | |
| App starts (uvicorn on 7860, Gradio mounted) | |
| 1. Custom `GET /health` reachable from outside | |
| 2. Custom `POST /search` reachable from outside | |
| 3. Gradio HTTP API | |
| 4. `gradio_client` | |
| 5. UI | |
| CPU count and memory reported by `/health` | |
| Search latency (5 runs) | |
| Cold start after sleep | |

**Decision rule:**
- If checks 1-2 pass → ZeroGPU can host the API as designed.
- If only checks 3-4 pass → host it there, but have the website call Gradio's API rather than custom routes.
- If the Space can't be created or won't start → option 1 (HF PRO) or another host.
