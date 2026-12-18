"""Run per-rule verdicts on the rule-label sample (eval/labels/GUIDE.md, Section 5).

    python -m eval.runners.verdict_sample eval/results/own_v1-rag-2026-12-18.json

Picks `--per-case` trials at random (fixed seed) from each case's RAG top 5,
runs the live verdict step on each, and appends one line per trial to
eval/results/own_v1-verdicts.jsonl. Resumable: done (case, trial) pairs are
skipped, and LLM answers are cached.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Any

from eval.runners.own import CACHE, load_cases

OUT = Path("eval/results/own_v1-verdicts.jsonl")
SEED = 20261218
WAITS = 10  # per-minute limits clear in a minute; a daily limit stops the run
WAIT_S = 65


def sample(run: dict[str, Any], per_case: int, seed: int = SEED) -> list[tuple[str, str, str]]:
    """(case, nct_id, content_hash) for `per_case` random picks from each case's top 5."""
    picks: list[tuple[str, str, str]] = []
    for c in run["cases"]:
        top = c["hits"][:5]
        rng = random.Random(f"{seed}-{c['case']}")
        for h in rng.sample(top, min(per_case, len(top))):
            picks.append((c["case"], h["nct_id"], h["content_hash"]))
    return picks


def main(argv: list[str] | None = None) -> int:
    from db import retrieval as dbr
    from db.store import connect
    from ingest.__main__ import load_dotenv
    from matcher.llm import AllProvidersFailed, chain_from_env
    from matcher.verdicts import match_trial

    ap = argparse.ArgumentParser(prog="python -m eval.runners.verdict_sample")
    ap.add_argument("run", type=Path, help="an own_v1 rag results file")
    ap.add_argument("--per-case", type=int, default=3)
    args = ap.parse_args(argv)
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2

    run = json.loads(args.run.read_text(encoding="utf-8"))
    texts = {c["id"]: c["text"] for c in load_cases()}
    done = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            done.add((d["case"], d["nct_id"]))
    todo = [p for p in sample(run, args.per_case) if (p[0], p[1]) not in done]
    print(f"{len(todo)} trials to judge ({len(done)} already done)")
    llm = chain_from_env(None, CACHE)
    with connect(url) as conn, OUT.open("a", encoding="utf-8") as out:
        conn.autocommit = True
        ids = sorted({p[1] for p in todo})
        details, hashes = dbr.trial_details(conn, ids), dbr.content_hashes(conn, ids)
        for case, nct, run_hash in todo:
            trial = details[nct]
            v = None
            for attempt in range(WAITS + 1):
                try:
                    v = match_trial(texts[case], trial, llm)
                    break
                except AllProvidersFailed as e:
                    msg = str(e)
                    if "per day" in msg or attempt == WAITS:
                        print(f"{case} {nct}: no model available; stopping, re-run later.\n{msg}")
                        break
                    print(f"{case} {nct}: rate limited, waiting {WAIT_S} s", flush=True)
                    time.sleep(WAIT_S)
            if v is None:
                break
            row = {
                "case": case,
                "nct_id": nct,
                "content_hash": hashes[nct],
                "hash_matches_run": hashes[nct] == run_hash,
                "status": v.status,
                "model": v.model,
                "error": v.error,
                "rules": [
                    {
                        "ordinal": rv.rule.ordinal,
                        "section": rv.rule.section,
                        "depth": rv.rule.depth,
                        "in_group": rv.in_group,
                        "claimed": rv.checked.claimed,
                        "verdict": rv.checked.verdict,
                        "rule_quote": rv.checked.rule_quote,
                        "patient_quote": rv.checked.patient_quote,
                        "reason": rv.checked.reason,
                        "downgraded": rv.checked.downgraded,
                    }
                    for rv in v.rules
                ],
            }
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(f"{case} {nct}: {v.status}, {len(v.rules)} rules, {v.model}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
