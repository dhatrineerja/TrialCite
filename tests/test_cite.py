"""Tests for the citation checker. Patients and rules here are invented."""

import pytest

from matcher.cite import check, locate

CRITERIA = (
    "Inclusion Criteria:\n"
    "1. Female patients aged \\>= 18 years\n"
    "2. Prior anthracycline-based chemotherapy\n"
)
R1 = (CRITERIA.index("Female"), CRITERIA.index("years") + len("years"))
R2 = (CRITERIA.index("Prior"), CRITERIA.index("chemotherapy") + len("chemotherapy"))
PATIENT = "58-year-old woman in Chicago with stage 3 breast cancer, already had chemo (AC-T)."


def run(claimed: str, rq: str | None, pq: str | None, rule: tuple[int, int] = R1):  # type: ignore[no-untyped-def]
    return check(claimed, rq, pq, "r", CRITERIA, rule[0], rule[1], PATIENT)


def test_met_with_both_quotes_found_is_kept() -> None:
    v = run("met", "aged >= 18 years", "58-year-old woman")
    assert v.verdict == "met"
    assert v.downgraded is None
    assert v.rule_span is not None
    # The span points into the original text, escapes included.
    assert CRITERIA[v.rule_span[0] : v.rule_span[1]] == "aged \\>= 18 years"
    assert v.patient_span is not None
    assert PATIENT[v.patient_span[0] : v.patient_span[1]] == "58-year-old woman"


def test_case_and_whitespace_are_ignored() -> None:
    v = run("met", "FEMALE   patients", "58-YEAR-OLD woman")
    assert v.verdict == "met"


@pytest.mark.parametrize(
    ("rq", "pq", "why"),
    [
        (None, "58-year-old woman", "no rule quote"),
        ("aged >= 18 years", None, "no patient quote"),
        ("aged >= 21 years and male", "58-year-old woman", "rule quote not found in the rule"),
        ("aged >= 18 years", "62-year-old man", "patient quote not found"),
    ],
)
def test_missing_or_unfound_quotes_force_unknown(rq: str | None, pq: str | None, why: str) -> None:
    for claimed in ("met", "not_met"):
        v = run(claimed, rq, pq)
        assert v.verdict == "unknown"
        assert v.claimed == claimed
        assert v.downgraded is not None and why in v.downgraded
        assert v.rule_span is None and v.patient_span is None


def test_quote_from_another_rule_is_rejected() -> None:
    # The quote exists in the trial, but not in the rule being judged.
    v = run("met", "Prior anthracycline-based chemotherapy", "already had chemo", rule=R1)
    assert v.verdict == "unknown"


def test_near_exact_quote_is_accepted() -> None:
    v = run("met", "Prior anthracycline based chemotherapy", "already had chemo", rule=R2)
    assert v.verdict == "met"


def test_unknown_needs_no_quotes_and_bad_labels_become_unknown() -> None:
    assert run("unknown", None, None).verdict == "unknown"
    assert run("probably", "aged >= 18 years", "58-year-old woman").verdict == "unknown"


def test_no_met_or_not_met_without_verified_quotes() -> None:
    """Checkpoint 2: no met/not_met verdict leaves the checker without both quotes verified."""
    cases = [
        ("met", "aged >= 18 years", "58-year-old woman"),
        ("not_met", "aged >= 18 years", "invented quote"),
        ("met", "made-up rule text", "58-year-old woman"),
        ("not_met", None, None),
        ("met", "", ""),
    ]
    for claimed, rq, pq in cases:
        v = run(claimed, rq, pq)
        if v.verdict in ("met", "not_met"):
            assert v.rule_span is not None and v.patient_span is not None
            assert locate(v.rule_quote or "", CRITERIA) is not None
            assert locate(v.patient_quote or "", PATIENT) is not None


def test_locate_short_quotes_need_exact_match() -> None:
    assert locate("ECOG 1", "ECOG 0-1") is None
    assert locate("ECOG 0-1", "ECOG 0-1") is not None


def test_near_exact_quote_cannot_change_numbers_or_negation() -> None:
    from matcher.cite import locate

    rule = "Women aged 18 years or older with measurable disease"
    assert locate("Women aged 18 years or olde", rule) is not None  # spelling slip is fine
    assert locate("Women aged 21 years or older", rule) is None
    assert locate("no measurable disease present", "measurable disease present") is None
