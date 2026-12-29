"""Export the live index's rules to one local file for the Kaggle extraction job.

    python -m extract.export            writes data/extract/rules.jsonl.gz

The file holds public ClinicalTrials.gov text only: no patient text, no contact
details and no credentials, so it can be uploaded as a Kaggle dataset. The
notebook never talks to our database. Reads go over several connections because
a single one can be slow from far away.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

OUT = Path("data/extract/rules.jsonl.gz")
PARTS = 6
FIELDS = (
    "rule_id",
    "nct_id",
    "content_hash",
    "ordinal",
    "section",
    "depth",
    "parent_ordinal",
    "group_label",
    "text",
)

_SQL = """SELECT r.rule_id, r.nct_id, t.content_hash, r.ordinal, r.section, r.depth,
                 p.ordinal, r.group_label, r.text
          FROM rules r
          JOIN trials t ON t.nct_id = r.nct_id
          LEFT JOIN rules p ON p.rule_id = r.parent_rule_id
          WHERE mod(abs(hashtext(r.nct_id)::bigint), %s) = %s"""


def read_part(url: str, part: int, parts: int = PARTS) -> list[dict[str, Any]]:
    from db.store import connect

    with connect(url) as conn:
        rows = conn.execute(_SQL, (parts, part)).fetchall()
    return [dict(zip(FIELDS, r, strict=True)) for r in rows]


def write_rows(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    """Write rows sorted by trial and rule, through a temporary file."""
    ordered = sorted(rows, key=lambda r: (r["nct_id"], r["ordinal"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", newline="\n") as f:
        for r in ordered:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(path)
    return len(ordered)


def read_rows(path: Path = OUT) -> list[dict[str, Any]]:
    data = path.read_bytes()
    if data[:2] == b"\x1f\x8b":  # Kaggle may unpack the .gz on upload
        data = gzip.decompress(data)
    return [json.loads(line) for line in data.decode("utf-8").split("\n") if line]


def main(argv: list[str] | None = None) -> int:
    from db.store import connect
    from ingest.__main__ import load_dotenv

    ap = argparse.ArgumentParser(prog="python -m extract.export")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    with connect(url) as conn:
        row = conn.execute("SELECT count(*) FROM rules").fetchone()
    expected = int(row[0]) if row else 0
    with ThreadPoolExecutor(max_workers=PARTS) as pool:
        parts = list(pool.map(lambda p: read_part(url, p), range(PARTS)))
    n = write_rows(args.out, [r for part in parts for r in part])
    print(f"{n} rules from {len({r['nct_id'] for p in parts for r in p})} trials -> {args.out}")
    if n != expected:
        print(f"expected {expected} rules", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
