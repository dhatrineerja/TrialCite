"""Score own-set runs against the pooled labels.

Usage: python -m eval.runners.score eval/results/own_v1-rag-2026-12-18.json [...]

Grades (eval/labels/GUIDE.md): 2 eligible, 1 excluded, 0 not relevant.
- P@10: share of the top 10 that are eligible (grade 2).
- NDCG@10: gain = grade, ideal order built from every label for the case.
- Recall@10: eligible trials found in the top 10 / eligible trials in the pool.
  The pool is the union of the systems' top 10s, so this is pooled recall:
  it says how much of what *any* system found, this system found.
- Excluded@10: share of the top 10 that a clear rule rules out (grade 1).
Unjudged hits count as 0 and are reported. A hit whose content hash differs
from the labelled one is reported as stale (the trial changed since labelling).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

LABELS = Path("eval/labels/own_v1/trials.jsonl")
K = 10


@dataclass(frozen=True)
class Label:
    grade: int
    content_hash: str


def load_labels(path: Path = LABELS) -> dict[str, dict[str, Label]]:
    """case -> nct_id -> latest label (file is append-only, so last wins)."""
    out: dict[str, dict[str, Label]] = defaultdict(dict)
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                out[d["case"]][d["nct_id"]] = Label(int(d["grade"]), d["content_hash"])
    return dict(out)


def dcg(gains: list[int]) -> float:
    return sum(g / math.log2(i + 2) for i, g in enumerate(gains))


def score_case(ranked: list[str], labels: dict[str, Label], k: int = K) -> dict[str, float]:
    top = ranked[:k]
    grades = [labels[n].grade if n in labels else 0 for n in top]
    eligible = sum(1 for lab in labels.values() if lab.grade == 2)
    ideal = sorted((lab.grade for lab in labels.values()), reverse=True)[:k]
    idcg = dcg(ideal)
    return {
        "p10": sum(g == 2 for g in grades) / k,
        "ndcg10": dcg(grades) / idcg if idcg else 0.0,
        "recall10": sum(g == 2 for g in grades) / eligible if eligible else math.nan,
        "excluded10": sum(g == 1 for g in grades) / k,
        "unjudged": float(sum(n not in labels for n in top)),
    }


def mean(xs: list[float]) -> float:
    xs = [x for x in xs if not math.isnan(x)]
    return sum(xs) / len(xs) if xs else math.nan


def score_run(run: dict[str, Any], labels: dict[str, dict[str, Label]]) -> dict[str, Any]:
    per_case: dict[str, dict[str, float]] = {}
    by_cat: dict[str, list[str]] = defaultdict(list)
    stale: list[str] = []
    for c in run["cases"]:
        case_labels = labels.get(c["case"], {})
        ranked = [h["nct_id"] for h in c["hits"]]
        for h in c["hits"][:K]:
            lab = case_labels.get(h["nct_id"])
            if lab and h.get("content_hash") and h["content_hash"] != lab.content_hash:
                stale.append(f"{c['case']} {h['nct_id']}")
        per_case[c["case"]] = score_case(ranked, case_labels)
        by_cat[c["category"]].append(c["case"])
    metrics = list(next(iter(per_case.values())).keys())
    overall = {m: mean([s[m] for s in per_case.values()]) for m in metrics}
    categories = {
        cat: {m: mean([per_case[i][m] for i in ids]) for m in metrics} | {"n": len(ids)}
        for cat, ids in sorted(by_cat.items())
    }
    return {
        "system": run["system"],
        "run_date": run["date"],
        "n_cases": len(per_case),
        "overall": overall,
        "by_category": categories,
        "per_case": per_case,
        "stale_hits": stale,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    labels = load_labels()
    results = [score_run(json.loads(p.read_text(encoding="utf-8")), labels) for p in args.runs]
    cols = ["p10", "ndcg10", "recall10", "excluded10", "unjudged"]
    print(f"{'system':<12}{'group':<12}" + "".join(f"{c:>11}" for c in cols))
    for r in results:
        rows = [("all", r["overall"])] + list(r["by_category"].items())
        for name, vals in rows:
            print(f"{r['system']:<12}{name:<12}" + "".join(f"{vals[c]:>11.3f}" for c in cols))
        if r["stale_hits"]:
            print(f"  {len(r['stale_hits'])} stale hits: trial text changed since labelling")
    out = args.out or Path(f"eval/results/own_v1-scores-{date.today().isoformat()}.json")
    report = {"k": K, "labels": str(LABELS), "runs": results}
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
