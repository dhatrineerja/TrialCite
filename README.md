# TrialCite

[![CI](https://github.com/dhatrineerja/TrialCite/actions/workflows/ci.yml/badge.svg)](https://github.com/dhatrineerja/TrialCite/actions/workflows/ci.yml)

**Clinical trial matching where every eligibility call quotes its source.**

Describe a fictional patient and get a shortlist of recruiting clinical trials. Each eligibility rule is marked *met*, *not met* or *unknown*. Every *met* or *not met* verdict comes with a quote from the trial's own text and a link to the record on ClinicalTrials.gov. If the system cannot cite the text, it says *unknown* rather than guessing.

> **Not medical advice.** TrialCite is a research project by Dhatri Neerja. Use fictional patients only. It is meant to help a doctor check trials faster, not to make decisions.

## Status

🚧 **Stage 2 (first matching pipeline) built, 18 Dec 2026** ([checkpoint](docs/checkpoints/stage-2.md)): a command-line demo takes a fictional patient description and returns ranked recruiting breast cancer trials, with every met or not met call quoting both the trial rule and the patient description. Next: Stage 3, measuring it. No app yet. See the [build plan](docs/PLAN.md) for stages, checkpoints and how each result will be backed by evidence.

| Document | What it covers |
|---|---|
| [docs/PLAN.md](docs/PLAN.md) | Stages, checkpoints, evaluation protocol, risks |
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
