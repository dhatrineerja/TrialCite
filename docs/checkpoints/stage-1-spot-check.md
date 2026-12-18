# Stage 1 spot check: 20 random trials

- Date: 18 Dec 2026
- Sample: 20 trials drawn with `random.Random(20261218).sample(...)` from the recruiting breast cancer trials sorted by NCT ID (2,453 on that day). Re-running the same code on the same day's data gives the same sample.
- Checked: for each trial, the original eligibility text side by side with the split rules (section, nesting, label, text), and that each rule's text equals the slice of the original at its offsets.
- Reviewer: first pass by Claude; **confirmed by the owner on 18 Dec 2026**, who compared NCT07258563 (Right) and NCT05490433 (Source nesting) with ClinicalTrials.gov.

## Result

| Check | Result |
|---|---|
| Offsets point at the right text | **20 of 20 trials** (0 errors; also 0 errors across all 48,083 rules) |
| Rules split at the right places | 18 of 20 fully right after the two fixes below; 2 with minor boundary issues |
| Sections (inclusion / exclusion) right | 19 of 20; 1 trial has no headings and stays *unspecified*, as designed |
| Nesting matches the meaning | 18 of 20; 2 trials indent unrelated items in the source, and the split copies that indentation |

## Per trial

| Trial | Rules | Verdict | Note |
|---|---|---|---|
| NCT07012720 | 19 | Minor issue | "Criteria for subjects to withdraw" text follows the exclusion list and is counted as exclusion rules |
| NCT02839863 | 4 | Right | |
| NCT07821593 | 9 | Right | No headings in the source; all rules *unspecified* |
| NCT06492005 | 23 | Right | |
| NCT06545045 | 14 | Minor issue | A closing note about screening methods is counted as an exclusion rule |
| NCT03954431 | 13 | Right after fix 1 | Preambles after "Inclusion criteria:" and "Exclusion criteria:" were rules |
| NCT06601621 | 15 | Right | |
| NCT07258563 | 18 | Right | Nested condition list under "Indication to start chemotherapy for:" |
| NCT07342283 | 19 | Right after fix 2 | A stray `\-` line was joined to the last rule |
| NCT05732051 | 9 | Right | "Exclusion Criteria" heading without a colon |
| NCT06415032 | 5 | Right | |
| NCT07020806 | 13 | Right | |
| NCT07408856 | 23 | Right | Numbered lab values nested under a numbered rule |
| NCT07117864 | 26 | Right | Two-level numbered exclusion groups; one indented paragraph joins the rule above it |
| NCT06085742 | 43 | Source nesting | The source indents later inclusion rules under "stage IIIA"; the split copies it |
| NCT07616440 | 17 | Right | |
| NCT02945579 | 43 | Right | Cohort sub-lists nested under each cohort |
| NCT05490433 | 20 | Source nesting | The source indents most exclusion rules under one rule; the split copies it |
| NCT06586047 | 7 | Right | |
| NCT06665178 | 30 | Right | Preamble lines become group labels |

## Fixes made from this check

1. Text after a heading's colon that itself ends with ":" is a group label, not a rule.
2. Lines with no letters or digits (such as `\-` or `---`) are skipped.

Both have tests in `tests/test_criteria.py`.

## Carried forward

- **Escapes and entities.** Source text contains markdown escapes (`\>`, `\<`, `\[`) and repeatedly encoded HTML entities (`&amp;amp;gt;`). Rules keep the exact source text so quotes can be checked against offsets. Stage 2 adds a cleaned form for display and matching.
- **Nesting from the source.** When the source indents unrelated items, `parent_rule_id` is misleading. The matcher (Stage 2) should treat a parent as context, not as a condition that must hold.
- **Non-eligibility text** (withdrawal criteria, closing notes) sometimes ends up as rules. Expect the matcher to mark these *unknown*; revisit if they show up in evaluation.
