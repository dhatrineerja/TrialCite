"""Chunking, fusion, query building and per-rule verdicts (no database, no LLM)."""

import json

from db.retrieval import RuleRow, TrialDetail, or_query
from ingest.criteria import split_criteria
from matcher.verdicts import MAX_RULES, build_prompt, judge
from retrieval.chunks import MAX_BODY_CHARS, MAX_CHUNKS, build_chunks
from retrieval.search import rrf

CRITERIA = (
    "Inclusion Criteria:\n"
    "1. Women aged 18 years or older\n"
    "2. ECOG performance status 0-1\n"
    "Exclusion Criteria:\n"
    "1. Prior chemotherapy for breast cancer\n"
)
PATIENT = "Invented patient: a 58-year-old woman with stage 3 breast cancer who already had chemo."


def trial(criteria: str = CRITERIA) -> TrialDetail:
    rules = tuple(
        RuleRow(
            r.rule_id,
            r.ordinal,
            r.section,
            r.depth,
            r.parent_ordinal,
            r.group_label,
            r.start,
            r.end,
            r.text,
        )
        for r in split_criteria("NCT09999999", criteria)
    )
    return TrialDetail(
        "NCT09999999", "Invented trial", ("Breast Cancer",), (), 18, None, "FEMALE",
        None, None, criteria, rules,
    )  # fmt: skip


def test_chunks_never_contain_exclusion_rules() -> None:
    rules = ((1, "inclusion", "Age 18 or older"), (2, "exclusion", "Prior chemotherapy"))
    chunks = build_chunks("A &amp; B trial", ("Breast Cancer",), rules)
    assert chunks == ["A & B trial. Conditions: Breast Cancer\nAge 18 or older"]


def test_chunks_split_by_size_and_are_capped() -> None:
    rules = tuple((i, "inclusion", f"rule {i} " + "x" * 500) for i in range(40))
    chunks = build_chunks("T", (), rules)
    assert len(chunks) == MAX_CHUNKS
    assert all(len(c) <= MAX_BODY_CHARS + 10 for c in chunks)


def test_trial_without_inclusion_rules_gets_header_chunk() -> None:
    assert build_chunks("T", ("C",), ((1, "exclusion", "x"),)) == ["T. Conditions: C"]


def test_rrf_rewards_agreement() -> None:
    scores = rrf([["a", "b", "c"], ["b", "c", "a"]])
    assert max(scores, key=lambda k: scores[k]) == "b"
    assert rrf([["x"], []]) == {"x": 1 / 61}


def test_or_query_is_safe_for_to_tsquery() -> None:
    q = or_query("HER2-positive (stage 3) & !chemo | 'drop'; and the")
    assert q == "(her2 <-> positive) | (stage) | (chemo) | (drop)"
    assert or_query("!!! & |") is None


def answer(*items: dict[str, object]) -> str:
    return json.dumps({"verdicts": list(items)})


def test_exclusion_met_with_quotes_is_a_conflict() -> None:
    resp = answer(
        {"n": 1, "verdict": "met", "rule_quote": "aged 18 years or older",
         "patient_quote": "58-year-old woman", "reason": "58 is over 18"},
        {"n": 3, "verdict": "met", "rule_quote": "Prior chemotherapy",
         "patient_quote": "already had chemo", "reason": "had chemo"},
    )  # fmt: skip
    v = judge(PATIENT, trial(), resp, "groq/test")
    assert v.status == "conflict"
    assert (v.n_met, v.n_not_met, v.n_unknown) == (2, 0, 1)
    exc = v.conflicts[0]
    assert exc.rule.section == "exclusion"
    start, end = exc.checked.rule_span or (0, 0)
    assert CRITERIA[start:end] == "Prior chemotherapy"
    missing = v.rules[1].checked
    assert missing.verdict == "unknown" and missing.reason == "no answer for this rule"


def test_invented_quotes_are_downgraded_and_cannot_conflict() -> None:
    resp = answer(
        {"n": 1, "verdict": "not_met", "rule_quote": "aged 21 years or older",
         "patient_quote": "58-year-old woman", "reason": "made up"},
        {"n": 3, "verdict": "met", "rule_quote": "Prior chemotherapy",
         "patient_quote": "received paclitaxel", "reason": "made up"},
    )  # fmt: skip
    v = judge(PATIENT, trial(), resp, None)
    assert v.status == "possible match"
    assert v.n_downgraded == 2 and v.n_unknown == 3


def test_bad_json_gives_all_unknown_and_an_error() -> None:
    v = judge(PATIENT, trial(), "sorry, I can't", None)
    assert v.error and v.n_unknown == 3 and v.status == "possible match"


def test_prompt_numbers_rules_and_caps_them() -> None:
    long = "Inclusion Criteria:\n" + "".join(f"{i}. rule number {i}\n" for i in range(1, 80))
    system, user, rules = build_prompt(PATIENT, trial(long))
    assert len(rules) == MAX_RULES
    assert f"{MAX_RULES}. (inclusion) rule number {MAX_RULES}" in user
    assert f"{MAX_RULES + 1}." not in user
    assert "word for word" in system
    v = judge(PATIENT, trial(long), answer(), None)
    assert v.n_not_checked == 79 - MAX_RULES


def test_expand_query_adds_stage_spellings_and_long_forms() -> None:
    from retrieval.search import expand_query

    assert expand_query("stage 3 breast cancer, had chemo") == (
        "stage 3 breast cancer, had chemo stage iii chemotherapy"
    )
    assert expand_query("Stage IIIb").endswith("stage 3b")


def test_nested_option_not_met_is_not_a_conflict() -> None:
    criteria = (
        "Inclusion Criteria:\n"
        "1. Cancer of one of these types:\n"
        "   * Lung\n"
        "   * Breast\n"
        "Exclusion Criteria:\n"
        "1. Pregnancy\n"
    )
    t = trial(criteria)
    assert [r.depth for r in t.rules] == [0, 1, 1, 0]
    resp = answer(
        {"n": 2, "verdict": "not_met", "rule_quote": "Lung", "patient_quote": "breast cancer"},
        {"n": 3, "verdict": "met", "rule_quote": "Breast", "patient_quote": "breast cancer"},
    )
    v = judge(PATIENT, t, resp, None)
    assert v.status == "possible match"
    assert [rv.rule.text for rv in v.against_in_group] == ["Lung"]
    assert "   2. (inclusion) Lung" in build_prompt(PATIENT, t)[1]


def test_inline_cohort_labels_are_groups() -> None:
    criteria = (
        "Inclusion Criteria:\n"
        "* Participants with a cancer diagnosis: Age 40 to 75\n"
        "* Participants with a cancer diagnosis: No prior treatment\n"
        "* Participants without a cancer diagnosis: Age 40 to 75\n"
        "* Participants without a cancer diagnosis: No history of cancer\n"
        "* Able to give consent: written\n"
    )
    t = trial(criteria)
    resp = answer(
        {"n": 4, "verdict": "not_met", "rule_quote": "No history of cancer",
         "patient_quote": "breast cancer"},
    )  # fmt: skip
    v = judge(PATIENT, t, resp, None)
    assert v.status == "possible match"
    assert [rv.in_group for rv in v.rules] == [True, True, True, True, False]
