"""Score per-rule verdicts against the hand rule labels (PLAN Section 6.2).

    python -m eval.runners.score_rules

Compares, for every labelled rule, the pipeline's checked verdict (after the
citation check) and its raw claim (before it), with the label:
- accuracy: verdict == label;
- abstention: share of verdicts that are unknown;
- error when answering: of met / not_met verdicts, the share that are wrong
  (label differs, including label unknown: the text didn't support an answer);
- citation faithfulness: of met / not_met verdicts with a quote check,
  the share whose quotes really support them;
- trial status: for trials graded 1 (a rule rules the patient out), the share
  the matcher marked as conflict.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from eval.labels.rule_labels import load_labels, load_verdicts
from eval.runners.score import load_labels as load_trial_labels

OUT = Path("eval/results/own_v1-rule-scores.json")
ANSWERS = ("met", "not_met")


def rates(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """pairs of (system verdict, label)."""
    n = len(pairs)
    answered = [(v, lab) for v, lab in pairs if v in ANSWERS]
    return {
        "n": n,
        "accuracy": round(sum(v == lab for v, lab in pairs) / n, 4) if n else None,
        "abstention": round(sum(v == "unknown" for v, _ in pairs) / n, 4) if n else None,
        "answered": len(answered),
        "error_when_answering": round(sum(v != lab for v, lab in answered) / len(answered), 4)
        if answered
        else None,
        "confusion": {f"{v}->{lab}": c for (v, lab), c in sorted(Counter(pairs).items())},
    }


def main() -> int:
    labels = load_labels()
    rows = load_verdicts()
    checked: list[tuple[str, str]] = []
    claimed: list[tuple[str, str]] = []
    quotes: list[bool] = []
    by_section: dict[str, list[tuple[str, str]]] = {}
    trials = 0
    for r in rows:
        seen = False
        for v in r["rules"]:
            lab = labels.get((r["case"], r["nct_id"], v["ordinal"]), {})
            if "label" not in lab:
                continue
            seen = True
            checked.append((v["verdict"], lab["label"]))
            claimed.append((v["claimed"], lab["label"]))
            by_section.setdefault(v["section"], []).append((v["verdict"], lab["label"]))
            if v["verdict"] in ANSWERS and "quote_supports" in lab:
                quotes.append(bool(lab["quote_supports"]))
        trials += seen
    if not checked:
        print("no labelled rules yet", file=sys.stderr)
        return 1

    grades = load_trial_labels()
    status: Counter[tuple[int, str]] = Counter()
    for r in rows:
        g = grades.get(r["case"], {}).get(r["nct_id"])
        if g is not None:
            status[(g.grade, r["status"])] += 1
    graded_1 = [s for (g, s) in status.elements() if g == 1]
    result = {
        "trials_labelled": trials,
        "checked": rates(checked),
        "claimed_before_citation_check": rates(claimed),
        "by_section": {s: rates(p) for s, p in sorted(by_section.items())},
        "citation_faithfulness": {
            "checked": len(quotes),
            "supports": round(sum(quotes) / len(quotes), 4) if quotes else None,
        },
        "trial_status_by_grade": {f"grade {g}: {s}": c for (g, s), c in sorted(status.items())},
        "excluded_trials_flagged_conflict": round(
            sum(s == "conflict" for s in graded_1) / len(graded_1), 4
        )
        if graded_1
        else None,
        "verdict_trials": len(rows),
    }
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "by_section"}, indent=1))
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
