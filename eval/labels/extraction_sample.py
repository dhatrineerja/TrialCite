"""Pick the rules used to check extraction quality (Stage 4), before any model output exists.

    python -m eval.labels.extraction_sample

25 random rules per field, from rules whose words suggest that field, plus 25 rules
the job skips (to catch facts the word filter misses): 150 distinct rules, fixed seed.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from extract.export import read_rows
from extract.fields import FIELDS, cues
from extract.job import with_parents

OUT = Path("eval/labels/extract_v1/sample.jsonl")
SEED = 20261229
PER_GROUP = 25
KEEP = ("rule_id", "nct_id", "content_hash", "ordinal", "section", "parent", "text")


def pick(rules: list[dict[str, Any]], per_group: int = PER_GROUP) -> list[dict[str, Any]]:
    rng = random.Random(SEED)
    taken: set[str] = set()
    out: list[dict[str, Any]] = []
    found = [(r, cues(r["text"])) for r in rules]
    for group in (*FIELDS, "skipped"):
        pool = [
            r
            for r, c in found
            if r["rule_id"] not in taken and (group in c if group != "skipped" else not c)
        ]
        for r in rng.sample(pool, min(per_group, len(pool))):
            taken.add(r["rule_id"])
            out.append({"group": group, **{k: r[k] for k in KEEP}})
    return out


def main() -> int:
    if OUT.exists():
        print(f"{OUT} exists; the sample is frozen")
        return 1
    rows = pick(with_parents(read_rows()))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} rules -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
