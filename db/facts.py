"""Store and read the facts extracted from rules (Stage 4)."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

import psycopg


def load_facts(conn: psycopg.Connection[Any], rows: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Load extraction results in one transaction. Loading the same file again is safe.

    A row is stored only if its rule still exists and its trial's text is the one
    that was extracted. Unreadable model answers are not stored.
    """
    counts = {"rows": 0, "errors": 0, "stored": 0}
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            """CREATE TEMP TABLE incoming_facts (rule_id text, content_hash text, version integer,
                   model text, facts jsonb, join_type text, complete boolean) ON COMMIT DROP"""
        )
        with cur.copy("COPY incoming_facts FROM STDIN") as copy:
            for r in rows:
                counts["rows"] += 1
                if r["error"] is not None:
                    counts["errors"] += 1
                    continue
                facts = json.dumps(r["facts"], ensure_ascii=False)
                copy.write_row(
                    (r["rule_id"], r["content_hash"], r["version"], r["model"], facts)
                    + (r["join"], r["complete"])
                )
        cur.execute(
            """INSERT INTO rule_facts (rule_id, version, model, facts, join_type, complete)
               SELECT i.rule_id, i.version, i.model, i.facts, i.join_type, i.complete
               FROM incoming_facts i
               JOIN rules r ON r.rule_id = i.rule_id
               JOIN trials t ON t.nct_id = r.nct_id AND t.content_hash = i.content_hash
               ON CONFLICT (rule_id, version) DO UPDATE SET
                   model = EXCLUDED.model, facts = EXCLUDED.facts,
                   join_type = EXCLUDED.join_type, complete = EXCLUDED.complete,
                   loaded_at = now()"""
        )
        counts["stored"] = cur.rowcount
    counts["outdated"] = counts["rows"] - counts["errors"] - counts["stored"]
    return counts


def rule_facts(
    conn: psycopg.Connection[Any], nct_ids: list[str], version: int
) -> dict[str, dict[str, Any]]:
    """Extracted facts by rule ID, in the form matcher.structured.decide reads."""
    rows = conn.execute(
        """SELECT f.rule_id, f.facts, f.join_type, f.complete
           FROM rule_facts f JOIN rules r ON r.rule_id = f.rule_id
           WHERE r.nct_id = ANY(%s) AND f.version = %s""",
        (nct_ids, version),
    ).fetchall()
    return {r[0]: {"facts": r[1], "join": r[2], "complete": r[3]} for r in rows}
