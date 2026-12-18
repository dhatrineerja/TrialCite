# 0001: Disease area and scope

- Date: 18 Dec 2026
- Status: accepted (18 Dec 2026)
- Context: The live index must fit the Neon free plan (1 GB per project) and be small enough to label and check by hand. ClinicalTrials.gov holds 500,000+ studies; covering them all is a non-goal (PLAN.md Section 1). A disease area is needed before Stage 1 can download anything.
- Options considered:
  1. **Breast cancer, recruiting trials only.** 2,454 trials on 17 Dec 2026; about 46,700 rules; estimated 200-300 MB on Neon even with one embedding per rule. Many well-documented eligibility patterns (stage, receptor status, prior therapy), so good test cases are easy to write. Matches the report's sample query.
  2. **All oncology ("cancer"), recruiting only.** 18,919 trials (×7.7). Fits only with one vector per trial or `halfvec`; with one vector per rule it does not fit in 1 GB. More labelling work, and harder to check by hand.
  3. **Lung cancer.** 2,335 trials, similar size to breast cancer, but no advantage, and the report's example query is breast cancer.
- Decision: **Breast cancer, recruiting trials only** (`query.cond=breast cancer`, `filter.overallStatus=RECRUITING`). Trials that list breast cancer among several conditions are included. Widen to all oncology later only if storage is measured in Stage 1 and per-trial vectors or `halfvec` are used; that would be a new ADR.
- Evidence: [DATA.md, Section 3](../DATA.md#3-scope-and-storage-test) (live pull, 17 Dec 2026); [DATA.md, Section 5](../DATA.md#5-neon-postgres--pgvector-) (Neon limits).
- **Breast cancer is the first data set, not a limit of the design** (owner, 18 Dec 2026). The disease area is a configuration value (the `query.cond` used at ingestion), and no code may depend on it: no breast-cancer word lists, rules or fields. Structured fields extracted in Stage 4 must be general (age, sex, stage, biomarkers, prior treatments, performance status) rather than specific to one cancer. Adding a disease should mean changing the configuration and re-running ingestion; the limit is storage, measured in Stage 1.
- Consequences: see below the widening path, then the general consequences.

## Widening path (owner: widening is a real goal, 18 Dec 2026)

**Recruiting trials on ClinicalTrials.gov, counted 18 Dec 2026** (`filter.overallStatus=RECRUITING`, `countTotal=true`):

| Scope | Trials | vs. breast cancer |
|---|---|---|
| Breast cancer | 2,453 | 1× |
| Diabetes | 1,972 | 0.8× |
| Heart failure | 1,010 | 0.4× |
| Alzheimer's | 605 | 0.25× |
| All cancer | 18,927 | 7.7× |
| Everything recruiting | 65,331 | 27× |

**What grows with scope:**

| Factor | Grows? | Note |
|---|---|---|
| LLM calls per search | No | Each search checks the top ~10 trials whatever the index size, so ADR-0012's daily capacity is unchanged |
| Database storage (Neon free: 1 GB per project, 100 projects, 20 GB per account) | Yes: **the main limit** | See levels below |
| Kaggle extraction (Stage 4) | Yes | ~47K rules for breast cancer, ~1.2M for everything. Stage 4 measures throughput; extrapolate before widening |
| Daily refresh | Barely | Fetches only changed trials; 65K trials is ~66 API pages |
| Own evaluation set | Yes | New fictional cases per added area. The TREC benchmark already covers every condition, so cross-disease quality is measured from Stage 3 |
| Retrieval difficulty | Yes | More candidates per search; the ablation will show the effect |

**Levels** (storage figures are estimates scaled from DATA.md Section 3; Stage 1 measures the real bytes per trial):

| Level | Scope | Fits Neon free? | What it needs | When |
|---|---|---|---|---|
| 1 | Breast cancer (2.5K) | Yes, ~200-300 MB with one vector per rule | Nothing extra | **v1** |
| 2 | All cancer (19K) | Yes, if vectors are per trial chunk or `halfvec` instead of per rule | A storage ADR; re-run the evaluation to check precision didn't drop | **Planned stretch after v1** |
| 3 | Several areas (e.g. cancer, diabetes, cardiology) | Yes, one Neon project per area (≤1 GB each) | Route each search by condition; merge results when a patient has conditions in two areas; new ADR | Later |
| 4 | Everything recruiting (65K) | No: text and keyword index alone exceed 1 GB | Split across projects (as level 3) or a paid database; new ADR | Later; a bigger project |

**Design rules that keep widening cheap (apply from Stage 1):**

1. The condition query is configuration; every stored trial records the area it was fetched for.
2. No code or prompt depends on breast cancer: no condition word lists, rules or fields specific to one disease.
3. Database access goes through one module that takes the area as input, so splitting areas across Neon projects later changes that module only.
4. Stage 1 records bytes per trial (text, keyword index, vectors) so levels 2-4 can be costed from measurements, not estimates.
5. Parser tests include eligibility text from outside oncology (e.g. diabetes, cardiology) so the splitter isn't tuned to cancer trials.

## General consequences

The own evaluation set (Stage 3) is breast cancer cases. The TREC benchmark covers all conditions, so it runs on its separate `bench_2021` index (ADR-0010), not on this scope. The storage numbers are estimates until Stage 1 measures them.
