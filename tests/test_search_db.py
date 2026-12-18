"""Search against Postgres: filters, distance, chunks and hybrid ranking.

Needs TEST_DATABASE_URL like tests/test_store.py; a fake embedder stands in for bge.
"""

import hashlib
import math
import os
from collections.abc import Iterator, Sequence
from typing import Any

import psycopg
import pytest

from db import retrieval as dbr
from db import store
from ingest.criteria import split_criteria
from ingest.parse import parse_study
from retrieval.index import build_index, chunk_storage
from retrieval.search import Filters, search

URL = os.environ.get("TEST_DATABASE_URL")
if os.environ.get("CI") and not URL:
    raise RuntimeError("TEST_DATABASE_URL must be set in CI")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

CHICAGO = (41.88, -87.63)
BOSTON = (42.36, -71.06)


class FakeEmbedder:
    """Bag of hashed words: texts sharing words get similar vectors."""

    model = "fake-hash-384"

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * 384
        for w in text.lower().split():
            v[int(hashlib.md5(w.strip(".,:").encode()).hexdigest(), 16) % 384] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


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


def add(
    conn: psycopg.Connection[Any],
    nct: str,
    title: str,
    inclusion: str,
    exclusion: str,
    where: tuple[float, float],
    city: str,
    status: str = "RECRUITING",
    sex: str = "ALL",
    min_age: str = "18 Years",
) -> None:
    criteria = f"Inclusion Criteria:\n1. {inclusion}\nExclusion Criteria:\n1. {exclusion}\n"
    t = parse_study(
        {
            "protocolSection": {
                "identificationModule": {"nctId": nct, "briefTitle": title},
                "statusModule": {"overallStatus": status},
                "conditionsModule": {"conditions": ["Breast Cancer"]},
                "eligibilityModule": {
                    "eligibilityCriteria": criteria,
                    "minimumAge": min_age,
                    "sex": sex,
                },
                "contactsLocationsModule": {
                    "locations": [
                        {
                            "facility": "Invented Hospital",
                            "city": city,
                            "state": "Illinois" if city == "Chicago" else "Massachusetts",
                            "country": "United States",
                            "status": "RECRUITING",
                            "geoPoint": {"lat": where[0], "lon": where[1]},
                        }
                    ]
                },
            }
        }
    )
    store.upsert_trial(conn, t, split_criteria(nct, criteria), "breast cancer")


@pytest.fixture
def loaded(conn: psycopg.Connection[Any]) -> psycopg.Connection[Any]:
    add(
        conn,
        "NCT00000001",
        "Stage III breast cancer after chemotherapy",
        "Stage III breast cancer previously treated with chemotherapy",
        "Pregnancy",
        CHICAGO,
        "Chicago",
    )
    add(
        conn,
        "NCT00000002",
        "Early breast cancer screening study",
        "Women at average risk",
        "Prior chemotherapy",
        BOSTON,
        "Boston",
    )
    add(
        conn,
        "NCT00000003",
        "Male breast cancer registry",
        "Men with breast cancer",
        "None",
        CHICAGO,
        "Chicago",
        sex="MALE",
    )
    add(
        conn,
        "NCT00000004",
        "Closed stage III trial",
        "Stage III breast cancer",
        "None",
        CHICAGO,
        "Chicago",
        status="COMPLETED",
    )
    add(conn, "NCT00000005", "Adolescent study", "Age 12 to 17", "None", CHICAGO, "Chicago",
        min_age="12 Years")  # fmt: skip
    return conn


def test_filters_drop_closed_wrong_sex_and_age(loaded: psycopg.Connection[Any]) -> None:
    allowed = dbr.filtered_trials(loaded, "breast cancer", 58, "FEMALE", CHICAGO)
    assert set(allowed) == {"NCT00000001", "NCT00000002", "NCT00000005"}
    assert allowed["NCT00000001"] == pytest.approx(0, abs=1)
    assert allowed["NCT00000002"] == pytest.approx(1370, rel=0.05)  # Chicago to Boston


def test_status_filter_can_be_turned_off(loaded: psycopg.Connection[Any]) -> None:
    every = dbr.filtered_trials(loaded, "breast cancer", 58, "FEMALE", None, statuses=None)
    assert set(every) == {"NCT00000001", "NCT00000002", "NCT00000004", "NCT00000005"}
    closed = dbr.filtered_trials(loaded, "breast cancer", None, None, None, ("COMPLETED",))
    assert set(closed) == {"NCT00000004"}


def test_geocode_city_uses_site_coordinates(loaded: psycopg.Connection[Any]) -> None:
    place = dbr.geocode_city(loaded, "chicago", None, "United States")
    assert place is not None and place.region == "Illinois"
    assert (place.lat, place.lon) == pytest.approx(CHICAGO)
    assert dbr.geocode_city(loaded, "Atlantis", None, None) is None


def test_index_skips_exclusion_rules_and_is_incremental(loaded: psycopg.Connection[Any]) -> None:
    emb = FakeEmbedder()
    first = build_index(loaded, "breast cancer", emb)
    assert first["trials_embedded"] == 5
    assert build_index(loaded, "breast cancer", emb)["trials_embedded"] == 0
    texts = [r[0] for r in loaded.execute("SELECT text FROM trial_chunks").fetchall()]
    assert not any("Pregnancy" in t or "Prior chemotherapy" in t for t in texts)
    assert chunk_storage(loaded)["trials"] == 5


def test_hybrid_search_ranks_the_relevant_trial_first(loaded: psycopg.Connection[Any]) -> None:
    emb = FakeEmbedder()
    build_index(loaded, "breast cancer", emb)
    f = Filters(age=58, sex="FEMALE", city="Chicago", country="United States")
    res = search(loaded, "stage III breast cancer chemotherapy", f, emb, k=3)
    assert res.n_after_filters == 3
    assert res.hits[0].nct_id == "NCT00000001"
    assert res.hits[0].keyword_rank == 1 and res.hits[0].vector_rank == 1
    near_f = Filters(age=58, sex="FEMALE", city="Chicago", max_km=50)
    near = search(loaded, "breast cancer", near_f, emb)
    assert {h.nct_id for h in near.hits} == {"NCT00000001", "NCT00000005"}


def test_trial_details_keep_offsets(loaded: psycopg.Connection[Any]) -> None:
    d = dbr.trial_details(loaded, ["NCT00000001"])["NCT00000001"]
    assert [r.section for r in d.rules] == ["inclusion", "exclusion"]
    r = d.rules[1]
    assert d.criteria_text[r.start : r.end] == r.text == "Pregnancy"
