# TrialCite: Safety and privacy rules

These rules apply to everything in the project: code, tests, evaluation data, logs, screenshots, demos and the live site. Last updated 18 Dec 2026.

## 1. What TrialCite is and is not

TrialCite is a research project. It helps someone **check** clinical trial eligibility faster by pointing at the exact text in each trial record. It does not decide whether anyone should join a trial, and it has not been clinically validated. Benchmark results are not clinical validation.

## 2. Fictional patients only

- **Never enter real patient information**: no names, dates of birth, addresses, record numbers, or any description of a real person's health, including your own.
- All test cases, evaluation cases, sample queries, screenshots and demo videos use **made-up patients**.
- This is a requirement, not a preference: the Gemini free tier may use inputs to improve Google's products and lets human reviewers read them, and its terms say not to send sensitive or personal information (see [DATA.md, Section 6](DATA.md#6-llm-providers)). Groq's free plan also processes every input on its servers.

## 3. Disclaimer wording

Shown on **every result** in the app, and in the README:

> **Not medical advice.** TrialCite is a research tool. Its results may be wrong or incomplete. Use fictional patients only. Always check eligibility with the trial team and a qualified clinician. Trial data is from ClinicalTrials.gov, a U.S. Government database.

Shown as a **banner** above the patient input:

> **Use fictional patients only.** Do not enter real names or health details. What you type is sent to third-party AI services (Groq and, outside the EEA, Switzerland and UK, Google Gemini), which may keep or review it.

## 4. How verdicts are shown

- Each eligibility rule is *met*, *not met* or *unknown*.
- *Met* and *not met* are shown only with a quote that the citation checker has found in the trial text. If the quote can't be verified, the verdict becomes *unknown*.
- Every trial links to its unmodified record on ClinicalTrials.gov.

## 5. Data handling

| Data | Rule |
|---|---|
| Patient text typed into the site | Not stored, except as a short-lived response cache keyed by a hash. **Raw inputs are not written to production logs** |
| LLM traces (Langfuse) | Live traces may contain the fictional patient text; traces kept 30 days (Langfuse Hobby). Never upload traces made with real data |
| Trial contact names, emails and phone numbers | Dropped at ingestion; never stored or shown ([DATA.md, Section 1](DATA.md#1-clinicaltrialsgov-terms-)) |
| API keys | Only in GitHub, Vercel and Hugging Face secret settings; never committed. A secret scan runs before deployment |
| TREC 2021 snapshot | Offline evaluation only; never published or shown in the app |

## 6. Third-party AI services

| Service | Use | What they say about inputs |
|---|---|---|
| Groq | Live verdicts | Does not retain inference data by default; abuse logs kept up to 30 days |
| Gemini (free tier) | Live backup after Groq, **never for EEA, Swiss, UK or unknown-country visitors**; Gemma 4 for offline evaluation (ADR-0012) | May use inputs to improve products; human reviewers may read them; not for EEA, Swiss or UK users of free-tier apps |

## 7. If something goes wrong

- If both LLM paths fail, the site says so clearly and shows cached sample results; it never shows an uncited verdict.
- If anyone reports that real patient data was entered, delete matching cache entries and traces, and note the incident (without the data) in `docs/DEVLOG.md`.
