"""Ingest recruiting trials for one area into Postgres.

    python -m ingest --area "breast cancer" --report docs/ingest/2026-12-18-breast-cancer.json

The database URL comes from DATABASE_URL, in the environment or in a .env file
in the current folder (never committed). With --no-db the trials are only
fetched, parsed and split, and the summary is printed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from db import store
from ingest.criteria import Rule, split_criteria
from ingest.ctgov import data_timestamp, iter_studies
from ingest.parse import Trial, parse_study

# Bytes for one 384-dim float32 pgvector value (4 bytes a dim + 8 header).
VECTOR_BYTES = 384 * 4 + 8
# Recruiting trials counted on 18 Dec 2026, for ADR-0001's widening levels.
SCOPE_COUNTS = {"all cancer (level 2)": 18_927, "everything recruiting (level 4)": 65_331}
NEON_FREE_BYTES = 1024**3


def load_dotenv(path: Path = Path(".env")) -> None:
    """Read KEY=VALUE lines into the environment, without overriding it."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def git_sha() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip() or None


def projections(storage: dict[str, Any]) -> dict[str, Any]:
    """Project wider scopes from measured bytes per trial (ADR-0001 levels)."""
    n = storage["counts"]["trials"]
    if not n:
        return {}
    per_trial = storage["tables_total_bytes"] / n
    rules_per_trial = storage["counts"]["rules"] / n
    vec_per_trial = rules_per_trial * VECTOR_BYTES
    out: dict[str, Any] = {
        "measured_bytes_per_trial": round(per_trial),
        "rules_per_trial": round(rules_per_trial, 1),
        "estimated_vector_bytes_per_trial_one_per_rule": round(vec_per_trial),
        "note": (
            "Text and keyword index are measured. Vectors are estimates (Stage 2 measures"
            " them): one 384-dim float32 vector per rule, and an HNSW index taken as 1-2x"
            " the vectors."
        ),
        "scopes": {},
    }
    for name, count in {"this area": n, **SCOPE_COUNTS}.items():
        base = per_trial * count
        low = base + vec_per_trial * count * 2
        high = base + vec_per_trial * count * 3
        out["scopes"][name] = {
            "trials": count,
            "text_and_keyword_mb": round(base / 1e6, 1),
            "with_rule_vectors_mb": [round(low / 1e6), round(high / 1e6)],
            "fits_neon_free_1gb_without_vectors": base < NEON_FREE_BYTES,
        }
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ingest", description=__doc__)
    ap.add_argument("--area", required=True, help='condition query, e.g. "breast cancer"')
    ap.add_argument("--status", default="RECRUITING")
    ap.add_argument("--limit", type=int, default=None, help="stop after N trials (testing)")
    ap.add_argument("--no-db", action="store_true", help="fetch and split only")
    ap.add_argument("--report", type=Path, default=None, help="write a JSON report here")
    ap.add_argument("--batch-size", type=int, default=200, help="trials per transaction")
    args = ap.parse_args(argv)

    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not args.no_db and not url:
        print("DATABASE_URL is not set (environment or .env). Use --no-db to skip.")
        return 2

    started = datetime.now(UTC)
    t0 = time.time()
    ts = data_timestamp()
    total: list[int] = []
    counts = {"fetched": 0, "new": 0, "changed": 0, "unchanged": 0, "rules": 0}
    sections = {"inclusion": 0, "exclusion": 0, "unspecified": 0}
    no_rules: list[str] = []

    conn = None
    run_id = None
    batch: list[tuple[Trial, list[Rule]]] = []

    def flush() -> None:
        if conn is not None and batch:
            for status in store.upsert_batch(conn, batch, args.area).values():
                counts[status] += 1
        batch.clear()

    if not args.no_db:
        conn = store.connect(url or "")
        store.apply_schema(conn)
        run_id = store.start_run(conn, args.area, ts)

    for study in iter_studies(args.area, args.status, limit=args.limit, on_total=total.append):
        trial = parse_study(study)
        rules = split_criteria(trial.nct_id, trial.criteria_text)
        counts["fetched"] += 1
        counts["rules"] += len(rules)
        for r in rules:
            sections[r.section] += 1
        if not rules:
            no_rules.append(trial.nct_id)
        batch.append((trial, rules))
        if len(batch) >= args.batch_size:
            flush()
        if counts["fetched"] % 250 == 0:
            print(f"  {counts['fetched']} / {total[0] if total else '?'} trials", flush=True)

    flush()

    report: dict[str, Any] = {
        "area": args.area,
        "status_filter": args.status,
        "query": {"query.cond": args.area, "filter.overallStatus": args.status},
        "started_at": started.isoformat(timespec="seconds"),
        "duration_s": round(time.time() - t0, 1),
        "git_sha": git_sha(),
        "ctgov_data_timestamp": ts,
        "api_total_count": total[0] if total else None,
        "counts": counts,
        "rule_sections": sections,
        "trials_without_rules": no_rules,
    }
    if conn is not None and run_id is not None:
        report["not_seen_this_run"] = store.finish_run(conn, run_id, counts)
        storage = store.storage_report(conn)
        report["storage"] = storage
        report["projections"] = projections(storage)
        conn.close()

    text = json.dumps(report, indent=2, ensure_ascii=False)
    print(text)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
