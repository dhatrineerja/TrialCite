"""Rules checked in code from extracted facts."""

from __future__ import annotations

from typing import Any

import pytest

from matcher.patient import Patient
from matcher.structured import decide


def age(low: int | None, high: int | None, quote: str, over: bool = False) -> dict[str, Any]:
    return {
        "field": "age", "min": low, "max": high, "quote": quote,
        "min_exclusive": over, "max_exclusive": False,
    }  # fmt: skip


def ecog(high: int, quote: str) -> dict[str, Any]:
    return {**age(0, high, quote), "field": "performance_status", "scale": "ECOG"}


def stage(values: list[str], quote: str) -> dict[str, Any]:
    return {"field": "stage", "values": values, "quote": quote}


def marker(name: str, status: str, quote: str) -> dict[str, Any]:
    return {"field": "biomarker", "name": name, "status": status, "quote": quote}


def had(kind: str, received: bool, quote: str) -> dict[str, Any]:
    return {"field": "prior_treatment", "kind": kind, "received": received, "quote": quote}


def verdict(
    rule: str, facts: list[dict[str, Any]], patient: Patient, complete: bool, join: str = "all"
) -> str | None:
    d = decide(rule, {"facts": facts, "join": join, "complete": complete}, patient)
    if d is None:
        return None
    assert d.rule_quote in rule and d.patient_quote.lower() in patient.text.lower()
    return d.verdict


ANA = Patient(
    text="62-year-old woman with stage II HER2-positive breast cancer. ECOG 1. "
    "Had chemotherapy and a lumpectomy; no radiation.",
    age=62,
    stage="stage II",
    biomarkers=("HER2-positive",),
    prior_treatments=("chemotherapy", "lumpectomy", "radiation"),
)


def test_age_and_performance() -> None:
    assert verdict("Age 18 or older", [age(18, None, "18 or older")], ANA, True) == "met"
    assert verdict("Aged 18-60, female", [age(18, 60, "Aged 18-60")], ANA, False) == "not_met"
    assert verdict("Aged > 62", [age(62, None, "> 62", over=True)], ANA, True) == "not_met"
    assert verdict("ECOG 0-1", [ecog(1, "ECOG 0-1")], ANA, True) == "met"
    assert verdict("ECOG 0", [ecog(0, "ECOG 0")], ANA, True) == "not_met"
    vague = Patient(text="Woman, 62 lymph nodes. ECOG 1-2", age=62)
    assert verdict("Age 18 or older", [age(18, None, "18 or older")], vague, True) is None
    assert verdict("ECOG 0-1", [ecog(1, "ECOG 0-1")], vague, True) is None


def test_incomplete_rules_are_not_met_only_without_a_way_out() -> None:
    f = [age(18, 60, "Aged 18-60")]
    assert verdict("Aged 18-60 with good organ function", f, ANA, False) == "not_met"
    assert verdict("Aged 18-60, unless fit for surgery", f, ANA, False) is None
    assert verdict("Aged 18-60 or with BRCA mutation", f, ANA, False) is None
    assert (
        verdict("Age 18 or older, consenting", [age(18, None, "18 or older")], ANA, False) is None
    )


def test_join_any() -> None:
    rule = "Stage IV or ECOG 2"
    two = {**ecog(2, "ECOG 2"), "min": 2}
    facts = [stage(["IV"], "Stage IV"), two]
    assert verdict(rule, facts, ANA, True, "any") == "not_met"
    assert verdict(rule, facts, ANA, False, "any") is None
    assert (
        verdict("Stage II or ECOG 2", [stage(["II"], "Stage II"), two], ANA, True, "any") == "met"
    )


@pytest.mark.parametrize(
    ("words", "text", "values", "want"),
    [
        ("stage II", "Stage II cancer", ["early"], "met"),
        ("stage II", "Stage II cancer", ["IV", "metastatic"], "not_met"),
        ("stage II", "Stage II cancer", ["locally_advanced", "metastatic"], None),
        ("stage II", "Stage II in 2015, now spread to bone", ["IV"], None),
        ("stage IIIA", "Stage IIIA cancer", ["III"], "met"),
        ("metastatic", "metastatic breast cancer", ["IV"], "met"),
        ("metastatic", "metastatic breast cancer", ["I", "II", "III"], "not_met"),
        ("metastatic", "it spread to her lungs", ["IV"], None),  # words not in the text
        ("stage II-III", "stage II-III cancer", ["III"], None),
    ],
)
def test_stage(words: str, text: str, values: list[str], want: str | None) -> None:
    assert verdict("Stage X", [stage(values, "Stage X")], Patient(text, stage=words), True) == want


def test_biomarkers() -> None:
    def check(words: str, name: str, status: str) -> str | None:
        p = Patient(f"Woman with {words} cancer", biomarkers=(words,))
        return verdict("Marker rule", [marker(name, status, "Marker")], p, True)

    assert check("HER2-positive", "HER2", "positive") == "met"
    assert check("HER2-positive", "TNBC", "positive") == "not_met"
    assert check("triple-negative", "HER2", "positive") == "not_met"
    assert check("triple-negative", "HR", "negative") == "met"
    assert check("ER-positive", "HR", "positive") == "met"
    assert check("HR-positive", "ER", "positive") is None
    assert check("HER2-low", "HER2", "negative") is None
    assert check("BRCA1 mutation", "BRCA", "mutated") == "met"
    assert check("no BRCA1 mutation", "BRCA", "mutated") is None
    assert check("HER2-positive", "PIK3CA", "mutated") is None


def test_treatments() -> None:
    chemo = [had("chemotherapy", True, "chemotherapy")]
    assert verdict("Prior chemotherapy", chemo, ANA, True) == "met"
    assert verdict("Prior chemotherapy within 5 years", chemo, ANA, False) is None
    # "no radiation" must not count as radiation, and is not proof either way here
    assert verdict("Prior radiation", [had("radiotherapy", True, "radiation")], ANA, True) is None
    none = [had("chemotherapy", False, "No prior chemotherapy")]
    assert verdict("No prior chemotherapy", none, ANA, True) == "not_met"
    assert verdict("No prior chemotherapy for advanced disease", none, ANA, False) is None
    assert verdict("No prior chemotherapy", none, Patient("Woman, 40"), True) is None


def test_untrusted_fields_and_errors_are_left_to_the_llm() -> None:
    both = {
        "facts": [age(18, None, "18 or older"), ecog(1, "ECOG 0-1")],
        "join": "all",
        "complete": True,
    }
    rule = "18 or older, ECOG 0-1"
    assert decide(rule, both, ANA) is not None
    assert decide(rule, both, ANA, fields=("age",)) is None
    assert decide(rule, {**both, "error": "bad"}, ANA) is None
    assert decide(rule, {**both, "facts": []}, ANA) is None
