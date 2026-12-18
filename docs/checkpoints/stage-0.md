# Stage 0 checkpoint: Groundwork

- Date / tag / commit: 18 Dec 2026 / `v0.0-groundwork` / the commit this note is in (work in `972e205` and `ebaa113`)
- Exit criteria:

  | Criterion | Result | Evidence |
  |---|---|---|
  | Repository public, CI green | Pass | Public at github.com/dhatrineerja/TrialCite; first CI run (ruff, mypy, pytest) passed on `ebaa113` (Actions run 50263007566) |
  | Disease area, benchmark access and provider limits recorded with dates | Pass | [ADR-0001](../adr/0001-disease-area-and-scope.md), [ADR-0002](../adr/0002-public-benchmark-and-terms.md), [DATA.md](../DATA.md) (all checks dated 17-18 Dec 2026) |
  | Safety rules written | Pass | [SAFETY.md](../SAFETY.md) |

- Decisions accepted: ADR-0001 (breast cancer first, with a widening path), ADR-0002 (TREC 2021/2022, offline only), ADR-0011 (API on a free ZeroGPU Space), ADR-0012 (Groq first, Gemini Flash Lite backup outside the EEA, Switzerland and UK, Gemma 4 offline).
- Key numbers:
  - 2,453 recruiting breast cancer trials; 65,331 recruiting trials in total (18 Dec 2026).
  - Hosting test on a free ZeroGPU Space: 5 of 5 checks; search 0.48 s on the server, 1.2-1.5 s round trip; 22 s from restart to first answer; 963 MB memory; no GPU quota used.
  - Live LLM capacity: about 15 full searches a day on Groq's free plan, about 115 with the Gemini Flash Lite backup.
  - Kaggle: 30 GPU hours and 20 TPU hours.
- What went wrong and what changed:
  - Free Hugging Face accounts can't create Docker Spaces; the API moves to a Gradio Space on ZeroGPU (ADR-0011).
  - On ZeroGPU, `PORT` points at a port the platform already uses; the app must listen on `GRADIO_SERVER_PORT` or 7860.
  - Groq's free plan (100 requests and 200K tokens a day per model) rules out one LLM call per rule; the matcher must check all of a trial's rules in one call.
  - Gemini's free tier can't serve EEA, Swiss or UK users, so its use on the live site is geo-limited and fails closed.
  - The fetch tool could read the NIST licence only in fragments; the owner copied it by hand.
- Carried over to next stage (none block Stage 1):
  - Before Stage 6 goes live: Hugging Face's terms for CPU-only apps on ZeroGPU, idle time before sleep, a load test, and a re-read of Gemini's terms.
  - Gemma Terms of Use (only if Gemma runs on Kaggle); Kaggle GPU reset period and "AI Models" credits.
  - Stage 1 must follow ADR-0001's design rules: condition as configuration, one database module, bytes per trial measured, non-oncology parser tests.
