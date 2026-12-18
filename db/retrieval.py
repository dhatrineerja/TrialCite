"""Retrieval queries: filters, place lookup, keyword and vector ranking, chunks."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import psycopg

# Sites still open to patients; closed or withdrawn sites don't count for distance.
OPEN_SITE_STATUSES = ("RECRUITING", "NOT_YET_RECRUITING", "ENROLLING_BY_INVITATION")


def vector_literal(vec: Sequence[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


@dataclass(frozen=True)
class Place:
    lat: float
    lon: float
    city: str
    region: str | None
    country: str | None
    n_sites: int


def geocode_city(
    conn: psycopg.Connection[Any], city: str, region: str | None, country: str | None
) -> Place | None:
    """Locate a city using the coordinates of trial sites already in the index.

    No outside geocoding service is called. When several places share the name,
    the one with the most sites wins, unless a region narrows it down.
    """
    row = conn.execute(
        """
        SELECT avg(lat), avg(lon), city, state, country, count(*)
        FROM locations
        WHERE lower(city) = lower(%(city)s) AND lat IS NOT NULL
          AND (%(region)s::text IS NULL OR lower(state) = lower(%(region)s::text))
        GROUP BY city, state, country
        ORDER BY (lower(country) = lower(coalesce(%(country)s::text, ''))) DESC, count(*) DESC
        LIMIT 1
        """,
        {"city": city, "region": region, "country": country},
    ).fetchone()
    if row is None and region is not None:
        return geocode_city(conn, city, None, country)
    if row is None:
        return None
    return Place(float(row[0]), float(row[1]), row[2], row[3], row[4], int(row[5]))


def filtered_trials(
    conn: psycopg.Connection[Any],
    area: str,
    age: float | None,
    sex: str | None,
    near: tuple[float, float] | None,
    statuses: tuple[str, ...] | None = ("RECRUITING",),
) -> dict[str, float | None]:
    """Trials in the area with an allowed overall status that pass the age and sex limits.

    statuses=None allows every status (the 2021 benchmark judges closed trials too).

    Returns each trial's distance in km to its nearest open site (None when
    no location was given, or the trial has no site coordinates).
    """
    lat, lon = near if near else (None, None)
    rows = conn.execute(
        """
        SELECT t.nct_id,
          (SELECT min(2 * 6371 * asin(sqrt(
                    power(sin(radians(l.lat - %(lat)s::float8) / 2), 2)
                  + cos(radians(%(lat)s::float8)) * cos(radians(l.lat))
                  * power(sin(radians(l.lon - %(lon)s::float8) / 2), 2))))
           FROM locations l
           WHERE l.nct_id = t.nct_id AND l.lat IS NOT NULL AND %(lat)s::float8 IS NOT NULL
             AND (l.status IS NULL OR l.status = ANY(%(open)s))) AS nearest_km
        FROM trials t
        JOIN trial_areas a ON a.nct_id = t.nct_id AND a.area = %(area)s
        WHERE (%(statuses)s::text[] IS NULL OR t.overall_status = ANY(%(statuses)s::text[]))
          AND (%(age)s::float8 IS NULL OR t.min_age_years IS NULL
               OR t.min_age_years <= %(age)s::float8)
          AND (%(age)s::float8 IS NULL OR t.max_age_years IS NULL
               OR t.max_age_years >= %(age)s::float8)
          AND (%(sex)s::text IS NULL OR t.sex IS NULL OR t.sex = 'ALL' OR t.sex = %(sex)s::text)
        """,
        {
            "area": area,
            "age": age,
            "sex": sex.upper() if sex else None,
            "lat": lat,
            "lon": lon,
            "open": list(OPEN_SITE_STATUSES),
            "statuses": list(statuses) if statuses is not None else None,
        },
    ).fetchall()
    return {r[0]: (float(r[1]) if r[1] is not None else None) for r in rows}


_WORD = re.compile(r"[a-z0-9][a-z0-9\-]{1,}")
_STOP = frozenset("and the with for has had have was were who from not are already".split())


def or_query(text: str) -> str | None:
    """Words of the text as an OR tsquery string, safe for to_tsquery."""
    words = []
    for w in _WORD.findall(text.lower()):
        w = w.strip("-")
        if len(w) >= 2 and w not in _STOP and w not in words:
            words.append(w.replace("-", " <-> "))
    return " | ".join(f"({w})" for w in words) or None


def keyword_rank(
    conn: psycopg.Connection[Any], ids: list[str], text: str, limit: int
) -> list[tuple[str, float]]:
    """Rank trials by keyword match on title, conditions and non-exclusion rules."""
    q = or_query(text)
    if q is None or not ids:
        return []
    rows = conn.execute(
        """
        WITH q AS (SELECT to_tsquery('english', %(q)s) AS q)
        SELECT t.nct_id,
               2 * ts_rank_cd(t.search_tsv, q.q)
               + coalesce((SELECT max(ts_rank_cd(r.tsv, q.q)) FROM rules r
                           WHERE r.nct_id = t.nct_id AND r.section <> 'exclusion'
                             AND r.tsv @@ q.q), 0) AS score
        FROM trials t, q
        WHERE t.nct_id = ANY(%(ids)s)
        ORDER BY score DESC, t.nct_id
        LIMIT %(limit)s
        """,
        {"q": q, "ids": ids, "limit": limit},
    ).fetchall()
    return [(r[0], float(r[1])) for r in rows if r[1] > 0]


def vector_rank(
    conn: psycopg.Connection[Any], ids: list[str], query_vec: Sequence[float], limit: int
) -> list[tuple[str, float]]:
    """Rank trials by their best chunk's cosine similarity (exact search, no ANN index)."""
    if not ids:
        return []
    rows = conn.execute(
        """
        SELECT nct_id, max(1 - (embedding <=> %(v)s::vector)) AS sim
        FROM trial_chunks
        WHERE nct_id = ANY(%(ids)s)
        GROUP BY nct_id
        ORDER BY sim DESC, nct_id
        LIMIT %(limit)s
        """,
        {"v": vector_literal(query_vec), "ids": ids, "limit": limit},
    ).fetchall()
    return [(r[0], float(r[1])) for r in rows]


