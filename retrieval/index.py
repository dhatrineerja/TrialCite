"""Build or refresh trial embeddings: python -m retrieval.index --area "breast cancer".

Only trials whose content changed (or that have no chunks yet) are embedded again.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any

import psycopg

from db import retrieval as dbr
from db.store import apply_schema, connect
from retrieval.chunks import build_chunks
from retrieval.embed import Embedder, FastEmbedder


def build_index(
    conn: psycopg.Connection[Any],
    area: str,
    embedder: Embedder,
    batch_trials: int = 100,
    log: Any = None,
) -> dict[str, int]:
    """Embed every trial in the area that lacks chunks for its current content.

    Works a page at a time, so memory stays flat for large indexes, and each
    batch commits on its own, so an interrupted run resumes where it stopped.
    """
    n_trials = n_chunks = 0
    while todo := dbr.trials_needing_chunks(conn, area, embedder.model, limit=batch_trials):
        texts: list[tuple[str, int, str, str]] = []
        for t in todo:
            for idx, text in enumerate(build_chunks(t.title, t.conditions, t.rules)):
                texts.append((t.nct_id, idx, text, t.content_hash))
        vecs = embedder.embed_passages([x[2] for x in texts])
        dbr.replace_chunks(
            conn,
            [
                (n, idx, text, v, embedder.model, h)
                for (n, idx, text, h), v in zip(texts, vecs, strict=True)
            ],
        )
        n_trials += len(todo)
        n_chunks += len(texts)
        if log:
            log(f"{n_trials} trials, {n_chunks} chunks")
    return {"trials_embedded": n_trials, "chunks_written": n_chunks}


def chunk_storage(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    row = conn.execute(
        """SELECT count(*), count(DISTINCT nct_id),
                  pg_total_relation_size('trial_chunks'),
                  coalesce(sum(pg_column_size(embedding)), 0),
                  coalesce(sum(pg_column_size(text)), 0)
           FROM trial_chunks"""
    ).fetchone()
    assert row is not None
    chunks, trials, total, vec, text = (int(v) for v in row)
    return {
        "chunks": chunks,
        "trials": trials,
        "chunks_per_trial": round(chunks / trials, 2) if trials else 0,
        "table_total_bytes": total,
        "vector_bytes": vec,
        "text_bytes": text,
        "bytes_per_trial": round(total / trials) if trials else 0,
    }


def main(argv: list[str] | None = None) -> int:
    from ingest.__main__ import load_dotenv

    p = argparse.ArgumentParser(prog="python -m retrieval.index")
    p.add_argument("--area", default="breast cancer")
    p.add_argument("--report", help="write a JSON report to this path")
    args = p.parse_args(argv)
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set (put it in .env)", file=sys.stderr)
        return 2
    t0 = time.monotonic()
    embedder = FastEmbedder()
    with connect(url) as conn:
        # Autocommit: each batch commits on its own, and no transaction stays open
        # while the next batch is embedded (Neon closes long idle transactions).
        conn.autocommit = True
        apply_schema(conn)
        counts = build_index(conn, args.area, embedder, log=print)
        storage = chunk_storage(conn)
    report = {
        "area": args.area,
        "model": embedder.model,
        **counts,
        "seconds": round(time.monotonic() - t0, 1),
        "storage": storage,
    }
    print(json.dumps(report, indent=2))
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
