"""Run a system on the TREC Clinical Trials topics against the 2021 snapshot index.

    python -m eval.benchmark.run --year 2021 --system keyword|rag [--topics 1,2,3]

Per ADR-0010 the recruiting and location filters are off (the qrels judge trials
of every status, and topics carry no place); age and sex limits stay on in the
rag system because they are eligibility. LLM calls use the offline chain
(ADR-0012: Gemma 4 31B, then Flash Lite) with a cache of their own.

Topics are written to a resumable progress file as they finish; a re-run skips
done topics. Output: a TREC run file and a JSON summary with the measures.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BENCH = Path("data/bench")
AREA = "trec_2021"
CACHE = Path("data/llm-cache-offline.sqlite")
DEPTH = 100


def load_topics(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    topics = {
        m.group(1): " ".join(m.group(2).split())
        for m in re.finditer(r'<topic number="(\d+)">(.*?)</topic>', text, re.S)
    }
    if not topics:
        raise ValueError(f"no topics in {path}")
    return topics


def load_qrels(path: Path) -> dict[str, dict[str, int]]:
    """topic -> nct_id -> grade (2 eligible, 1 excluded, 0 not relevant)."""
    out: dict[str, dict[str, int]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 4:
            out.setdefault(parts[0], {})[parts[2]] = int(parts[3])
    return out


def measures(run: dict[str, list[str]], qrels: dict[str, dict[str, int]]) -> dict[str, float]:
    import ir_measures
    from ir_measures import Judged, P, Qrel, R, ScoredDoc, nDCG

    qs = [Qrel(t, n, g) for t, d in qrels.items() if t in run for n, g in d.items()]
    docs = [
        ScoredDoc(t, n, float(len(ranked) - i))
        for t, ranked in run.items()
        for i, n in enumerate(ranked)
    ]
    # rel=2 counts eligible trials as relevant (the main figure); rel=1 also counts
    # excluded ones (the second figure PLAN Stage 3b asks for).
    wanted = [
        nDCG @ 10,
        P(rel=2) @ 10,
        R(rel=2) @ 10,
        R(rel=2) @ 50,
        R(rel=2) @ 100,
        P(rel=1) @ 10,
        R(rel=1) @ 50,
        Judged @ 10,
    ]
    agg = ir_measures.calc_aggregate(wanted, qs, docs)
    return {str(m): round(float(v), 4) for m, v in agg.items()}


def excluded_at_10(run: dict[str, list[str]], qrels: dict[str, dict[str, int]]) -> float:
    """Share of the top 10 that the judges marked excluded (grade 1), over topics."""
    shares = [sum(qrels.get(t, {}).get(n) == 1 for n in r[:10]) / 10 for t, r in run.items()]
    return round(sum(shares) / len(shares), 4) if shares else float("nan")


def rank_topic(
    conn: Any, system: str, text: str, llm: Any, embedder: Any
) -> tuple[list[str], dict[str, Any]]:
    from db import retrieval as dbr

    if system == "keyword":
        ids = sorted(dbr.filtered_trials(conn, AREA, None, None, None, statuses=None))
        return [n for n, _ in dbr.keyword_rank(conn, ids, text, DEPTH)], {}
    from matcher.patient import parse_patient
    from retrieval.search import Filters, search

    p = parse_patient(text, llm)
    f = Filters(area=AREA, age=p.age, sex=p.sex.upper() if p.sex else None, statuses=None)
    res = search(conn, p.search_text(), f, embedder, k=DEPTH)
    info = {
        "fields": {"age": p.age, "sex": p.sex, "condition": p.condition, "stage": p.stage},
        "query": p.search_text(),
        "n_after_filters": res.n_after_filters,
    }
    return [h.nct_id for h in res.hits], info


def main(argv: list[str] | None = None) -> int:
    from ingest.__main__ import git_sha, load_dotenv

    ap = argparse.ArgumentParser(prog="python -m eval.benchmark.run")
    ap.add_argument("--year", choices=["2021", "2022"], required=True)
    ap.add_argument("--system", choices=["keyword", "rag"], required=True)
    ap.add_argument("--topics", default=None, help="comma-separated topic numbers (a sample)")
    ap.add_argument("--out", type=Path, default=Path("eval/results"))
    args = ap.parse_args(argv)
    load_dotenv()
    url = os.environ.get("BENCH_DATABASE_URL")
    if not url:
        print("BENCH_DATABASE_URL is not set", file=sys.stderr)
        return 2

    topics = load_topics(BENCH / f"topics{args.year}.xml")
    qrels = load_qrels(BENCH / f"qrels{args.year}.txt")
    if args.topics:
        keep = set(args.topics.split(","))
        topics = {t: x for t, x in topics.items() if t in keep}
    args.out.mkdir(parents=True, exist_ok=True)
    stem = f"trec{args.year}-{args.system}" + ("-sample" if args.topics else "")
    progress = args.out / f"{stem}.progress.jsonl"
    done: dict[str, dict[str, Any]] = {}
    if progress.exists():
        for line in progress.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done[row["topic"]] = row

    llm = embedder = None
    if args.system == "rag":
        from matcher.llm import offline_chain
        from retrieval.embed import FastEmbedder

        llm, embedder = offline_chain(CACHE), FastEmbedder()

    from db.store import connect

    with connect(url) as conn, progress.open("a", encoding="utf-8") as log:
        conn.autocommit = True
        for t, text in topics.items():
            if t in done:
                continue
            t0 = time.monotonic()
            ranked, info = rank_topic(conn, args.system, text, llm, embedder)
            row = {"topic": t, "ranked": ranked, "seconds": round(time.monotonic() - t0, 2), **info}
            log.write(json.dumps(row) + "\n")
            log.flush()
            done[t] = row
            print(f"topic {t}: {len(ranked)} trials, {row['seconds']} s")

    run = {t: done[t]["ranked"] for t in topics if t in done}
    trec = args.out / f"{stem}.run"
    with trec.open("w", encoding="utf-8") as f:
        for t, ranked in run.items():
            for i, n in enumerate(ranked, start=1):
                f.write(f"{t} Q0 {n} {i} {DEPTH + 1 - i} trialcite-{args.system}\n")
    secs = sorted(done[t]["seconds"] for t in run)
    calls = llm.log if llm else []
    summary = {
        "benchmark": f"TREC CT {args.year}",
        "system": args.system,
        "index": "bench_2021",
        "design": "ADR-0010 option A: full 2021-04-27 snapshot, local Docker Postgres",
        "split": "dev" if args.year == "2021" else "test (held out)",
        "filters_off": ["recruiting status", "location"],
        "topics": len(run),
        "depth": DEPTH,
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "measures": measures(run, qrels),
        "excluded@10": excluded_at_10(run, qrels),
        "latency_s": {"p50": secs[len(secs) // 2], "p95": secs[max(0, int(len(secs) * 0.95) - 1)]}
        if secs
        else None,
        "llm_calls_this_session": len(calls),
        "llm_models": sorted({c["model"] for c in calls}),
        "input_tokens": sum(c["input_tokens"] or 0 for c in calls if not c["cached"]),
        "output_tokens": sum(c["output_tokens"] or 0 for c in calls if not c["cached"]),
        # Every model in the offline chain is on a free tier (ADR-0012).
        "estimated_cost_usd": 0.0,
        "cost_basis": "free tiers (Gemini API, Gemma 4 / Flash Lite); no paid calls",
    }
    path = args.out / f"{stem}-{datetime.now(UTC):%Y-%m-%d}.json"
    path.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary["measures"]), "excluded@10", summary["excluded@10"])
    print(f"wrote {path} and {trec}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
