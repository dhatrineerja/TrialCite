"""Filter-only baseline: no LLM. Pattern rules for age and sex, then keyword search."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import psycopg

from db import retrieval as dbr

_AGE = [
    re.compile(r"\b(\d{1,3})\s*(?:-|\s)?\s*(?:years?|yrs?|yo|y/o)\b", re.I),
    re.compile(r"\b(?:aged?|age:)\s*(\d{1,3})\b", re.I),
    re.compile(r"\b(?:female|male|woman|man|lady|f|m)\s*,\s*(\d{1,3})\b", re.I),
    re.compile(r"\b(?:man|woman),?\s+(\d{1,3})\b", re.I),
]
_FEMALE = re.compile(r"\b(?:woman|women|female|girl|lady|mom|mother|she|her|f)\b", re.I)
_MALE = re.compile(r"\b(?:man|men|male|boy|he|his|m)\b", re.I)


@dataclass(frozen=True)
class SimpleFields:
    age: float | None
    sex: str | None  # "FEMALE" / "MALE"


def simple_fields(text: str) -> SimpleFields:
    age = None
    for pat in _AGE:
        m = pat.search(text)
        if m and 0 < int(m.group(1)) < 120:
            age = float(m.group(1))
            break
    female, male = bool(_FEMALE.search(text)), bool(_MALE.search(text))
    sex = "FEMALE" if female and not male else "MALE" if male and not female else None
    return SimpleFields(age, sex)


def filter_only(
    conn: psycopg.Connection[Any], text: str, area: str, k: int
) -> tuple[SimpleFields, int, list[tuple[str, float]]]:
    f = simple_fields(text)
    allowed = dbr.filtered_trials(conn, area, f.age, f.sex, None)
    ranked = dbr.keyword_rank(conn, sorted(allowed), text, k)
    return f, len(allowed), ranked
