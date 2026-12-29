"""Check a rule in code, from its extracted facts (Stage 4). Not wired in yet.

`decide` returns a verdict only when the facts and the patient description settle
the rule; otherwise None, and the rule goes to the LLM as before. It errs on the
side of None:

- *met* needs facts that cover the whole rule (`complete`);
- *not met* needs a false fact that must hold (`join` = all), and nothing left in
  the rule that reads like an alternative or an exception;
- "no prior chemotherapy for advanced disease" can't fail a patient who had
  chemotherapy earlier: a "not received" fact fails only when it covers the rule;
- a treatment the description doesn't mention is unknown, never "not received";
- every verdict carries a rule quote and a patient quote, for matcher.cite.check.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from matcher.cite import locate
from matcher.patient import Patient

FIELDS = ("age", "stage", "biomarker", "prior_treatment", "performance_status")


@dataclass(frozen=True)
class Decision:
    verdict: Literal["met", "not_met"]
    rule_quote: str
    patient_quote: str
    reason: str


# True/false and the patient's words that show it, or None when it can't be told
Truth = tuple[bool, str] | None

_LEFTOVER = re.compile(
    r"\b(?:or|unless|except\w*|exclud\w*|allow\w*|permit\w*|eligible|may|if|cohort|arm|part)\b",
    re.I,
)
_NOT_HAD = re.compile(
    r"\b(?:no|not|never|without|declin\w*|refus\w*|plan\w*|schedul\w*|naive|awaiting|consider\w*)\b",
    re.I,
)


def decide(
    rule_text: str,
    extraction: Mapping[str, Any],
    patient: Patient,
    fields: Collection[str] = FIELDS,
) -> Decision | None:
    """`fields` limits this to the kinds of fact whose extraction proved reliable."""
    facts = extraction["facts"]
    if not facts or extraction.get("error"):
        return None
    trusted = [f for f in facts if f["field"] in fields]
    complete = bool(extraction["complete"]) and len(trusted) == len(facts)
    truths = [(f, _truth(f, patient, complete)) for f in trusted]
    true = [(f, t[1]) for f, t in truths if t is not None and t[0]]
    false = [(f, t[1]) for f, t in truths if t is not None and not t[0]]

    def result(verdict: Literal["met", "not_met"], at: tuple[Any, str]) -> Decision:
        fact, quote = at
        return Decision(verdict, fact["quote"], quote, f"checked in code: {fact['field']}")

    if extraction["join"] == "any":
        if complete and true:
            return result("met", true[0])
        if complete and len(false) == len(facts):
            return result("not_met", false[0])
        return None
    if false and (complete or not _LEFTOVER.search(_rest(rule_text, facts))):
        return result("not_met", false[0])
    if complete and len(true) == len(facts):
        return result("met", true[0])
    return None


def _rest(rule_text: str, facts: list[dict[str, Any]]) -> str:
    """The rule without the words its facts already cover."""
    text = " ".join(rule_text.split())
    for f in facts:
        text = text.replace(f["quote"], " ")
    return text


def _truth(fact: Mapping[str, Any], patient: Patient, complete: bool) -> Truth:
    name = fact["field"]
    if name == "age":
        return _age(fact, patient)
    if name == "performance_status":
        return _performance(fact, patient)
    if name == "stage":
        return _stage(fact, patient)
    if name == "biomarker":
        return _biomarker(fact, patient)
    if name == "prior_treatment":
        return _treatment(fact, patient, complete)
    return None


def _within(value: float, fact: Mapping[str, Any]) -> bool:
    low, high = fact["min"], fact["max"]
    if low is not None and (value < low or (fact["min_exclusive"] and value == low)):
        return False
    return not (high is not None and (value > high or (fact["max_exclusive"] and value == high)))


def _age(fact: Mapping[str, Any], patient: Patient) -> Truth:
    if patient.age is None:
        return None
    m = re.search(
        rf"\b{patient.age:g}[\s-]*(?:years?|yrs?|y/?o)\b(?:[\s-]*old\b)?|\bage[d:]?\s*{patient.age:g}\b",
        patient.text,
        re.I,
    )
    return (_within(patient.age, fact), m.group()) if m else None


_SCALE = {
    "ECOG": re.compile(r"\bECOG\b[^\d.;,]{0,30}([0-5])\b(?!\s*(?:-|to|or|/|\u2013)\s*\d)", re.I),
    "KPS": re.compile(
        r"\b(?:KPS|Karnofsky)\b[^\d.;,]{0,30}(\d{2,3})\b(?!\s*(?:-|to|or|/|\u2013)\s*\d)", re.I
    ),
}


def _performance(fact: Mapping[str, Any], patient: Patient) -> Truth:
    found = list(_SCALE[fact["scale"]].finditer(patient.text))
    if len(found) != 1:
        return None
    return _within(float(found[0].group(1)), fact), found[0].group()


_ROMAN = {"1": "I", "2": "II", "3": "III", "4": "IV"}
_STAGE_WORD = re.compile(
    r"\bstage\s*(IV|I{1,3}|[0-4])(?:[ABC]\d?)?\b(?!\s*(?:-|to|or|/|\u2013))", re.I
)
_SPREAD = re.compile(r"metasta|spread|recur|relaps|came back|come back|progress|advanced", re.I)


def _stage(fact: Mapping[str, Any], patient: Patient) -> Truth:
    if not patient.stage or locate(patient.stage, patient.text) is None:
        return None
    numbers = {_ROMAN.get(m, m.upper()) for m in _STAGE_WORD.findall(patient.stage)}
    metastatic = re.fullmatch(
        r"metastatic(?: (?:breast )?(?:cancer|disease))?", patient.stage, re.I
    )
    if metastatic or numbers == {"IV"}:
        true, false = {"IV", "metastatic"}, {"0", "I", "II", "III", "early"}
    elif len(numbers) == 1 and not _SPREAD.search(patient.text):
        # an old stage doesn't describe a cancer that has since come back or spread
        now = numbers.pop()
        true = {now, "early"} if now in ("I", "II") else {now}
        false = {"0", "I", "II", "III", "IV", "metastatic"} - true
    else:
        return None
    values = set(fact["values"])
    if values & true:
        return True, patient.stage
    return (False, patient.stage) if values <= false else None


_NAMES = {
    "HER2": r"HER-?\s?2(?:/neu)?|ERBB2",
    "ER": r"(?:o?estrogen[- ]receptor|ER)",
    "PR": r"(?:progesterone[- ]receptor|PR|PgR)",
    "HR": r"(?:hormone[- ]receptor|HR)",
    "PD-L1": r"PD-?L1",
}
_STATUS = r"[\s:-]*(?:is\s+)?(positive|negative|low)\b"
_MARKERS = {n: re.compile(rf"\b(?:{p}){_STATUS}", re.I) for n, p in _NAMES.items()}
_TNBC = re.compile(r"triple[- ]negative|\bTNBC\b", re.I)
_MUTATED = {
    "BRCA": re.compile(
        r"\bBRCA\s?[12]?(?:/2)?\b[\w\s-]{0,20}\b(?:mutation|mutated|mutant)\b", re.I
    ),
    "PIK3CA": re.compile(r"\bPIK3CA\b[\w\s-]{0,20}\b(?:mutation|mutated|mutant)\b", re.I),
    "ESR1": re.compile(r"\bESR1\b[\w\s-]{0,20}\b(?:mutation|mutated|mutant)\b", re.I),
}


def _markers(patient: Patient) -> dict[str, tuple[str, str]]:
    """Marker -> (status, the patient's words). Contradicting mentions are left out."""
    out: dict[str, tuple[str, str]] = {}
    clash: set[str] = set()

    def add(name: str, status: str, quote: str) -> None:
        if name in out and out[name][0] != status:
            clash.add(name)
        out.setdefault(name, (status, quote))

    for words in patient.biomarkers:
        if locate(words, patient.text) is None or re.search(
            r"\b(?:no|not|unknown|pending)\b", words, re.I
        ):
            continue
        for name, pattern in _MARKERS.items():
            for m in pattern.finditer(words):
                add(name, m.group(1).lower(), words)
        for name, pattern in _MUTATED.items():
            if pattern.search(words):
                add(name, "mutated", words)
        if _TNBC.search(words):
            add("TNBC", "positive", words)
            for name in ("HER2", "ER", "PR", "HR"):
                add(name, "negative", words)
    for name in ("ER", "PR"):
        if name in out and out[name][0] == "positive":
            add("HR", *out[name])
    for name in ("HER2", "ER", "PR", "HR"):
        if name in out and out[name][0] == "positive":
            add("TNBC", "negative", out[name][1])
    return {n: v for n, v in out.items() if n not in clash}


def _biomarker(fact: Mapping[str, Any], patient: Patient) -> Truth:
    if fact["name"] == "other" or (have := _markers(patient).get(fact["name"])) is None:
        return None
    status, quote = have
    if status == fact["status"]:
        return True, quote
    # HER2-low is counted as negative by some trials and not by others
    if {status, fact["status"]} in ({"positive", "negative"}, {"positive", "low"}):
        return False, quote
    return None


_SYSTEMIC = {
    "chemotherapy": r"chemo(?:therapy)?\b|taxel\b|anthracycline|taxane|rubicin\b|capecitabine"
    r"|carboplatin|cyclophosphamide",
    "endocrine": r"tamoxifen|letrozole|anastrozole|exemestane|fulvestrant|aromatase inhibitor"
    r"|endocrine therapy|hormone therapy",
    "her2_targeted": r"trastuzumab|pertuzumab|tucatinib|lapatinib|neratinib",
    "cdk4_6": r"ciclib\b|CDK\s?4/6",
    "immunotherapy": r"pembrolizumab|atezolizumab|nivolumab|immunotherapy",
    "parp": r"parib\b|PARP inhibitor",
}
_KINDS = {
    **_SYSTEMIC,
    "any_systemic": "|".join(_SYSTEMIC.values()),
    "radiotherapy": r"radiation|radiotherapy",
    "surgery": r"mastectomy|lumpectomy|surgery",
}


def _treatment(fact: Mapping[str, Any], patient: Patient, complete: bool) -> Truth:
    pattern = _KINDS.get(fact["kind"])
    if pattern is None:
        return None
    for words in patient.prior_treatments:
        if not re.search(pattern, words, re.I) or _NOT_HAD.search(words):
            continue
        span = locate(words, patient.text)
        if span is None or _NOT_HAD.search(patient.text[max(0, span.start - 40) : span.start]):
            continue
        if fact["received"]:
            return True, words
        return (False, words) if complete else None
    return None
