# TrialCite

[![CI](https://github.com/dhatrineerja/TrialCite/actions/workflows/ci.yml/badge.svg)](https://github.com/dhatrineerja/TrialCite/actions/workflows/ci.yml)

**Clinical trial matching where every eligibility call quotes its source.**

Describe a fictional patient and get a shortlist of recruiting clinical trials. Each eligibility rule is marked *met*, *not met* or *unknown*. Every *met* or *not met* verdict comes with a quote from the trial's own text and a link to the record on ClinicalTrials.gov. If the system cannot cite the text, it says *unknown* rather than guessing.

> **Not medical advice.** TrialCite is a research project by Dhatri Neerja. Use fictional patients only. It is meant to help a doctor check trials faster, not to make decisions.

## Status

🚧 **Stage 3 (evaluation) done, 28 Dec 2026** ([checkpoint](docs/checkpoints/stage-3.md)). A command-line demo takes a fictional patient description and returns ranked recruiting breast cancer trials, with every met or not met call quoting both the trial rule and the patient description. On our own 41 fictional cases, 44% of its top 10 trials were ones the patient could be eligible for, against 36% for filters and keyword search alone. On the public TREC 2022 benchmark it scored nDCG@10 0.346, below the leading systems of that year. The [evaluation report](docs/EVAL_REPORT.md) has the full results and their limits, including that the labels are AI-made and no clinician has checked them. Next: Stage 4, extracting structured rule fields on a free GPU. No app yet. See the [build plan](docs/PLAN.md) for stages, checkpoints and how each result will be backed by evidence.

| Document | What it covers |
|---|---|
| [docs/PLAN.md](docs/PLAN.md) | Stages, checkpoints, evaluation protocol, risks |
| [docs/EVAL_REPORT.md](docs/EVAL_REPORT.md) | Results, how they were measured, and their limits |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, RAG pipeline and user flow, with diagrams |
| [docs/PITCH.md](docs/PITCH.md) | The project in two minutes |
| [docs/DATA.md](docs/DATA.md) | Data sources, terms, provider limits and model licences, each with the date it was checked |
| [docs/SAFETY.md](docs/SAFETY.md) | Fictional patients only, disclaimer wording, data handling |
| [docs/adr/](docs/adr/) | Decision records |
| [docs/DEVLOG.md](docs/DEVLOG.md) | Development log |
| [spikes/zerogpu-hosting/](spikes/zerogpu-hosting/) | Hosting test for the API |

## Data

Trial data comes from [ClinicalTrials.gov](https://clinicaltrials.gov), a U.S. Government database. TrialCite splits the eligibility text into rules, extracts structured fields and adds AI-generated verdicts; these modifications will be described in full on the live site. Benchmark data from the TREC Clinical Trials track is provided by NIST.

## Licence

Code: [MIT](LICENSE). Trial data keeps its own terms (see [docs/DATA.md](docs/DATA.md)).
