"""Database tests. They need Postgres with pgvector at TEST_DATABASE_URL.

CI provides one (see .github/workflows/ci.yml); locally they are skipped unless
TEST_DATABASE_URL is set. Every test starts from an empty schema.
"""

import os
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest

from db import store
from db.facts import load_facts, rule_facts
from ingest.criteria import split_criteria
from ingest.parse import Trial, parse_study

URL = os.environ.get("TEST_DATABASE_URL")
if os.environ.get("CI") and not URL:
    # In CI these tests must run, never skip: a green run proves the database code works.
    raise RuntimeError("TEST_DATABASE_URL must be set in CI")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    assert URL
    c = store.connect(URL)
    c.autocommit = True
    c.execute("DROP SCHEMA public CASCADE")
    c.execute("CREATE SCHEMA public")
    store.apply_schema(c)
    yield c
    c.close()


def make_trial(nct: str = "NCT09999999", criteria: str | None = None) -> Trial:
    return parse_study(
        {
            "protocolSection": {
                "identificationModule": {"nctId": nct, "briefTitle": "Invented heart study"},
                "statusModule": {"overallStatus": "RECRUITING"},
                "conditionsModule": {"conditions": ["Heart Failure"]},
                "eligibilityModule": {
                    "eligibilityCriteria": criteria
                    or "Inclusion Criteria:\n1. LVEF <= 40%\n   * by echo\nExclusion Criteria:\n"
                    "1. Pregnancy\n",
                    "minimumAge": "18 Years",
                },
                "contactsLocationsModule": {
                    "locations": [{"facility": "A", "geoPoint": {"lat": 1.0, "lon": 2.0}}]
                },
            }
        }
    )


def load(conn: psycopg.Connection[Any], trial: Trial, area: str = "heart failure") -> str:
    return store.upsert_trial(conn, trial, split_criteria(trial.nct_id, trial.criteria_text), area)


def test_schema_is_idempotent(conn: psycopg.Connection[Any]) -> None:
    store.apply_schema(conn)
    store.apply_schema(conn)
    row = conn.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'").fetchone()
    assert row is not None


def test_insert_then_rerun_is_unchanged(conn: psycopg.Connection[Any]) -> None:
    t = make_trial()
    assert load(conn, t) == "new"
    assert load(conn, t) == "unchanged"
    counts = conn.execute(
        "SELECT (SELECT count(*) FROM trials), (SELECT count(*) FROM rules),"
        " (SELECT count(*) FROM locations), (SELECT count(*) FROM trial_areas)"
    ).fetchone()
    assert counts == (1, 3, 1, 1)


def test_changed_trial_replaces_rules(conn: psycopg.Connection[Any]) -> None:
    load(conn, make_trial())
    changed = make_trial(criteria="Inclusion Criteria:\n1. LVEF <= 35%\n")
    assert load(conn, changed) == "changed"
    rows = conn.execute("SELECT text FROM rules ORDER BY ordinal").fetchall()
    assert rows == [("LVEF <= 35%",)]


def test_rule_offsets_and_parents_round_trip(conn: psycopg.Connection[Any]) -> None:
    load(conn, make_trial())
    rows = conn.execute(
        "SELECT r.text, substr(t.criteria_text, r.start_offset + 1,"
        " r.end_offset - r.start_offset), r.parent_rule_id, r.section"
        " FROM rules r JOIN trials t USING (nct_id) ORDER BY r.ordinal"
    ).fetchall()
    for text, sliced, _, _ in rows:
        assert text == sliced
    first_id = conn.execute("SELECT rule_id FROM rules WHERE ordinal = 1").fetchone()
    assert first_id is not None
    assert rows[1][2] == first_id[0]
    assert [r[3] for r in rows] == ["inclusion", "inclusion", "exclusion"]


def test_trial_in_two_areas(conn: psycopg.Connection[Any]) -> None:
    t = make_trial()
    load(conn, t, "heart failure")
    load(conn, t, "cardiology")
    areas = conn.execute("SELECT area FROM trial_areas ORDER BY area").fetchall()
    assert areas == [("cardiology",), ("heart failure",)]


