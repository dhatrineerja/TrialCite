"""Read and write the trial index in Postgres."""

from __future__ import annotations

from typing import Any, Literal

import psycopg

from db.schema import SCHEMA, SCHEMA_VERSION
from ingest.criteria import Rule
from ingest.parse import Trial

UpsertResult = Literal["new", "changed", "unchanged"]

TABLES = (
    "trials",
    "trial_areas",
    "locations",
    "rules",
    "ingest_runs",
    "trial_chunks",
    "rule_facts",
)


def connect(url: str) -> psycopg.Connection[Any]:
    return psycopg.connect(url, connect_timeout=30)


def apply_schema(conn: psycopg.Connection[Any]) -> None:
    with conn.transaction():
        conn.execute(SCHEMA)
        row = conn.execute("SELECT version FROM schema_info").fetchone()
        if row is None:
            conn.execute("INSERT INTO schema_info (version) VALUES (%s)", (SCHEMA_VERSION,))
        elif row[0] > SCHEMA_VERSION:
            raise RuntimeError(f"database schema is v{row[0]}, code expects v{SCHEMA_VERSION}")
        elif row[0] < SCHEMA_VERSION:
            # Every change so far only adds tables (CREATE ... IF NOT EXISTS above).
            conn.execute("UPDATE schema_info SET version = %s", (SCHEMA_VERSION,))


def upsert_trial(
    conn: psycopg.Connection[Any], trial: Trial, rules: list[Rule], area: str
) -> UpsertResult:
    """Insert or update one trial. See upsert_batch."""
    return upsert_batch(conn, [(trial, rules)], area)[trial.nct_id]


def upsert_batch(
    conn: psycopg.Connection[Any], items: list[tuple[Trial, list[Rule]]], area: str
) -> dict[str, UpsertResult]:
    """Insert or update many trials with their locations and rules, in one transaction.

    Trials whose stored content hash matches are only marked as seen, so
    re-running ingestion is idempotent and cheap. Writes go through pipeline
    mode, so a batch costs a few round trips to the database, not several per
    trial (this matters for a database far from the machine running ingestion).
    """
    if not items:
        return {}
    by_id = {t.nct_id: (t, r) for t, r in items}
    hashes = {nct: t.content_hash for nct, (t, _) in by_id.items()}
    with conn.transaction():
        stored = dict(
            conn.execute(
                "SELECT nct_id, content_hash FROM trials WHERE nct_id = ANY(%s) FOR UPDATE",
                (list(by_id),),
            ).fetchall()
        )
        result: dict[str, UpsertResult] = {}
        for nct in by_id:
            if nct not in stored:
                result[nct] = "new"
            elif stored[nct] == hashes[nct]:
                result[nct] = "unchanged"
            else:
                result[nct] = "changed"
        to_write = [nct for nct, r in result.items() if r != "unchanged"]
        unchanged = [nct for nct, r in result.items() if r == "unchanged"]
        with conn.pipeline(), conn.cursor() as cur:
            if to_write:
                cur.executemany(
                    _UPSERT_TRIAL, [_trial_row(by_id[n][0], hashes[n]) for n in to_write]
                )
                cur.execute("DELETE FROM locations WHERE nct_id = ANY(%s)", (to_write,))
                cur.execute("DELETE FROM rules WHERE nct_id = ANY(%s)", (to_write,))
                loc_rows = [row for n in to_write for row in _location_rows(by_id[n][0])]
                rule_rows = [row for n in to_write for row in _rule_rows(by_id[n][1])]
                if loc_rows:
                    cur.executemany(_INSERT_LOCATION, loc_rows)
                if rule_rows:
                    cur.executemany(_INSERT_RULE, rule_rows)
            if unchanged:
                cur.execute(
                    "UPDATE trials SET synced_at = now() WHERE nct_id = ANY(%s)", (unchanged,)
                )
            cur.executemany(
                """INSERT INTO trial_areas (nct_id, area) VALUES (%s, %s)
                   ON CONFLICT (nct_id, area) DO UPDATE SET last_seen_at = now()""",
                [(nct, area) for nct in by_id],
            )
    return result


_UPSERT_TRIAL = """
    INSERT INTO trials (nct_id, title, conditions, conditions_text, phases, overall_status,
        study_type, min_age_years, max_age_years, sex, healthy_volunteers, std_ages,
        last_update_date, criteria_text, content_hash)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (nct_id) DO UPDATE SET
        title = EXCLUDED.title, conditions = EXCLUDED.conditions,
        conditions_text = EXCLUDED.conditions_text, phases = EXCLUDED.phases,
        overall_status = EXCLUDED.overall_status, study_type = EXCLUDED.study_type,
        min_age_years = EXCLUDED.min_age_years, max_age_years = EXCLUDED.max_age_years,
        sex = EXCLUDED.sex, healthy_volunteers = EXCLUDED.healthy_volunteers,
        std_ages = EXCLUDED.std_ages, last_update_date = EXCLUDED.last_update_date,
        criteria_text = EXCLUDED.criteria_text, content_hash = EXCLUDED.content_hash,
        synced_at = now()
"""

