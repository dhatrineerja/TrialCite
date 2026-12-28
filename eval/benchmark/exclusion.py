"""Exclusion check on the TREC benchmark (PLAN Stage 3b): does the matcher catch the
trials the judges graded excluded?

    python -m eval.benchmark.exclusion --year 2021 [--per-grade 3] [--score]

From each topic's fixed-RAG top 10 (eval/results/trec<year>-rag.progress.jsonl) it
takes up to `--per-grade` trials graded 1 (excluded) and as many graded 2 (eligible),
picked at random with a fixed seed, and runs the per-trial verdict step on each with
the offline LLM chain. Grade 1 tests the claim directly: a good matcher flags them
"conflict". Grade 2 gives the false-alarm rate. One line per trial is appended to
eval/results/trec<year>-exclusion.jsonl; re-runs skip done pairs and LLM answers are
cached. --score only summarises what is there.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from eval.benchmark.run import BENCH, CACHE, load_qrels, load_topics

SEED = 20261219
WAITS = 144  # busy free API (HTTP 503) can last hours: wait up to ~12 h per trial
WAIT_S = 300


def sample(
    ranked: dict[str, list[str]], qrels: dict[str, dict[str, int]], per_grade: int
) -> list[tuple[str, str, int]]:
    """(topic, nct_id, grade): up to per_grade trials of grade 1 and of grade 2 per topic."""
    picks = []
    for topic, ids in ranked.items():
        judged = qrels.get(topic, {})
        rng = random.Random(f"{SEED}-{topic}")
        for grade in (1, 2):
            pool = [n for n in ids[:10] if judged.get(n) == grade]
            for n in rng.sample(pool, min(per_grade, len(pool))):
                picks.append((topic, n, grade))
    return picks


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Conflict rate by grade, plus how often an exclusion rule was judged met."""
    out: dict[str, Any] = {}
    for grade, name in ((1, "excluded"), (2, "eligible")):
        g = [r for r in rows if r["grade"] == grade and not r["error"]]
        if not g:
            continue
        out[f"grade {grade} ({name})"] = {
            "trials": len(g),
            "flagged_conflict": round(sum(r["status"] == "conflict" for r in g) / len(g), 4),
            "an_exclusion_rule_met": round(
                sum(
                    any(v["section"] == "exclusion" and v["verdict"] == "met" for v in r["rules"])
                    for r in g
                )
                / len(g),
                4,
            ),
            "status": dict(Counter(r["status"] for r in g)),
        }
    out["errors"] = sum(1 for r in rows if r["error"])
    out["models"] = dict(Counter(r["model"] for r in rows))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.benchmark.exclusion")
    ap.add_argument("--year", choices=["2021", "2022"], required=True)
    ap.add_argument("--per-grade", type=int, default=3)
    ap.add_argument("--score", action="store_true", help="only summarise existing results")
    ap.add_argument("--out", type=Path, default=Path("eval/results"))
    args = ap.parse_args(argv)
    path = args.out / f"trec{args.year}-exclusion.jsonl"
    rows = (
        [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
        if path.exists()
        else []
    )
    if not args.score:
        rc = judge(args, path, {(r["topic"], r["nct_id"]) for r in rows})
        if rc:
            return rc
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    summary = {"benchmark": f"TREC CT {args.year}", "index": "bench_2021", **score(rows)}
    (args.out / f"trec{args.year}-exclusion-scores.json").write_text(
        json.dumps(summary, indent=1) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=1))
    return 0


def judge(args: argparse.Namespace, path: Path, done: set[tuple[str, str]]) -> int:
    from db import retrieval as dbr
    from db.store import connect
    from ingest.__main__ import load_dotenv
    from matcher.llm import AllProvidersFailed, offline_chain
    from matcher.verdicts import match_trial

    load_dotenv()
    url = os.environ.get("BENCH_DATABASE_URL")
    if not url:
        print("BENCH_DATABASE_URL is not set", file=sys.stderr)
        return 2
    progress = args.out / f"trec{args.year}-rag.progress.jsonl"
    if not progress.exists():
        print(f"{progress} not found: run the rag system first", file=sys.stderr)
        return 2
    ranked = {
        d["topic"]: d["ranked"]
        for d in map(json.loads, progress.read_text(encoding="utf-8").splitlines())
    }
    topics = load_topics(BENCH / f"topics{args.year}.xml")
    qrels = load_qrels(BENCH / f"qrels{args.year}.txt")
    todo = [p for p in sample(ranked, qrels, args.per_grade) if (p[0], p[1]) not in done]
    print(f"{len(todo)} trials to judge ({len(done)} already done)", flush=True)
    llm = offline_chain(CACHE)
    with connect(url) as conn, path.open("a", encoding="utf-8") as out:
        conn.autocommit = True
        details = dbr.trial_details(conn, sorted({p[1] for p in todo}))
        for topic, nct, grade in todo:
            v = None
            for attempt in range(WAITS + 1):
                try:
                    v = match_trial(topics[topic], details[nct], llm)
                    break
                except AllProvidersFailed as e:
                    if "per day" in str(e) or attempt == WAITS:
                        print(f"{topic} {nct}: no model available; stopping, re-run later.\n{e}")
                        return 1
                    print(f"{topic} {nct}: busy or rate limited, waiting {WAIT_S} s", flush=True)
                    time.sleep(WAIT_S)
            assert v is not None
            row = {
                "topic": topic,
                "nct_id": nct,
                "grade": grade,
                "status": v.status,
                "model": v.model,
                "error": v.error,
                "rules": [
                    {
                        "ordinal": rv.rule.ordinal,
                        "section": rv.rule.section,
                        "verdict": rv.checked.verdict,
                        "claimed": rv.checked.claimed,
                    }
                    for rv in v.rules
                ],
            }
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(f"{topic} {nct} (grade {grade}): {v.status}, {v.model}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
