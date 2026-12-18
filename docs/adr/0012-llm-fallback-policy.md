# 0012: LLM fallback policy

- Date: 18 Dec 2026
- Status: accepted (18 Dec 2026; revised the same day to add the geo-limited Gemini backup)
- Context: The plan uses Groq as the main LLM and Gemini as the fallback. Facts found in Stage 0 change this:
  - **Gemini free tier:** apps made available to users in the **EEA, Switzerland or UK must use paid services**; free-tier inputs may be used to improve Google's products and read by human reviewers; users must be 18+; it is meant for professional or business use (DATA.md, Section 6).
  - **Groq free plan:** 100 requests and 200K tokens **per day per model**, 10 requests and 8K tokens per minute (owner's console, 18 Dec 2026). Each model has its own quota. The Llama chat models are enterprise-only.
  - **Gemini free-tier limits** (owner's AI Studio, 18 Dec 2026): Flash models 20 requests a day; **Flash Lite (3.5 and 3.1) 500 a day each, 250K tokens a minute**; Gemma 4 (26B and 31B) 14.4K a day but only 16K tokens a minute.
- Capacity (one full search ≈ 10 calls, ~35K tokens):

  | Source | Full searches a day | Speed |
  |---|---|---|
  | Groq, 3 free models | ~15 (token-bound) | Fast |
  | Gemini Flash Lite, 2 models | ~100 (request-bound) | Fast |
  | Gemma 4 | Many, but 16K tokens a minute means 2+ minutes per search | Too slow for visitors |

- Options considered:
  1. **Groq main, Gemini fallback for everyone.** Simplest, but breaks Gemini's terms for EEA, Swiss and UK visitors. Rejected.
  2. **Groq main, Gemini Flash Lite fallback geo-limited.** Skip Gemini for EEA, Swiss and UK visitors using Vercel's geolocation header. About 7× the live capacity of Groq alone; adds region logic that must be tested; VPN users can defeat the check.
  3. **Groq only, rotating across models.** One provider, no region logic, but only ~15 searches a day.
  4. **Option 3 live, Gemini API offline only.** As option 3, with Gemma 4 for offline evaluation.
- Decision: **Option 2 for the live site, plus Gemma 4 offline** (owner, 18 Dec 2026).
  - **Live order:** `openai/gpt-oss-120b` → `openai/gpt-oss-20b` → `qwen/qwen3.8-27b` (Groq) → Gemini 3.5 Flash Lite → Gemini 3.1 Flash Lite. Move to the next on a rate limit or error.
  - **Region rule:** Gemini is never called for a request whose country is in the EEA, Switzerland or the UK, **or whose country is unknown** (fail closed). Those visitors get Groq only.
  - **Offline evaluation:** Gemma 4 31B through the Gemini API (14.4K requests a day), with Flash Lite as a second choice. Fictional data only, run by the owner.
  - When every allowed model is exhausted or failing, the app shows the clear message and cached sample results (Stage 6).
- Evidence: [DATA.md, Section 6](../DATA.md#6-llm-providers).
- Consequences:
  - Live capacity rises from ~15 to ~115 full searches a day for visitors outside the EEA, Switzerland and UK; visitors inside them get ~15 a day shared.
  - Needs a region check in the API (country from Vercel's `x-vercel-ip-country` header, passed to the API) with tests: EEA, Swiss and UK countries and an unknown country must never reach Gemini.
  - **Remaining risks, accepted:** VPN users can appear to be outside those regions; Google may use inputs and human reviewers may read them (acceptable only because of the fictional-patients rule in SAFETY.md); Gemini's terms describe the API as for professional or business use, and it is unclear whether a public demo counts as consumer use. Re-read the Gemini terms before Stage 6 goes live.
  - Every results file and log line records the model that answered; evaluation reports per model where they differ.
  - Benchmark runs are rate-bound by Gemma's 16K tokens a minute (about 5-6 hours for 1,250 calls), so they must be cached and resumable.
  - The evaluation measures Gemma while visitors get Groq or Flash Lite. Report this, and run a small sample of the benchmark on the live models to show the gap.
  - Revisit if a paid tier is accepted, or if Gemini's terms or limits change.
