# Rule extraction sample v1

150 rules used to check the Stage 4 extraction job, frozen on 29 Dec 2026.

- `sample.jsonl`: 25 rules per field, chosen at random from rules whose words suggest that field, plus 25 rules the job skips. Seed 20261229.
- `labels.jsonl`: the facts each rule states.

**The labels are Claude's (claude-opus-5-6), not a person's, and no medical professional has reviewed them.** They were written on 29 Dec 2026, before the extraction model had been run on any rule. A score against them means "agrees with Claude's reading", not "medically correct". The sample is weighted towards rules that mention the fields, so its scores don't describe all 48,083 rules.

## How rules were labelled

- A fact is the rule's own condition; the section says whether it includes or excludes. The parent line is context only.
- `facts` must be found. `optional` facts are defensible readings (a cohort heading, a definition, metastases to one named site, a treatment that is only allowed): finding one counts neither for nor against.
- Plain "advanced" may be read as locally advanced, metastatic or both, so `also` lists other accepted stage sets.
- Treatments of other diseases, planned treatments, other cancers, and durations are not facts.
- An antibody-drug conjugate with no stated target is `other_systemic`; anthracyclines and taxanes are `chemotherapy`.
- `complete` is true only if nothing in the rule is left over, including sex or a time limit. `null` means arguable, and isn't scored. The same goes for `join`.

Score a run with `python -m eval.labels.extraction_score <extracted.jsonl>`.
