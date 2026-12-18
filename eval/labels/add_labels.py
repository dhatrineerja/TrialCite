"""Append trial labels: python -m eval.labels.add_labels --labeller NAME < labels.txt

Input lines: `NCT_ID CASE=GRADE CASE=GRADE ... # optional note`. A grade may carry
a per-case note as `CASE=GRADE:short_note_without_spaces`. Every (case, trial) must
be in the pool; the trial's content hash comes from the pool file. Labels are
appended, never edited (GUIDE.md, Section 7).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

POOL = Path("eval/labels/own_v1/pool.jsonl")
OUT = Path("eval/labels/own_v1/trials.jsonl")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labeller", required=True)
    args = ap.parse_args()
    pool = {}
    with POOL.open(encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            pool[(e["case"], e["nct_id"])] = e["content_hash"]
    today = datetime.now(UTC).date().isoformat()
    rows = []
    for raw in sys.stdin:
        body, _, note = raw.partition("#")
        parts = body.split()
        if not parts:
            continue
        nct, pairs = parts[0], parts[1:]
        for p in pairs:
            case, _, rest = p.partition("=")
            grade_s, _, case_note = rest.partition(":")
            grade = int(grade_s)
            if grade not in (0, 1, 2):
                raise SystemExit(f"bad grade in {p}")
            if (case, nct) not in pool:
                raise SystemExit(f"{case} {nct} is not in the pool")
            text = "; ".join(x for x in (case_note.replace("_", " "), note.strip()) if x)
            rows.append(
                {
                    "case": case,
                    "nct_id": nct,
                    "grade": grade,
                    "content_hash": pool[(case, nct)],
                    "labeller": args.labeller,
                    "date": today,
                    "note": text,
                }
            )
    with OUT.open("a", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(f"added {len(rows)} labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
