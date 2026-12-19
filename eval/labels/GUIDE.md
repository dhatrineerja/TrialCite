# Labelling guide: own evaluation set v1

How trials and rule verdicts are labelled for the cases in [`eval/datasets/own_v1/cases.jsonl`](../datasets/own_v1/cases.jsonl). Follow it exactly, so that labels made on different days, or by different people, mean the same thing.

**These labels are not clinical judgements.** They record what a careful reader concludes from the case text and the trial's published eligibility text alone. Benchmark and own-set results are not clinical validation (docs/SAFETY.md).

## 1. The cases

- Every case is a **fictional** patient. Never add real details.
- Each case has a category (`easy`, `synonym`, `trap`, `borderline`, `missing`, `location`), the fields the parser should find (`expected`), and `traps`: exclusion rules the case was written to trigger.
- Once labelling starts, case text is **frozen**. A changed case gets a new ID; the old one stays, marked retired.

## 2. Which trials get labelled (pooling)

Labelling every trial for every case is impossible (2,453 × 41). As in TREC, label a **pool**: for each case, the union of the top 10 from every system being compared (filter-only baseline and fixed RAG in Stage 3). A trial nobody's system returned counts as not relevant. This favours the systems that built the pool; it's the standard trade-off, and the report says so.

Each label stores the trial's `content_hash` at labelling time. If ClinicalTrials.gov changes the trial later, its label is stale: re-label it or leave it out, and report how many were left out.

## 3. Trial labels (grades as in TREC)

Read the case, then the trial's title, conditions and full eligibility text on the stored version.

| Grade | Name | Use when |
|---|---|---|
| **2** | Eligible as far as the text shows | The trial is about this patient's situation, and **no rule is clearly failed** by what the case says. Unknowns are fine. |
| **1** | Excluded | The trial is about this patient's situation, but **at least one rule is clearly failed** (an inclusion rule not met, or an exclusion rule met), counting the trial's cohort structure (see 3.2). |
| **0** | Not relevant | The trial is not about this patient's situation (wrong disease setting, wrong population, a prevention study for a patient who has cancer, and so on). |

### 3.1 Rules for deciding

- **Only what the case text says.** Don't assume facts: a case that doesn't mention pregnancy isn't "not pregnant", it's unknown, and unknown never lowers a grade.
- **Common meaning is allowed:** "mom" is female; "already had chemo" is prior chemotherapy; "spread to the bones" is metastatic (stage IV); "triple negative" is ER-, PR-, HER2-.
- **Disease setting decides relevance first.** Early versus metastatic, neoadjuvant versus adjuvant, treatment versus survivorship or prevention. A metastatic-only trial for an early-stage patient is 0, not 1. **Subtype counts as setting:** a trial for a receptor subtype the patient doesn't have (a triple-negative trial for a HER2-positive patient, a HER2-low trial for a HER2-positive patient) is 0, the way TREC grades a trial for a condition the patient doesn't have. *(Clarified 19 Dec 2026: the AI label check, Section 6, showed this rule being read both ways. The own_v1 labels reviewed there already followed it.)*
- **Structured limits count.** Age, sex and recruiting status from the record count as rules. A 17-year-old for an 18+ trial is grade 1 if the trial is otherwise about her situation.
- **Trials tied to a treatment the patient must be getting** (for example supportive care during weekly paclitaxel, or side effects of an aromatase inhibitor) are relevant only if the case mentions or clearly implies that treatment. A treatment-history rule inside a disease-setting trial ("has received a CDK4/6 inhibitor") is an ordinary rule: unknown if the case doesn't say.
- **Location doesn't change a grade.** Distance is measured separately; a trial with no site near the patient can still be grade 2.
- **Missing details are unknown, not wrong.** A case that only says "breast cancer" fits any breast cancer treatment trial (grade 2), but not a trial for people without cancer.
- **Unsure between two grades:** pick the lower and write a note. Notes are read when reporting agreement.

### 3.2 Cohorts and lists of options

Many trials have cohorts ("Participants with cancer: …", "Participants without cancer: …") or lists of options ("one of: lung, breast, colorectal"). Grade against the cohort or option that fits the patient. A patient fails a cohort trial only if she fails **every** cohort she could belong to. (The pipeline doesn't do this yet, ADR-0005; the labels must, so the gap can be measured.)

## 4. Rule labels (a sample)

For a sample of trials (Section 5), label each rule the pipeline judged:

| Field | Values |
|---|---|
| `label` | `met`, `not_met`, `unknown`: is the rule's own condition true of the patient, by Section 3.1? For an exclusion rule, `met` means excluded. |
| `quote_supports` | For a pipeline verdict of met or not met: `yes` if its two quotes really support that verdict, `no` if they exist but don't (for example "already had chemo" quoted for "plans to receive neoadjuvant chemotherapy"). Leave empty for unknown. |
| `note` | Optional, short. |

From these come per-criterion accuracy, error rate when answering, abstention rate and citation faithfulness (PLAN, Section 6.2).

## 5. Sample sizes

- Trial labels: the full pool for every case (expected 10-20 trials per case, ~400-800 labels).
- Rule labels: 3 trials per case chosen at random from the RAG top 5, all their judged rules (~120 trials, a few thousand rules). If that's too much, halve it and say so.

## 6. Who labels, and agreement

Every label records who made it (`labeller`) and when. If a second person labels a random 10% of the pool, report agreement (Cohen's kappa for trial grades, percentage agreement for rule labels). If nobody does, the report says the labels come from one labeller and are unchecked.

**What own_v1 does (decided 19 Dec 2026).** The main labeller is Claude. Instead of a second person, independent models from other families grade the same random 70 pairs (`blind_sheet.csv`, seed 20261218) with Section 3 as their instructions, seeing only the case and the stored trial text, never anyone's labels: Gemma 4 31B (Google), gpt-oss-120b (OpenAI) and Qwen 3.8 27B (Alibaba), one model each, no fallback (`python -m eval.labels.ai_check`). The report gives kappa for every pair of labellers and says plainly that this is agreement between models, not a human check: models can share blind spots, so high agreement shows consistency, not correctness. If the owner fills in the blind sheet later, the same script adds a human column.

Disagreements are listed in `ai_disagreements.jsonl`. Claude may review them, but the agreement figures are reported **before** any review, and any label changed afterwards is a new line with a note, counted in the report.

## 7. Files

| File | One line per |
|---|---|
| `eval/labels/own_v1/trials.jsonl` | `{"case", "nct_id", "grade", "content_hash", "labeller", "date", "note"}` |
| `eval/labels/own_v1/ai_trials.jsonl` | `{"case", "nct_id", "grade", "deciding_rule", "reason", "labeller", "model", "content_hash", "date"}` |
| `eval/labels/own_v1/rules.jsonl` | `{"case", "nct_id", "rule_id", "pipeline_verdict", "label", "quote_supports", "labeller", "date", "note"}` |

Labels are appended, never edited in place: a correction is a new line with a later date, and the latest line wins.
