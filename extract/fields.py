"""Turn one eligibility rule into structured facts (Stage 4).

Standard library only, plus this repository's text helpers, so the same code runs
on Kaggle and locally. The LLM is only asked for facts; code decides what is kept:

- every fact needs a quote found in the rule's own text (same check as ADR-0005);
- ages and performance scores must appear as numbers in that quote;
- anything outside the allowed values is dropped, with the reason recorded.

Facts state the rule's *own condition*, whatever its section. "Prior chemotherapy"
under exclusion gives prior_treatment/received=true; the section says it excludes.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ingest.clean import clean_text
from matcher.cite import locate

EXTRACT_VERSION = 1  # raise when the prompt, fields or checks change

FIELDS = ("age", "stage", "biomarker", "prior_treatment", "performance_status")
STAGES = ("0", "I", "II", "III", "IV", "early", "locally_advanced", "metastatic", "unresectable")
MARKERS = ("HER2", "ER", "PR", "HR", "TNBC", "BRCA", "PIK3CA", "ESR1", "PD-L1", "KI-67", "other")
STATUSES = ("positive", "negative", "low", "mutated", "wild_type")
TREATMENTS = (
    "chemotherapy",
    "endocrine",
    "her2_targeted",
    "cdk4_6",
    "immunotherapy",
    "parp",
    "other_systemic",
    "any_systemic",
    "radiotherapy",
    "surgery",
)
SCALES = ("ECOG", "KPS")
JOINS = ("all", "any")

# A rule is sent to the model only if it could hold one of the fields. The words are
# broad on purpose: a miss here can't be recovered, an extra rule only costs GPU time.
CUES: dict[str, re.Pattern[str]] = {
    "age": re.compile(r"\bage[ds]?\b|\byears?\b|\byrs?\b|\badults?\b|\belderly\b", re.I),
    "stage": re.compile(
        r"\bstages?\b|metasta|advanced|unresectable|inoperable|\bearly\b|recurren|\bDCIS\b"
        r"|in situ|\bT[0-4][a-d]?\b|\bN[0-3]\b|\bM[01]\b",
        re.I,
    ),
    "biomarker": re.compile(
        r"HER-?\s?2|ERBB2|\bER\b|\bPg?R\b|\bHR\b|estrogen|oestrogen|progesterone|"
        r"hormone[- ]?(?:receptor|positive|negative|sensitive)|triple[- ]?negative|\bTNBC\b|"
        r"BRCA|PIK3CA|ESR1|PD-?L1|Ki-?67|mutat|receptor|luminal|biomarker",
        re.I,
    ),
    "prior_treatment": re.compile(
        r"\bprior\b|previous|received|receiving|treated|treatment|therap|chemo|surg|"
        r"mastectomy|lumpectomy|resect|radiat|irradiat|undergone|\bnaive\b|exposure|"
        r"inhibitor|trastuzumab|tamoxifen|neoadjuvant|adjuvant|\blines?\b",
        re.I,
    ),
    "performance_status": re.compile(
        r"\bECOG\b|Karnofsky|\bKPS\b|performance|\bWHO\b|zubrod|lansky", re.I
    ),
}

SYSTEM = """You extract structured facts from ONE eligibility rule of a clinical trial.
Record only what the rule itself says. Never guess. Most rules have no facts: then
return {"facts": [], "join": "all", "complete": false}.

Allowed facts (every fact needs "quote": words copied exactly from the RULE line):
- {"field":"age","min":number or null,"max":number or null,"quote":"..."}
  Age of the participant in years only. Not durations such as "within 5 years".
- {"field":"stage","values":[...],"quote":"..."}
  Values: "0","I","II","III","IV","early","locally_advanced","metastatic","unresectable".
  Stage of the cancer under study. "Stage I-III" gives ["I","II","III"].
- {"field":"biomarker","name":"HER2|ER|PR|HR|TNBC|BRCA|PIK3CA|ESR1|PD-L1|KI-67|other",
  "status":"positive|negative|low|mutated|wild_type","quote":"..."}
  Triple negative is name "TNBC", status "positive". BRCA mutation is status "mutated".
