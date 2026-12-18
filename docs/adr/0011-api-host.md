# 0011: API host

- Date: 18 Dec 2026
- Status: accepted (18 Dec 2026)
- Context: The plan put the FastAPI app (query embedding, hybrid search, reranking, LLM calls) in a Docker Space on Hugging Face. Free accounts can no longer create Docker Spaces or Gradio Spaces on CPU hardware; PRO ($9/month) is required. Free accounts can still host **up to 2 Gradio Spaces on ZeroGPU** (DATA.md, Section 7). The API needs about 1 GB of memory (both models plus `torch`) and does CPU work only.
- Options considered:
  1. **Hugging Face PRO ($9/month), Docker Space.** The original design, unchanged. Breaks "everything runs free"; the README and pitch would have to say so.
  2. **Gradio Space on ZeroGPU (free).** FastAPI app with Gradio mounted at `/`. **Tested on 18 Dec 2026:** 5 of 5 checks pass, custom FastAPI routes included; search 0.48 s on the server, 1.2-1.5 s round trip; restart to first answer 22 s; no GPU quota used.
  3. **Another free container host** (Google Cloud Run, Render and others). Not checked; free-tier memory may be too small for the reranker, and it adds a provider.
  4. **Split design.** Retrieval in Postgres; a small host only embeds queries; drop the reranker. Cheapest to host, but gives up the reranker before Stage 5's ablation has measured it.
- Decision: **Option 2, a Gradio Space on ZeroGPU**, with the FastAPI routes as the API the website calls. Keep option 1 as the fallback, and option 4 if Stage 5 shows the reranker isn't worth its cost.
- Evidence: [spikes/zerogpu-hosting/RESULTS.md](../../spikes/zerogpu-hosting/RESULTS.md) (local and Space results, 17-18 Dec 2026); [DATA.md, Section 7](../DATA.md#7-hugging-face-spaces-blocker).
- Consequences:
  - "Everything runs free" still holds.
  - The API is a Gradio app (`sdk: gradio` in the Space README) that mounts FastAPI; no Dockerfile. PLAN.md's layout comment "FastAPI app, Dockerfile" becomes "FastAPI app mounted in Gradio".
  - The app must listen on `GRADIO_SERVER_PORT` or 7860, **not `PORT`**, which points at a port the platform uses (RESULTS.md, fix 1).
  - The app must keep one `@spaces.GPU` function, in case ZeroGPU refuses apps without one; it is never called, so no GPU quota is used.
  - Uses one of the account's 2 ZeroGPU Space slots; the test Space was deleted on 18 Dec 2026 to free it.
  - Private or public Space: if private, the website calls it server-side with a Hugging Face token kept in Vercel's secrets; decide in Stage 6.
  - **Risks, not yet tested:** how long an idle ZeroGPU Space waits before sleeping (the 22 s cold start is acceptable with the planned "waking up" state); behaviour with several users at once; whether Hugging Face's terms or usage rules object to a CPU-only app on ZeroGPU hardware (the Hub Terms of Service were not read). Read the terms and load-test before Stage 6 goes live; if any of these fail, move to option 1.
  - Hugging Face can change ZeroGPU's free rules, as it did for Docker Spaces. Keep the API free of Space-specific code apart from the port and the `@spaces.GPU` stub, so moving to option 1 or another host is a small change.