@dataclass(frozen=True)
class TrialForChunking:
    nct_id: str
    title: str
    conditions: tuple[str, ...]
    content_hash: str
    rules: tuple[tuple[int, str, str], ...]  # (ordinal, section, text)
    criteria_text: str


def trials_needing_chunks(
    conn: psycopg.Connection[Any], area: str, model: str, limit: int | None = None
) -> list[TrialForChunking]:
    """Trials in the area with no chunks for this model and content (the first `limit`)."""
    rows = conn.execute(
        """
        SELECT t.nct_id, t.title, t.conditions, t.content_hash, t.criteria_text,
               coalesce(array_agg(r.ordinal ORDER BY r.ordinal)
                        FILTER (WHERE r.ordinal IS NOT NULL), '{}'),
               coalesce(array_agg(r.section ORDER BY r.ordinal)
                        FILTER (WHERE r.ordinal IS NOT NULL), '{}'),
               coalesce(array_agg(r.text ORDER BY r.ordinal)
                        FILTER (WHERE r.ordinal IS NOT NULL), '{}')
        FROM trials t
        JOIN trial_areas a ON a.nct_id = t.nct_id AND a.area = %(area)s
        LEFT JOIN rules r ON r.nct_id = t.nct_id
        WHERE NOT EXISTS (SELECT 1 FROM trial_chunks c WHERE c.nct_id = t.nct_id
                          AND c.model = %(model)s AND c.source_hash = t.content_hash)
        GROUP BY t.nct_id
        ORDER BY t.nct_id
        LIMIT %(limit)s
        """,
        {"area": area, "model": model, "limit": limit},
    ).fetchall()
    return [
        TrialForChunking(
            nct_id=r[0],
            title=r[1],
            conditions=tuple(r[2]),
            content_hash=r[3],
            criteria_text=r[4],
            rules=tuple(zip(r[5], r[6], r[7], strict=True)),
        )
        for r in rows
    ]


def replace_chunks(
    conn: psycopg.Connection[Any],
    chunks: list[tuple[str, int, str, Sequence[float], str, str]],
) -> None:
    """Replace the chunks of every trial in the list: (nct, idx, text, vec, model, hash)."""
    if not chunks:
        return
    ids = sorted({c[0] for c in chunks})
    with conn.transaction(), conn.pipeline(), conn.cursor() as cur:
        cur.execute("DELETE FROM trial_chunks WHERE nct_id = ANY(%s)", (ids,))
        cur.executemany(
            """INSERT INTO trial_chunks (nct_id, chunk_idx, text, embedding, model, source_hash)
               VALUES (%s, %s, %s, %s::vector, %s, %s)""",
            [(n, i, t, vector_literal(v), m, h) for n, i, t, v, m, h in chunks],
        )


@dataclass(frozen=True)
class RuleRow:
    rule_id: str
    ordinal: int
    section: str
    depth: int
    parent_ordinal: int | None
    group_label: str | None
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class TrialDetail:
    nct_id: str
    title: str
    conditions: tuple[str, ...]
    phases: tuple[str, ...]
    min_age_years: float | None
    max_age_years: float | None
    sex: str | None
    last_update_date: Any
    synced_at: Any
    criteria_text: str
    rules: tuple[RuleRow, ...]


def trial_details(conn: psycopg.Connection[Any], ids: list[str]) -> dict[str, TrialDetail]:
    trials = conn.execute(
        """SELECT nct_id, title, conditions, phases, min_age_years, max_age_years, sex,
                  last_update_date, synced_at, criteria_text
           FROM trials WHERE nct_id = ANY(%s)""",
        (ids,),
    ).fetchall()
    rules = conn.execute(
        """SELECT r.nct_id, r.rule_id, r.ordinal, r.section, r.depth, p.ordinal, r.group_label,
                  r.start_offset, r.end_offset, r.text
           FROM rules r LEFT JOIN rules p ON p.rule_id = r.parent_rule_id
           WHERE r.nct_id = ANY(%s) ORDER BY r.nct_id, r.ordinal""",
        (ids,),
    ).fetchall()
    by_trial: dict[str, list[RuleRow]] = {}
    for r in rules:
        by_trial.setdefault(r[0], []).append(RuleRow(*r[1:]))
    return {
        t[0]: TrialDetail(
            nct_id=t[0],
            title=t[1],
            conditions=tuple(t[2]),
            phases=tuple(t[3]),
            min_age_years=t[4],
            max_age_years=t[5],
            sex=t[6],
            last_update_date=t[7],
            synced_at=t[8],
            criteria_text=t[9],
            rules=tuple(by_trial.get(t[0], [])),
        )
        for t in trials
    }


def content_hashes(conn: psycopg.Connection[Any], ids: list[str]) -> dict[str, str]:
    """Each trial's current content hash, so labels can be tied to a trial version."""
    rows = conn.execute(
        "SELECT nct_id, content_hash FROM trials WHERE nct_id = ANY(%s)", (ids,)
    ).fetchall()
    return {r[0]: r[1] for r in rows}