- {"field":"prior_treatment","kind":"chemotherapy|endocrine|her2_targeted|cdk4_6|
  immunotherapy|parp|other_systemic|any_systemic|radiotherapy|surgery",
  "received":true or false,"quote":"..."}
  CANCER treatment BEFORE joining, not treatment of other diseases.
  "Prior chemotherapy" is received true, also in an exclusion rule.
  "No prior chemotherapy" or "chemotherapy-naive" is received false. Do not record
  planned or future treatment.
- {"field":"performance_status","scale":"ECOG|KPS","min":number or null,
  "max":number or null,"quote":"..."}

"join": "all" if every fact must hold, "any" if one of them is enough ("or").
"complete": true only if the facts cover the WHOLE rule with nothing left over: no time
limits, exceptions, doses, or other conditions.
The section and parent line are context only; never quote them.
Reply with one JSON object and nothing else."""

EXAMPLES: tuple[tuple[str, str], ...] = (
    (
        "SECTION: inclusion\nRULE: Women aged 18 to 75 years with ECOG performance status 0-1",
        '{"facts":[{"field":"age","min":18,"max":75,"quote":"aged 18 to 75 years"},'
        '{"field":"performance_status","scale":"ECOG","min":0,"max":1,'
        '"quote":"ECOG performance status 0-1"}],"join":"all","complete":false}',
    ),
    (
        "SECTION: exclusion\nRULE: Prior chemotherapy or radiotherapy within 5 years",
        '{"facts":[{"field":"prior_treatment","kind":"chemotherapy","received":true,'
        '"quote":"Prior chemotherapy"},{"field":"prior_treatment","kind":"radiotherapy",'
        '"received":true,"quote":"radiotherapy"}],"join":"any","complete":false}',
    ),
    (
        "SECTION: exclusion\nRULE: Uncontrolled hypertension or heart failure",
        '{"facts":[],"join":"all","complete":false}',
    ),
)


@dataclass(frozen=True)
class Extraction:
    facts: tuple[dict[str, Any], ...]
    join: str
    complete: bool
    dropped: tuple[str, ...]  # why claimed facts were removed
    error: str | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "facts": list(self.facts),
            "join": self.join,
            "complete": self.complete,
            "dropped": list(self.dropped),
            "error": self.error,
        }


def cues(text: str) -> list[str]:
    """Which fields a rule might hold, from its words."""
    t = clean_text(text)
    return [f for f, p in CUES.items() if p.search(t)]


def user_prompt(section: str, text: str, parent: str | None = None) -> str:
    lines = [f"SECTION: {section}"]
    if parent:
        lines.append(f"PARENT: {_one_line(parent)[:300]}")
    lines.append(f"RULE: {_one_line(text)}")
    return "\n".join(lines)


def messages(section: str, text: str, parent: str | None = None) -> list[dict[str, str]]:
    out = [{"role": "system", "content": SYSTEM}]
    for q, a in EXAMPLES:
        out += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
    out.append({"role": "user", "content": user_prompt(section, text, parent)})
    return out


def prompt_key(section: str, text: str, parent: str | None = None) -> str:
    """Rules with the same prompt share one model call."""
    return user_prompt(section, text, parent)


def _one_line(text: str) -> str:
    return " ".join(clean_text(text).split())


def parse(rule_text: str, answer: str) -> Extraction:
    """Check a model answer against the rule. Never raises on bad model output."""
    data = _json_object(answer)
    if data is None:
        return Extraction((), "all", False, (), "answer was not a JSON object")
    raw = data.get("facts")
    if not isinstance(raw, list):
        return Extraction((), "all", False, (), "no facts list")
    text = _one_line(rule_text)
    kept: list[dict[str, Any]] = []
    dropped: list[str] = []
    for item in raw:
        fact, why = _check_fact(item, text)
        if fact is None:
            dropped.append(why)
        elif fact not in kept:
            kept.append(fact)
    join = data.get("join")
    return Extraction(
        facts=tuple(kept),
        join=join if join in JOINS else "all",
        # a dropped fact means the kept ones no longer cover the whole rule
        complete=data.get("complete") is True and bool(kept) and not dropped,
        dropped=tuple(dropped),
    )


def _json_object(answer: str) -> dict[str, Any] | None:
    start = answer.find("{")
    if start < 0:
        return None
    try:
        data, _ = json.JSONDecoder().raw_decode(answer[start:])
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


Checked = tuple[dict[str, Any] | None, str]


def _check_fact(item: Any, text: str) -> Checked:
    if not isinstance(item, dict):
        return None, "fact is not an object"
    name = item.get("field")
    check = _CHECKS.get(name) if isinstance(name, str) else None
    if check is None:
        return None, f"unknown field {name!r}"
    quote = item.get("quote")
    span = locate(quote, text) if isinstance(quote, str) else None
    if span is None:
        return None, f"{name}: quote not in the rule"
    found = text[span.start : span.end]
    fact, why = check(item, found)
    if fact is None:
        return None, f"{name}: {why}"
    return {"field": name, **fact, "quote": found}, ""


def _bounds(item: dict[str, Any], quote: str, low: float, high: float) -> Checked:
    """min/max, each of which must be written in the quote."""
    numbers = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", quote)}
    out: dict[str, Any] = {}
    for key in ("min", "max"):
        v = item.get(key)
        if v is None:
            out[key] = None
            continue
        if isinstance(v, bool) or not isinstance(v, int | float) or not low <= v <= high:
            return None, f"bad {key} {v!r}"
        if float(v) not in numbers and not (key == "min" and v == low):
            return None, f"{key} {v} not in the quote"
        out[key] = v
    if out["min"] is None and out["max"] is None:
        return None, "no bounds"
    if out["min"] is not None and out["max"] is not None and out["min"] > out["max"]:
        return None, "min above max"
    return out, ""


# "over 18", "> 18" but not ">= 18", "> or = 18", "greater than or equal to 18"
_OVER = re.compile(
    r"(?:>|\b(?:over|above|older than|greater than|more than)\b)(?!\s*(?:=|or\b))", re.I
)
_UNDER = re.compile(
    r"(?:<|\b(?:under|below|younger than|less than|fewer than)\b)(?!\s*(?:=|or\b))", re.I
)


def _age(item: dict[str, Any], quote: str) -> Checked:
    out, why = _bounds(item, quote, 0, 120)
    if out is None:
        return None, why
    if re.search(r"\b(?:months?|weeks?|days?)\b", quote, re.I):
        return None, "not in years"
    out["min_exclusive"] = out["min"] is not None and bool(_OVER.search(quote))
    out["max_exclusive"] = out["max"] is not None and bool(_UNDER.search(quote))
    return out, ""


def _performance(item: dict[str, Any], quote: str) -> Checked:
    scale = item.get("scale")
    if scale not in SCALES:
        return None, f"bad scale {scale!r}"
    out, why = _bounds(item, quote, 0, 5 if scale == "ECOG" else 100)
    if out is None:
        return None, why
    out["min_exclusive"] = out["min"] is not None and bool(_OVER.search(quote))
    out["max_exclusive"] = out["max"] is not None and bool(_UNDER.search(quote))
    return {"scale": scale, **out}, ""


def _stage(item: dict[str, Any], quote: str) -> Checked:
    values = item.get("values")
    if not isinstance(values, list) or not values:
        return None, "no values"
    if any(v not in STAGES for v in values):
        return None, f"bad values {values!r}"
    return {"values": [s for s in STAGES if s in values]}, ""


def _biomarker(item: dict[str, Any], quote: str) -> Checked:
    name, status = item.get("name"), item.get("status")
    if name not in MARKERS:
        return None, f"bad name {name!r}"
    if status not in STATUSES:
        return None, f"bad status {status!r}"
    return {"name": name, "status": status}, ""


def _treatment(item: dict[str, Any], quote: str) -> Checked:
    kind, received = item.get("kind"), item.get("received")
    if kind not in TREATMENTS:
        return None, f"bad kind {kind!r}"
    if not isinstance(received, bool):
        return None, "received is not true or false"
    return {"kind": kind, "received": received}, ""


_CHECKS: dict[str, Callable[[dict[str, Any], str], Checked]] = {
    "age": _age,
    "stage": _stage,
    "biomarker": _biomarker,
    "prior_treatment": _treatment,
    "performance_status": _performance,
}
