"""Score extracted facts against the labelled rule sample (Stage 4).

    python -m eval.labels.extraction_score data/extract/extracted.jsonl

A fact is right only if its whole content matches a label (field, value, bounds or
received). Facts labelled "optional" are defensible readings: they count neither
for nor against. The labels are Claude's, not a person's (extract_v1/README.md).
"""

from __future__ import annotations

import argparse
import json
from math import sqrt
from pathlib import Path
from typing import Any

from extract.fields import FIELDS, cues

HERE = Path("eval/labels/extract_v1")
Row = dict[str, Any]


def read(path: Path) -> list[Row]:
    # not splitlines(): trial text can hold other line-separator characters
    return [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x.strip()]


def same(found: Row, label: Row) -> bool:
    if found["field"] != label["field"]:
        return False
    if found["field"] == "stage":
        options = [label["values"], *label.get("also", [])]
        return set(found["values"]) in [set(o) for o in options]
    return _key(found) == _key(label)


def _key(fact: Row) -> Row:
    out = {k: v for k, v in fact.items() if k != "quote"}
    if out["field"] == "performance_status":  # "ECOG <= 1" and "ECOG 0-1" say the same
        if out["scale"] == "ECOG" and out["min"] is None:
            out["min"] = 0
        if out["scale"] == "KPS" and out["max"] is None:
            out["max"] = 100
    return out


def wilson(k: int, n: int) -> tuple[float, float] | None:
    """95% interval for a share; samples here are small, so always show it."""
    if n == 0:
        return None
    z = 1.96
    p, d = k / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(max(0.0, mid - half), 3), round(min(1.0, mid + half), 3)


def score(sample: list[Row], labels: list[Row], extracted: list[Row]) -> Row:
    label = {r["rule_id"]: r for r in labels}
    found = {r["rule_id"]: r for r in extracted}
    right = dict.fromkeys(FIELDS, 0)
    wrong = dict.fromkeys(FIELDS, 0)
    missed = dict.fromkeys(FIELDS, 0)
    unanswered: list[str] = []
    mistakes: list[Row] = []
    joins = [0, 0]
    complete = [0, 0]
    for rule in sample:
        rid = rule["rule_id"]
        want, got = label[rid], found.get(rid)
        if got is None and cues(rule["text"]):
            unanswered.append(rid)
            continue
        if got is not None and got["content_hash"] != rule["content_hash"]:
            raise ValueError(f"{rid}: the trial text changed since it was labelled")
        left = list(want["facts"])
        extra = []
        for fact in got["facts"] if got else []:
            hit = next((x for x in left if same(fact, x)), None)
            if hit is not None:
                left.remove(hit)
                right[fact["field"]] += 1
            elif not any(same(fact, x) for x in want["optional"]):
                wrong[fact["field"]] += 1
                extra.append(fact)
        for fact in left:
            missed[fact["field"]] += 1
        if got and want["join"] and len(got["facts"]) > 1:
            joins[0] += got["join"] == want["join"]
            joins[1] += 1
        if got and got["complete"] and want["complete"] is not None:
            complete[0] += want["complete"]
            complete[1] += 1
        if extra or left:
            mistakes.append({"rule_id": rid, "text": rule["text"], "wrong": extra, "missed": left})
    fields = {
        f: {
            "right": right[f],
            "wrong": wrong[f],
            "missed": missed[f],
            "precision": _share(right[f], right[f] + wrong[f]),
            "precision_95": wilson(right[f], right[f] + wrong[f]),
            "recall": _share(right[f], right[f] + missed[f]),
        }
        for f in FIELDS
    }
    return {
        "rules": len(sample),
        "unanswered": len(unanswered),
        "fields": fields,
        "join_right": joins,
        "complete_claims_right": complete,
        "mistakes": mistakes,
    }


def _share(k: int, n: int) -> float | None:
    return round(k / n, 3) if n else None


def main() -> int:
    ap = argparse.ArgumentParser(description="Precision per field on the labelled rules.")
    ap.add_argument("extracted", type=Path)
    ap.add_argument("--out", type=Path, help="also write the full result, with mistakes, as JSON")
    args = ap.parse_args()
    result = score(read(HERE / "sample.jsonl"), read(HERE / "labels.jsonl"), read(args.extracted))
    print(f"{result['rules']} rules, {result['unanswered']} without an answer (left out)")
    for name, f in result["fields"].items():
        print(
            f"{name:19} precision {f['precision']} {f['precision_95']}  recall {f['recall']}"
            f"  ({f['right']} right, {f['wrong']} wrong, {f['missed']} missed)"
        )
    print("join right / checked:", *result["join_right"])
    print("complete claims right / checked:", *result["complete_claims_right"])
    if args.out:
        args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
