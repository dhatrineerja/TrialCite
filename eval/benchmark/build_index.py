"""Build the benchmark index (ADR-0010): python -m eval.benchmark.build_index [--load] [--embed].

--load   parse the five snapshot zips and store trials and rules in BENCH_DATABASE_URL
--embed  embed chunks with the live index's model (resumable; ~6 hours on a laptop CPU)
--check  count trials, compare with the expected corpus size, and list judged trials
         that are missing (always runs at the end)

Never touches DATABASE_URL: the benchmark can't mix with the live index.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg

from db.store import apply_schema, connect, upsert_batch
from eval.benchmark.download import DEST, PART
from eval.benchmark.snapshot import iter_zip, parse_xml
from ingest.criteria import Rule, split_criteria
from ingest.parse import Trial

AREA = "trec_2021"
EXPECTED_TRIALS = (375_580, 375_581)  # ir_datasets; the 2022 overview paper
REPORT = Path("docs/ingest/bench-2021-build.json")


def load(conn: psycopg.Connection[Any], batch_size: int = 500) -> dict[str, Any]:
    counts = {"files": 0, "parsed": 0, "failed": 0, "no_criteria": 0, "rules": 0}
    counts |= {"new": 0, "changed": 0, "unchanged": 0}
    failures: list[dict[str, str]] = []
    batch: list[tuple[Trial, list[Rule]]] = []

    def flush() -> None:
        for outcome in upsert_batch(conn, batch, AREA).values():
            counts[outcome] += 1
        batch.clear()

    t0 = time.monotonic()
    for i in range(1, 6):
        for name, data in iter_zip(DEST / PART.format(i)):
            counts["files"] += 1
            try:
                trial = parse_xml(data)
                rules = split_criteria(trial.nct_id, trial.criteria_text)
            except Exception as e:  # noqa: BLE001 - logged and counted, never silent
                counts["failed"] += 1
                failures.append({"file": name, "error": f"{type(e).__name__}: {e}"[:200]})
                continue
            counts["parsed"] += 1
            counts["no_criteria"] += not trial.criteria_text.strip()
            counts["rules"] += len(rules)
            batch.append((trial, rules))
            if len(batch) >= batch_size:
                flush()
            if counts["files"] % 20_000 == 0:
                print(f"{counts['files']} files, {time.monotonic() - t0:.0f} s", flush=True)
        print(f"part {i} done: {counts['files']} files so far", flush=True)
    flush()
    counts["seconds"] = round(time.monotonic() - t0)
    return {"counts": counts, "failures": failures}


def judged_ids() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for year in ("2021", "2022"):
        ids = set()
        with (DEST / f"qrels{year}.txt").open(encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) == 4:
                    ids.add(parts[2])
        out[year] = ids
    return out


def check(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    stored = {r[0] for r in conn.execute("SELECT nct_id FROM trial_areas WHERE area = %s", (AREA,))}
    row = conn.execute(
        """SELECT (SELECT count(*) FROM rules r JOIN trial_areas a USING (nct_id)
                   WHERE a.area = %(a)s),
                  (SELECT count(DISTINCT c.nct_id) FROM trial_chunks c
                   JOIN trial_areas a USING (nct_id) WHERE a.area = %(a)s),
                  pg_database_size(current_database())""",
        {"a": AREA},
    ).fetchone()
    assert row is not None
    missing = {y: sorted(ids - stored) for y, ids in judged_ids().items()}
    return {
        "trials": len(stored),
        "expected": list(EXPECTED_TRIALS),
        "matches_expected": len(stored) in EXPECTED_TRIALS,
        "rules": row[0],
        "trials_embedded": row[1],
        "database_bytes": row[2],
        "judged_missing": {y: {"count": len(v), "ids": v[:50]} for y, v in missing.items()},
    }


def main(argv: list[str] | None = None) -> int:
    from ingest.__main__ import load_dotenv

    ap = argparse.ArgumentParser(prog="python -m eval.benchmark.build_index")
    ap.add_argument("--load", action="store_true")
    ap.add_argument("--embed", action="store_true")
    args = ap.parse_args(argv)
    load_dotenv()
    url = os.environ.get("BENCH_DATABASE_URL")
    if not url:
        print("BENCH_DATABASE_URL is not set (see ADR-0010)", file=sys.stderr)
        return 2
    report: dict[str, Any] = {}
    if REPORT.exists():
        report = json.loads(REPORT.read_text(encoding="utf-8"))
    with connect(url) as conn:
        conn.autocommit = True
        apply_schema(conn)
        if args.load:
            result = load(conn)
            report["load"] = {"date": datetime.now(UTC).isoformat(timespec="seconds")}
            report["load"] |= result["counts"]
            report["load"]["failures"] = result["failures"][:100]
        if args.embed:
            from retrieval.embed import FastEmbedder
            from retrieval.index import build_index, chunk_storage

            t0 = time.monotonic()
            counts = build_index(conn, AREA, FastEmbedder(), batch_trials=200, log=print)
            report["embed"] = {
                "date": datetime.now(UTC).isoformat(timespec="seconds"),
                **counts,
                "seconds": round(time.monotonic() - t0),
                "storage": chunk_storage(conn),
            }
        report["check"] = check(conn)
    REPORT.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    print(json.dumps(report["check"] | {"judged_missing": "see report"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
