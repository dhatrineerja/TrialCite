"""The fixed Stage 2 pipeline: parse patient -> filter -> hybrid search -> per-rule match."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import psycopg

from db.retrieval import trial_details
from matcher.llm import AllProvidersFailed, FallbackChain
from matcher.patient import Patient, parse_patient
from matcher.verdicts import TrialVerdict, match_trial
from retrieval.embed import Embedder
from retrieval.search import Filters, Hit, SearchResult, search

WORKERS = 3


@dataclass(frozen=True)
class Ranked:
    hit: Hit
    title: str
    verdict: TrialVerdict | None
    error: str | None


@dataclass
class MatchResult:
    patient: Patient
    search: SearchResult | None
    ranked: list[Ranked] = field(default_factory=list)
    stopped: str | None = None  # why the pipeline stopped early


def run(
    conn: psycopg.Connection[Any],
    text: str,
    llm: FallbackChain,
    embedder: Embedder,
    area: str = "breast cancer",
    k: int = 5,
    max_km: float | None = None,
    allow_missing: bool = False,
    progress: Callable[[str], None] | None = None,
) -> MatchResult:
    say = progress or (lambda _: None)
    say("Reading the patient description")
    patient = parse_patient(text, llm)
    if patient.missing and not allow_missing:
        return MatchResult(patient, None, stopped="missing: " + ", ".join(patient.missing))
    filters = Filters(
        area=area,
        age=patient.age,
        sex=patient.sex.upper() if patient.sex else None,
        city=patient.city,
        region=patient.region,
        country=patient.country,
        max_km=max_km,
    )
    say("Searching trials")
    found = search(conn, patient.search_text(), filters, embedder, k=k)
    details = trial_details(conn, [h.nct_id for h in found.hits])

    def one(hit: Hit) -> Ranked:
        trial = details[hit.nct_id]
        try:
            return Ranked(hit, trial.title, match_trial(text, trial, llm), None)
        except AllProvidersFailed as e:
            return Ranked(hit, trial.title, None, f"no model available: {e}")

    say(f"Checking {len(found.hits)} trials rule by rule")
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        ranked = list(pool.map(one, found.hits))
    order = {"possible match": 0, "conflict": 1}
    # sort is stable, so search rank is kept within each status
    ranked.sort(key=lambda r: order[r.verdict.status] if r.verdict else 2)
    return MatchResult(patient, found, ranked)
