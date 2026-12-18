"""Turn a free-text (fictional) patient description into structured fields.

Key fields are age, sex and condition. If any is missing, the parser returns
questions instead of guessing (PLAN.md, Stage 2). Values the LLM returns are
checked against the text where that is possible: an age is kept only if the
number appears in the description.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from matcher.llm import FallbackChain, parse_json

SYSTEM = """You extract facts about a patient from a short description written by a
clinician. Use only what the text states. Never guess or infer a value that is not
written; use null or an empty list instead. Reply with one JSON object and nothing else."""

USER = """Patient description:
<<<
{text}
>>>

Return JSON with these keys:
- "age": the age in years as a number, or null
- "sex": "female", "male", or null
- "condition": the main condition being treated, in a few words, or null
- "stage": disease stage as written (for example "stage 3", "metastatic"), or null
- "biomarkers": list of markers or subtypes as written (for example "HER2-positive")
- "prior_treatments": list of treatments already received, as written
- "current_treatments": list of treatments now being received, as written
- "comorbidities": list of other conditions, as written
- "city": the city the patient lives in or near, or null
- "region": state or province, or null
- "country": country, or null
- "other": list of any other facts that could matter for trial eligibility"""

KEY_FIELDS = ("age", "sex", "condition")
QUESTIONS = {
    "age": "How old is the patient?",
    "sex": "What is the patient's sex?",
    "condition": "What condition is the patient being treated for?",
}


@dataclass(frozen=True)
class Patient:
    text: str
    age: float | None = None
    sex: str | None = None
    condition: str | None = None
    stage: str | None = None
    biomarkers: tuple[str, ...] = ()
    prior_treatments: tuple[str, ...] = ()
    current_treatments: tuple[str, ...] = ()
    comorbidities: tuple[str, ...] = ()
    city: str | None = None
    region: str | None = None
    country: str | None = None
    other: tuple[str, ...] = ()
    dropped: tuple[str, ...] = field(default=())  # values removed because the text lacks them

    @property
    def missing(self) -> list[str]:
        return [f for f in KEY_FIELDS if getattr(self, f) in (None, "")]

    @property
    def questions(self) -> list[str]:
        return [QUESTIONS[f] for f in self.missing]

    def search_text(self) -> str:
        """What the patient's case is about, for retrieval (no location, no age)."""
        parts = [self.condition or "", self.stage or ""]
        parts += [*self.biomarkers, *self.prior_treatments, *self.current_treatments]
        return " ".join(p for p in parts if p).strip() or self.text


def _str(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _list(v: Any) -> tuple[str, ...]:
    if not isinstance(v, list):
        return ()
    return tuple(s for s in (_str(x) for x in v) if s)


def from_json(text: str, data: dict[str, Any]) -> Patient:
    """Validate the LLM's fields against the description."""
    dropped: list[str] = []
    age: float | None = None
    raw_age = data.get("age")
    if isinstance(raw_age, int | float) and 0 <= raw_age < 130:
        numbers = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}
        if float(raw_age) in numbers:
            age = float(raw_age)
        else:
            dropped.append(f"age={raw_age} (number not in the text)")
    sex = _str(data.get("sex"))
    if sex is not None:
        sex = sex.lower()
        if sex not in ("female", "male"):
            dropped.append(f"sex={sex}")
            sex = None
    return Patient(
        text=text,
        age=age,
        sex=sex,
        condition=_str(data.get("condition")),
        stage=_str(data.get("stage")),
        biomarkers=_list(data.get("biomarkers")),
        prior_treatments=_list(data.get("prior_treatments")),
        current_treatments=_list(data.get("current_treatments")),
        comorbidities=_list(data.get("comorbidities")),
        city=_str(data.get("city")),
        region=_str(data.get("region")),
        country=_str(data.get("country")),
        other=_list(data.get("other")),
        dropped=tuple(dropped),
    )


def parse_patient(text: str, llm: FallbackChain) -> Patient:
    resp = llm.complete(SYSTEM, USER.format(text=text.strip()), max_tokens=2048)
    data = parse_json(resp.text)
    if not isinstance(data, dict):
        raise ValueError("patient parser did not return a JSON object")
    return from_json(text, data)
