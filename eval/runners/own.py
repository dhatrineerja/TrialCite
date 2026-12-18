"""Run the own evaluation set: python -m eval.runners.own --system filter_only|rag.

Writes eval/results/own_v1-<system>-<date>.json. Retrieval only (top k per case);
the per-rule stage is run separately on a sample, to save LLM quota.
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

from db import retrieval as dbr
from db.store import connect
from eval.runners.baseline import filter_only
from matcher.llm import chain_from_env
from matcher.patient import parse_patient

CASES = Path("eval/datasets/own_v1/cases.jsonl")
CACHE = Path("data/llm-cache.sqlite")


def load_cases(path: Path = CASES) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def parser_check(expected: dict[str, Any], got: dict[str, Any]) -> dict[str, bool]:
    """Does the parsed patient match the case's expected fields?"""

    def same(a: Any, b: Any) -> bool:
        if a is None or b is None:
            return a is None and b is None
        return str(a).strip().lower() == str(b).strip().lower()

    return {
        "age": same(expected["age"], got["age"] if got["age"] is None else int(got["age"])),
        "sex": same(expected["sex"], got["sex"]),
        "city": same(expected["city"], got["city"]),
        "missing": sorted(expected["missing"]) == sorted(got["missing"]),
    }


def main(argv: list[str] | None = None) -> int:
    from ingest.__main__ import git_sha, load_dotenv

    ap = argparse.ArgumentParser(prog="python -m eval.runners.own")
    ap.add_argument("--system", choices=["filter_only", "rag"], required=True)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--area", default="breast cancer")
    ap.add_argument("--out", type=Path, default=Path("eval/results"))
    args = ap.parse_args(argv)
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2

    cases = load_cases()
    llm = chain_from_env(None, CACHE) if args.system == "rag" else None
    embedder = None
    if args.system == "rag":
        from retrieval.embed import FastEmbedder

        embedder = FastEmbedder()
    rows: list[dict[str, Any]] = []
    with connect(url) as conn:
        conn.autocommit = True
        for case in cases:
            t0 = time.monotonic()
            row: dict[str, Any] = {"case": case["id"], "category": case["category"]}
            if args.system == "filter_only":
                fields, n, ranked = filter_only(conn, case["text"], args.area, args.k)
                row["fields"] = {"age": fields.age, "sex": fields.sex}
                row["n_after_filters"] = n
                hits: list[dict[str, Any]] = [{"nct_id": nid, "score": s} for nid, s in ranked]
            else:
                from retrieval.search import Filters, search

                assert llm is not None and embedder is not None
                p = parse_patient(case["text"], llm)
                got = {
                    "age": p.age,
                    "sex": p.sex,
                    "city": p.city,
                    "region": p.region,
                    "country": p.country,
                    "condition": p.condition,
                    "stage": p.stage,
                    "missing": p.missing,
                    "dropped": list(p.dropped),
                }
                row["fields"] = got
                row["parser_check"] = parser_check(case["expected"], got)
                f = Filters(
                    area=args.area,
                    age=p.age,
                    sex=p.sex.upper() if p.sex else None,
                    city=p.city,
                    region=p.region,
                    country=p.country,
                )
                res = search(conn, p.search_text(), f, embedder, k=args.k)
                row["n_after_filters"] = res.n_after_filters
                row["notes"] = res.notes
                row["query"] = p.search_text()
                hits = [
                    {
                        "nct_id": h.nct_id,
                        "score": h.score,
                        "keyword_rank": h.keyword_rank,
                        "vector_rank": h.vector_rank,
                        "distance_rank": h.distance_rank,
                        "nearest_km": h.nearest_km,
                    }
                    for h in res.hits
                ]
            hashes = dbr.content_hashes(conn, [h["nct_id"] for h in hits])
            for h in hits:
                h["content_hash"] = hashes[h["nct_id"]]
            row["hits"] = hits
            row["seconds"] = round(time.monotonic() - t0, 2)
            rows.append(row)
            print(f"{case['id']}: {len(hits)} hits, {row['n_after_filters']} after filters")

    calls = llm.log if llm else []
    secs = sorted(r["seconds"] for r in rows)
    result = {
        "set": "own_v1",
        "system": args.system,
        "index": "live",
        "area": args.area,
        "k": args.k,
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "filters_off": ["distance"] if args.system == "filter_only" else [],
        "llm_calls": len(calls),
        "llm_calls_cached": sum(1 for c in calls if c["cached"]),
        "llm_models": sorted({c["model"] for c in calls}),
        "input_tokens": sum(c["input_tokens"] or 0 for c in calls if not c["cached"]),
        "output_tokens": sum(c["output_tokens"] or 0 for c in calls if not c["cached"]),
        "latency_s": {"p50": secs[len(secs) // 2], "p95": secs[int(len(secs) * 0.95) - 1]},
        "cases": rows,
    }
    if args.system == "rag":
        checks = [r["parser_check"] for r in rows]
        result["parser_accuracy"] = {
            k: round(sum(c[k] for c in checks) / len(checks), 3) for k in checks[0]
        }
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"own_v1-{args.system}-{datetime.now(UTC):%Y-%m-%d}.json"
    path.write_text(json.dumps(result, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"wrote {path}")
    if "parser_accuracy" in result:
        print("parser accuracy:", result["parser_accuracy"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