_INSERT_LOCATION = """
    INSERT INTO locations (nct_id, idx, facility, city, state, zip, country, status, lat, lon)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

_INSERT_RULE = """
    INSERT INTO rules (rule_id, nct_id, section, group_label, ordinal, depth,
        parent_rule_id, start_offset, end_offset, text)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


def _trial_row(t: Trial, content_hash: str) -> tuple[Any, ...]:
    return (
        t.nct_id,
        t.title,
        list(t.conditions),
        " ".join(t.conditions),
        list(t.phases),
        t.overall_status,
        t.study_type,
        t.min_age_years,
        t.max_age_years,
        t.sex,
        t.healthy_volunteers,
        list(t.std_ages),
        t.last_update_date,
        t.criteria_text,
        content_hash,
    )


def _location_rows(t: Trial) -> list[tuple[Any, ...]]:
    return [
        (t.nct_id, i, x.facility, x.city, x.state, x.zip, x.country, x.status, x.lat, x.lon)
        for i, x in enumerate(t.locations)
    ]


def _rule_rows(rules: list[Rule]) -> list[tuple[Any, ...]]:
    by_ordinal = {r.ordinal: r.rule_id for r in rules}
    return [
        (
            r.rule_id,
            r.nct_id,
            r.section,
            r.group_label,
            r.ordinal,
            r.depth,
            by_ordinal.get(r.parent_ordinal) if r.parent_ordinal else None,
            r.start,
            r.end,
            r.text,
        )
        for r in rules
    ]


def start_run(conn: psycopg.Connection[Any], area: str, data_timestamp: str | None) -> int:
    with conn.transaction():
        row = conn.execute(
            """INSERT INTO ingest_runs (area, started_at, data_timestamp)
               VALUES (%s, now(), %s) RETURNING run_id""",
            (area, data_timestamp),
        ).fetchone()
    assert row is not None
    return int(row[0])


def finish_run(conn: psycopg.Connection[Any], run_id: int, counts: dict[str, int]) -> int:
    """Record the run's counts. Returns how many trials in the area this run didn't see.

    Those trials are no longer recruiting (or no longer match the area). They are
    kept, not deleted; Stage 7's daily refresh decides what to do with them.
    """
    with conn.transaction():
        row = conn.execute(
            """SELECT count(*) FROM trial_areas ta, ingest_runs r
               WHERE r.run_id = %s AND ta.area = r.area AND ta.last_seen_at < r.started_at""",
            (run_id,),
        ).fetchone()
        not_seen = int(row[0]) if row else 0
        conn.execute(
            """UPDATE ingest_runs SET finished_at = now(), n_fetched = %s, n_new = %s,
                   n_changed = %s, n_unchanged = %s, n_not_seen = %s WHERE run_id = %s""",
            (
                counts.get("fetched", 0),
                counts.get("new", 0),
                counts.get("changed", 0),
                counts.get("unchanged", 0),
                not_seen,
                run_id,
            ),
        )
    return not_seen


def storage_report(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """Measured sizes, split into text, keyword index and other parts."""
    tables: dict[str, dict[str, int]] = {}
    for name in TABLES:
        row = conn.execute(
            """SELECT pg_total_relation_size(%s::regclass), pg_relation_size(%s::regclass),
                      pg_indexes_size(%s::regclass)""",
            (name, name, name),
        ).fetchone()
        assert row is not None
        total, heap, indexes = (int(v) for v in row)
        tables[name] = {
            "total_bytes": total,
            "heap_bytes": heap,
            "index_bytes": indexes,
            "toast_bytes": total - heap - indexes,
        }

    def one(sql: str) -> int:
        r = conn.execute(sql).fetchone()
        return int(r[0] or 0) if r else 0

    counts = {
        "trials": one("SELECT count(*) FROM trials"),
        "rules": one("SELECT count(*) FROM rules"),
        "locations": one("SELECT count(*) FROM locations"),
    }
    gin = one(
        "SELECT pg_relation_size('trials_search_tsv'::regclass)"
        " + pg_relation_size('rules_tsv'::regclass)"
    )
    tsv_columns = one(
        "SELECT (SELECT coalesce(sum(pg_column_size(search_tsv)), 0) FROM trials)"
        " + (SELECT coalesce(sum(pg_column_size(tsv)), 0) FROM rules)"
    )
    text = one(
        "SELECT (SELECT coalesce(sum(octet_length(criteria_text) + octet_length(title)"
        " + octet_length(conditions_text)), 0) FROM trials)"
        " + (SELECT coalesce(sum(octet_length(text)), 0) FROM rules)"
    )
    database = one("SELECT pg_database_size(current_database())")
    tables_total = sum(t["total_bytes"] for t in tables.values())
    return {
        "counts": counts,
        "tables": tables,
        "tables_total_bytes": tables_total,
        "database_bytes": database,
        "parts": {
            "raw_text_bytes": text,
            "keyword_gin_index_bytes": gin,
            "keyword_tsvector_column_bytes": tsv_columns,
        },
    }
