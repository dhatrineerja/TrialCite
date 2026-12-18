"""Tests for patient parsing. The patients are fictional."""

from matcher.patient import from_json

TEXT = "58-year-old woman in Chicago with stage 3 breast cancer, already had chemo."


def test_fields_from_json() -> None:
    p = from_json(
        TEXT,
        {
            "age": 58,
            "sex": "Female",
            "condition": "breast cancer",
            "stage": "stage 3",
            "prior_treatments": ["chemo"],
            "city": "Chicago",
            "biomarkers": None,
        },
    )
    assert p.age == 58 and p.sex == "female" and p.city == "Chicago"
    assert p.prior_treatments == ("chemo",)
    assert p.biomarkers == ()
    assert p.missing == []
    assert "breast cancer" in p.search_text() and "Chicago" not in p.search_text()


def test_age_not_in_text_is_dropped() -> None:
    p = from_json(TEXT, {"age": 60, "sex": "female", "condition": "breast cancer"})
    assert p.age is None
    assert p.missing == ["age"]
    assert any("age=60" in d for d in p.dropped)


def test_missing_key_fields_give_questions() -> None:
    p = from_json("Woman with breast cancer.", {"sex": "female", "condition": "breast cancer"})
    assert p.missing == ["age"]
    assert p.questions == ["How old is the patient?"]
    q = from_json("Has had two rounds of chemotherapy.", {})
    assert q.missing == ["age", "sex", "condition"]


def test_bad_values_are_ignored() -> None:
    p = from_json(TEXT, {"age": "fifty-eight", "sex": "unknown", "condition": "  "})
    assert p.age is None and p.sex is None and p.condition is None
