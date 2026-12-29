"""Load a finished extraction run into the index.

python -m extract.load data/extract/extracted.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from extract.fields import EXTRACT_VERSION


def read_results(path: Path) -> list[dict[str, Any]]:
    # not splitlines(): trial text can hold other line-separator characters
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x.strip()]
    versions = {r["version"] for r in rows}
    if versions != {EXTRACT_VERSION}:
        raise ValueError(f"file has versions {sorted(versions)}, code is at {EXTRACT_VERSION}")
    if len({r["model"] for r in rows}) != 1:
        raise ValueError("file mixes answers from several models")
    return rows


def main() -> int:
    from db.facts import load_facts
    from db.store import apply_schema, connect
    from ingest.__main__ import load_dotenv

    ap = argparse.ArgumentParser(description="Load extracted rule facts into the index.")
    ap.add_argument("file", type=Path)
    rows = read_results(ap.parse_args().file)
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL must be set", file=sys.stderr)
        return 2
    with connect(url) as conn:
        apply_schema(conn)
        counts = load_facts(conn, rows)
    print(", ".join(f"{k}: {v}" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