def test_keyword_search_finds_rules(conn: psycopg.Connection[Any]) -> None:
    load(conn, make_trial())
    row = conn.execute(
        "SELECT text FROM rules WHERE tsv @@ plainto_tsquery('english', 'pregnancies')"
    ).fetchone()
    assert row == ("Pregnancy",)


def test_run_records_not_seen_trials(conn: psycopg.Connection[Any]) -> None:
    run1 = store.start_run(conn, "heart failure", None)
    load(conn, make_trial("NCT00000001"))
    load(conn, make_trial("NCT00000002"))
    store.finish_run(conn, run1, {"fetched": 2, "new": 2})
    run2 = store.start_run(conn, "heart failure", None)
    load(conn, make_trial("NCT00000001"))
    assert store.finish_run(conn, run2, {"fetched": 1, "unchanged": 1}) == 1


def test_storage_report(conn: psycopg.Connection[Any]) -> None:
    load(conn, make_trial())
    rep = store.storage_report(conn)
    assert rep["counts"] == {"trials": 1, "rules": 3, "locations": 1}
    assert rep["tables_total_bytes"] > 0
    assert rep["parts"]["raw_text_bytes"] > 0


def test_batch_mixes_new_changed_and_unchanged(conn: psycopg.Connection[Any]) -> None:
    a, b = make_trial("NCT00000001"), make_trial("NCT00000002")
    store.upsert_batch(conn, [(t, split_criteria(t.nct_id, t.criteria_text)) for t in (a, b)], "hf")
    b2 = make_trial("NCT00000002", criteria="Inclusion Criteria:\n1. Age >= 21\n")
    c = make_trial("NCT00000003")
    result = store.upsert_batch(
        conn, [(t, split_criteria(t.nct_id, t.criteria_text)) for t in (a, b2, c)], "hf"
    )
    assert result == {"NCT00000001": "unchanged", "NCT00000002": "changed", "NCT00000003": "new"}
    rules = conn.execute(
        "SELECT nct_id, count(*) FROM rules GROUP BY nct_id ORDER BY nct_id"
    ).fetchall()
    assert rules == [("NCT00000001", 3), ("NCT00000002", 1), ("NCT00000003", 3)]


def extracted(rule_id: str, content_hash: str, **changes: Any) -> dict[str, Any]:
    fact = {"field": "biomarker", "name": "HER2", "status": "low", "quote": "HER2 \\ low\t≥1"}
    row = {
        "rule_id": rule_id,
        "content_hash": content_hash,
        "version": 1,
        "model": "m",
        "facts": [fact],
        "join": "any",
        "complete": True,
        "error": None,
    }
    return {**row, **changes}


def test_rule_facts_load_reload_and_go_stale(conn: psycopg.Connection[Any]) -> None:
    trial = make_trial()
    load(conn, trial)
    rules = split_criteria(trial.nct_id, trial.criteria_text)
    first, second, third = (r.rule_id for r in rules)
    rows = [
        extracted(first, trial.content_hash),
        extracted(second, "older text"),
        extracted(third, trial.content_hash, error="answer was not a JSON object"),
        extracted("NCT0-gone", trial.content_hash),
    ]
    want = {"rows": 4, "errors": 1, "stored": 1, "outdated": 2}
    assert load_facts(conn, rows) == want
    assert load_facts(conn, rows) == want  # loading again changes nothing
    assert rule_facts(conn, [trial.nct_id], 1) == {
        first: {"facts": rows[0]["facts"], "join": "any", "complete": True}
    }
    assert rule_facts(conn, [trial.nct_id], 2) == {}
    # a changed trial loses its facts, so its rules go back to the LLM
    load(conn, make_trial(criteria="Inclusion Criteria:\n1. LVEF <= 35%\n"))
    assert rule_facts(conn, [trial.nct_id], 1) == {}


def test_schema_upgrades_from_version_2(conn: psycopg.Connection[Any]) -> None:
    load(conn, make_trial())
    conn.execute("DROP TABLE rule_facts")
    conn.execute("UPDATE schema_info SET version = 2")
    store.apply_schema(conn)
    row = conn.execute("SELECT (SELECT version FROM schema_info), count(*) FROM trials").fetchone()
    assert row == (3, 1)
    assert rule_facts(conn, ["NCT09999999"], 1) == {}
