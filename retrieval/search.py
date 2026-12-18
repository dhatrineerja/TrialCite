"""Hybrid trial search (ADR-0004): hard filters, then keyword + vector ranks fused by RRF."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import psycopg

from db import retrieval as dbr
from retrieval.embed import Embedder

RRF_K = 60
CANDIDATES = 50  # taken from each ranker before fusion

_ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv"}
_ARABIC = {v: k for k, v in _ROMAN.items()}
_STAGE = re.compile(r"\bstage\s+(iv|i{1,3}|[1-4])([a-c])?\b", re.IGNORECASE)
# Short forms patients use, and the words trials use for them.
_SHORT = {"chemo": "chemotherapy", "rads": "radiotherapy", "mets": "metastatic"}


def expand_query(text: str) -> str:
    """Add the other spelling of stage numbers (3 <-> III) and long forms of short words."""
    extra: list[str] = []
    for m in _STAGE.finditer(text):
        num, sub = m.group(1).lower(), (m.group(2) or "").lower()
        other = _ROMAN.get(num) or _ARABIC.get(num, num)
        extra.append(f"stage {other}{sub}")
    words = re.findall(r"[a-z]+", text.lower())
    extra += [_SHORT[w] for w in words if w in _SHORT]
    return " ".join([text, *extra])


@dataclass(frozen=True)
class Filters:
    area: str = "breast cancer"
    age: float | None = None
    sex: str | None = None  # "FEMALE" / "MALE"
    city: str | None = None
    region: str | None = None
    country: str | None = None
    max_km: float | None = None
    # None allows every overall status; the live app only shows recruiting trials.
    statuses: tuple[str, ...] | None = ("RECRUITING",)


@dataclass(frozen=True)
class Hit:
    nct_id: str
    score: float
    keyword_rank: int | None
    vector_rank: int | None
    distance_rank: int | None
    nearest_km: float | None


@dataclass
class SearchResult:
    hits: list[Hit]
    n_after_filters: int
    place: dbr.Place | None
    notes: list[str] = field(default_factory=list)


def rrf(rankings: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    """Reciprocal rank fusion: sum of 1 / (k + rank) over the lists a trial is in."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return scores


def search(
    conn: psycopg.Connection[Any],
    query: str,
    filters: Filters,
    embedder: Embedder,
    k: int = 10,
) -> SearchResult:
    notes: list[str] = []
    place = None
    if filters.city:
        place = dbr.geocode_city(conn, filters.city, filters.region, filters.country)
        if place is None:
            notes.append(f"Could not place '{filters.city}'; distance is not used.")
    near = (place.lat, place.lon) if place else None
    allowed = dbr.filtered_trials(
        conn, filters.area, filters.age, filters.sex, near, filters.statuses
    )
    if place and filters.max_km is not None:
        allowed = {n: km for n, km in allowed.items() if km is not None and km <= filters.max_km}
    ids = sorted(allowed)
    query = expand_query(query)
    kw = [n for n, _ in dbr.keyword_rank(conn, ids, query, CANDIDATES)]
    vec = [n for n, _ in dbr.vector_rank(conn, ids, embedder.embed_query(query), CANDIDATES)]
    if ids and not vec:
        notes.append("No embeddings found; run python -m retrieval.index first.")
    # Distance only reorders the trials relevance already picked: a nearby trial
    # about something else must not enter the list because it is near.
    pool = set(kw) | set(vec)
    near_first = sorted(
        (n for n in pool if allowed.get(n) is not None), key=lambda n: (allowed[n], n)
    )
    fused = rrf([kw, vec, near_first])
    pos = [{n: i for i, n in enumerate(r, start=1)} for r in (kw, vec, near_first)]
    order = sorted(fused, key=lambda n: (-fused[n], n))[:k]
    hits = [
        Hit(n, fused[n], pos[0].get(n), pos[1].get(n), pos[2].get(n), allowed.get(n)) for n in order
    ]
    return SearchResult(hits=hits, n_after_filters=len(ids), place=place, notes=notes)
