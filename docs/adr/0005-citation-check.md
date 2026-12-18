# 0005: Citation check for every verdict

- Date: 18 Dec 2026
- Status: accepted (owner, 18 Dec 2026)
- Context: TrialCite's promise is that every eligibility call quotes its source. An LLM can invent a quote, alter a number in one ("aged 21" for "aged 18"), or quote the wrong rule. The check must be strict enough that an unsupported call can't reach the user as met or not met, and simple enough to explain.
- Options considered:
  1. **Trust the model's verdicts.** No protection against invented evidence. Rejected.
  2. **Require a rule quote only.** Proves the rule exists, not that the patient's description says anything.
  3. **Require both quotes, checked in code:** a word-for-word quote from that rule and a word-for-word quote from the patient description. If either can't be found, the verdict becomes unknown.
  4. **A second LLM call that grades the first.** Costs quota and is itself unverified.
- Decision: **Option 3.**
  - For each rule, the model answers **met** (the rule's condition is true for the patient), **not met** (false) or **unknown**, with `rule_quote`, `patient_quote` and a one-sentence reason. One call per trial covers all of its rules (up to 60; more are reported as not checked).
  - **met and not met survive only if** the rule quote is found inside that rule's text and the patient quote inside the patient description. Matching ignores case, spacing, curly versus straight quotes and dash types. A near-exact fallback (≥ 92% similar, quotes of 12+ characters) tolerates a spelling slip, but **never a different number or a dropped or added negation** ("no", "not", "without" and similar).
  - Otherwise the verdict is shown as **unknown, marked as downgraded** with the reason (no quote, rule quote not found, patient quote not found).
  - Rule quotes are matched in the cleaned text (markdown escapes and repeated HTML entities removed) and mapped back to **exact offsets in the original criteria text**, so the interface can highlight the source.
  - **Trial status uses only checked verdicts:** *conflict* if a top-level inclusion rule is not met or a top-level exclusion rule is met; otherwise *possible match*. A possible match isn't eligibility; the output says so and lists what's unknown. Rules with no inclusion or exclusion heading are shown but don't set status.
  - **Rules in groups never make a conflict.** Nested rules and cohort rules are often alternatives ("one of: bladder, breast, lung…"; "participants without cancer: …"), and the text can't say whether all or one must hold. A cohort is a label heading, or an inline "label:" prefix that starts 2+ rules when the section has 2+ such prefixes. Going against a grouped rule is shown as "in a group", with the quotes. In the first Checkpoint 2 run, treating every rule as required marked a trial as a conflict 34 times because the patient's cancer wasn't lung, bladder and so on.
- Evidence: tests/test_cite.py (including the checkpoint test "no met/not_met without verified quotes" and the number and negation guard), tests/test_retrieval.py (invented quotes can't create a conflict).
- Consequences:
  - Some true calls become unknown when the model paraphrases instead of quoting. The downgrade rate is reported per run and per model, and Stage 3 measures its cost on the benchmark.
  - The check proves the quoted words exist, not that the reasoning from them is right ("58-year-old" as evidence for "18 or older" is checked as present, not as logic). Reasoning quality is measured in Stage 3 against TREC judgements and hand labels.
  - **Known gap from the grouping rule:** 14,013 of 48,083 rules (29%, in 922 of 2,453 trials) are in groups, so real conflicts inside the patient's own cohort aren't flagged (Checkpoint 2: NCT05334069 requires no prior treatment for patients with cancer, and is shown as a possible match). This errs towards showing a trial for a clinician to check rather than hiding one. Stage 3 labels measure the cost; telling which cohort applies is a candidate job for the Stage 5 agent.
  - A quote from the patient description can't come from anything else the system was told, so the evidence shown is always something the user wrote.
