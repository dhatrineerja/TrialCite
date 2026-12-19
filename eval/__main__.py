"""One command per evaluation (PLAN Checkpoint 3): python -m eval own | bench.

    python -m eval own     run filter-only and fixed RAG on the own set, then score both
                           (live index, DATABASE_URL; RAG uses the live LLM chain)
    python -m eval bench   download -> load -> embed -> run -> score on the TREC benchmark
                           (bench_2021 index, BENCH_DATABASE_URL; ADR-0010)

bench options: --steps download,load,embed,run (default all) --years 2021,2022
--systems keyword,rag. Every step can be re-run: downloads resume, loading is skipped
when the index already holds the full snapshot (unless --reload), embedding and
topic runs continue where they stopped. `make own` and `make bench` call these.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

RESULTS = Path("eval/results")
STEPS = ("download", "load", "embed", "run")


def own() -> int:
    from eval.runners import own as own_run
    from eval.runners import score

    paths = []
    for system in ("filter_only", "rag"):
        print(f"== own set: {system}", flush=True)
        if own_run.main(["--system", system]) != 0:
            return 1
        paths.append(RESULTS / f"own_v1-{system}-{datetime.now(UTC):%Y-%m-%d}.json")
    print("== score", flush=True)
    return score.main([str(p) for p in paths])


def _loaded(url: str) -> bool:
    from db.store import connect
    from eval.benchmark.build_index import AREA, EXPECTED_TRIALS

    with connect(url) as conn:
        try:
            row = conn.execute(
                "SELECT count(*) FROM trial_areas WHERE area = %s", (AREA,)
            ).fetchone()
        except Exception:  # schema not there yet: nothing loaded
            return False
    return row is not None and row[0] in EXPECTED_TRIALS


def bench(steps: list[str], years: list[str], systems: list[str], reload: bool) -> int:
    from eval.benchmark import build_index, download, run
    from ingest.__main__ import load_dotenv

    load_dotenv()
    url = os.environ.get("BENCH_DATABASE_URL")
    if not url:
        print("BENCH_DATABASE_URL is not set (see ADR-0010)", file=sys.stderr)
        return 2
    if "download" in steps:
        print("== download", flush=True)
        if download.main() != 0:
            return 1
    build: list[str] = []
    if "load" in steps:
        if reload or not _loaded(url):
            build.append("--load")
        else:
            print("== load: index already holds the full snapshot, skipped", flush=True)
    if "embed" in steps:
        build.append("--embed")
    if build:
        print(f"== build_index {' '.join(build)}", flush=True)
        if build_index.main(build) != 0:
            return 1
    if "run" not in steps:
        return 0
    summaries = []
    for year in years:
        for system in systems:
            print(f"== run {year} {system}", flush=True)
            if run.main(["--year", year, "--system", system]) != 0:
                return 1
            path = RESULTS / f"trec{year}-{system}-{datetime.now(UTC):%Y-%m-%d}.json"
            summaries.append(json.loads(path.read_text(encoding="utf-8")))
    cols = ["nDCG@10", "P(rel=2)@10", "R(rel=2)@100"]
    print(f"\n{'run':<20}" + "".join(f"{c:>14}" for c in cols) + f"{'excluded@10':>14}")
    for s in summaries:
        name = f"{s['benchmark'][-4:]} {s['system']}"
        vals = "".join(f"{s['measures'].get(c, float('nan')):>14.4f}" for c in cols)
        print(f"{name:<20}{vals}{s['excluded@10']:>14.4f}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("own", help="own set: both systems, then scores")
    b = sub.add_parser("bench", help="TREC benchmark: download, build, run, score")
    b.add_argument("--steps", default=",".join(STEPS))
    b.add_argument("--years", default="2021,2022")
    b.add_argument("--systems", default="keyword,rag")
    b.add_argument("--reload", action="store_true", help="load the snapshot even if present")
    args = ap.parse_args(argv)
    if args.command == "own":
        return own()
    steps = args.steps.split(",")
    unknown = set(steps) - set(STEPS)
    if unknown:
        ap.error(f"unknown steps: {', '.join(sorted(unknown))}")
    return bench(steps, args.years.split(","), args.systems.split(","), args.reload)


if __name__ == "__main__":
    raise SystemExit(main())
