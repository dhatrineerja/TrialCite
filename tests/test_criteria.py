"""Tests for the eligibility-text splitter.

All criteria text here is invented for the tests; none is copied from a real trial.
Several cases come from outside oncology (ADR-0001, design rule 5).
"""

from ingest.criteria import Rule, split_criteria


def check_invariants(criteria: str, rules: list[Rule]) -> None:
    ids = [r.rule_id for r in rules]
    assert len(ids) == len(set(ids)), "rule IDs must be unique"
    for r in rules:
        assert criteria[r.start : r.end] == r.text, "text must equal its slice"
        assert r.text == r.text.strip()
        assert r.text
    assert [r.ordinal for r in rules] == list(range(1, len(rules) + 1))


def texts(rules: list[Rule]) -> list[str]:
    return [r.text for r in rules]


def test_standard_numbered_sections() -> None:
    criteria = (
        "Inclusion Criteria:\n\n"
        "1. Adults aged 18 years or older;\n"
        "2. ECOG performance status 0-1.\n\n"
        "Exclusion Criteria:\n\n"
        "1. Pregnancy or breastfeeding.\n"
        "2. Prior treatment with drug X.\n"
    )
    rules = split_criteria("NCT00000001", criteria)
    check_invariants(criteria, rules)
    assert texts(rules) == [
        "Adults aged 18 years or older;",
        "ECOG performance status 0-1.",
        "Pregnancy or breastfeeding.",
        "Prior treatment with drug X.",
    ]
    assert [r.section for r in rules] == ["inclusion", "inclusion", "exclusion", "exclusion"]
    assert rules[0].group_label == "Inclusion Criteria"


def test_nested_bullets_record_parent_and_depth() -> None:
    criteria = (
        "Inclusion Criteria:\n\n"
        "* Adequate organ function, defined as:\n"
        "  * Neutrophils >= 1.5 x 10^9/L\n"
        "  * Platelets >= 100 x 10^9/L\n"
        "    * measured within 14 days\n"
        "* Able to swallow tablets\n"
    )
    rules = split_criteria("NCT00000002", criteria)
    check_invariants(criteria, rules)
    assert [r.depth for r in rules] == [0, 1, 1, 2, 0]
    assert [r.parent_ordinal for r in rules] == [None, 1, 1, 3, None]


def test_numbered_rules_with_star_children() -> None:
    criteria = (
        "Exclusion Criteria:\n"
        "1. Any of the following within 6 months:\n"
        "   * myocardial infarction\n"
        "   * stroke\n"
        "2. Uncontrolled hypertension\n"
    )
    rules = split_criteria("NCT00000003", criteria)
    check_invariants(criteria, rules)
    assert [(r.depth, r.parent_ordinal) for r in rules] == [(0, None), (1, 1), (1, 1), (0, None)]
    assert all(r.section == "exclusion" for r in rules)


def test_no_headings_stay_unspecified() -> None:
    criteria = "- Type 2 diabetes for at least 1 year\n- HbA1c between 7% and 10%\n"
    rules = split_criteria("NCT00000004", criteria)
    check_invariants(criteria, rules)
    assert [r.section for r in rules] == ["unspecified", "unspecified"]


def test_rules_before_first_exclusion_heading_are_inclusion() -> None:
    criteria = (
        "* Heart failure with reduced ejection fraction (LVEF <= 40%)\n"
        "* NYHA class II-IV\n"
        "Exclusion Criteria:\n"
        "* Heart transplant recipient\n"
    )
    rules = split_criteria("NCT00000005", criteria)
    check_invariants(criteria, rules)
    assert [r.section for r in rules] == ["inclusion", "inclusion", "exclusion"]


def test_heading_written_as_bullet() -> None:
    criteria = (
        "* Inclusion criteria:\n\n"
        "  * Women aged 40-74 attending screening.\n"
        "* Exclusion criteria:\n\n"
        "  * Prior breast surgery.\n"
    )
    rules = split_criteria("NCT00000006", criteria)
    check_invariants(criteria, rules)
    assert texts(rules) == ["Women aged 40-74 attending screening.", "Prior breast surgery."]
    assert [r.section for r in rules] == ["inclusion", "exclusion"]
    assert [r.depth for r in rules] == [0, 0]


def test_heading_variants() -> None:
    criteria = (
        "KEY INCLUSION CRITERIA\n"
        "1. Age 50-85\n"
        "NON-INCLUSION CRITERIA:\n"
        "1. Dementia diagnosis\n"
        "Healthy Volunteer Inclusion Criteria\n"
        "1. No chronic illness\n"
    )
    rules = split_criteria("NCT00000007", criteria)
    check_invariants(criteria, rules)
    assert [r.section for r in rules] == ["inclusion", "exclusion", "inclusion"]


def test_heading_with_text_on_same_line_and_na_dropped() -> None:
    criteria = "Inclusion criteria: adults with asthma\nExclusion criteria: N/A\n"
    rules = split_criteria("NCT00000008", criteria)
    check_invariants(criteria, rules)
    assert texts(rules) == ["adults with asthma"]
    assert rules[0].section == "inclusion"


def test_heading_followed_by_preamble_is_a_label() -> None:
    criteria = (
        "Inclusion criteria: participants must meet all of the criteria below:\n"
        "* aged 40 or older\n"
        "Exclusion criteria: anyone with the following is excluded:\n"
        "* prior chest radiation\n"
    )
    rules = split_criteria("NCT00000019", criteria)
    check_invariants(criteria, rules)
    assert texts(rules) == ["aged 40 or older", "prior chest radiation"]
    assert rules[0].group_label == "participants must meet all of the criteria below"
    assert [r.section for r in rules] == ["inclusion", "exclusion"]


def test_punctuation_only_lines_are_ignored() -> None:
    criteria = "Exclusion Criteria:\n1. Uncontrolled asthma.\n\n    \\-\n---\n"
    rules = split_criteria("NCT00000020", criteria)
    check_invariants(criteria, rules)
    assert texts(rules) == ["Uncontrolled asthma."]


def test_label_lines_group_rules() -> None:
    criteria = (
        "Inclusion Criteria:\n"
        "Participants with prediabetes will be those who:\n"
        "1. are 25 to 59 years of age;\n"
        "2. have a BMI of 23 to 45 kg/m2.\n"
    )
    rules = split_criteria("NCT00000009", criteria)
    check_invariants(criteria, rules)
    assert texts(rules) == ["are 25 to 59 years of age;", "have a BMI of 23 to 45 kg/m2."]
    assert {r.group_label for r in rules} == {"Participants with prediabetes will be those who"}
    assert all(r.section == "inclusion" for r in rules)


def test_wrapped_continuation_lines_join_the_rule() -> None:
    criteria = (
        "Inclusion Criteria:\n"
        "1. Documented coronary artery disease, confirmed by\n"
        "   angiography or prior revascularisation\n"
        "2. Stable medication for 4 weeks\n"
    )
    rules = split_criteria("NCT00000010", criteria)
    check_invariants(criteria, rules)
    assert len(rules) == 2
    assert rules[0].text.endswith("prior revascularisation")
    assert "\n" in rules[0].text


def test_paragraph_text_without_bullets() -> None:
    criteria = (
        "Adults with chronic kidney disease stage 3 or 4.\n\n"
        "Not on dialysis and not expected to start within 6 months.\n"
    )
    rules = split_criteria("NCT00000011", criteria)
    check_invariants(criteria, rules)
    assert len(rules) == 2


def test_lettered_roman_and_unicode_bullets() -> None:
    criteria = (
        "Inclusion Criteria:\n"
        "a. first item\n"
        "b) second item\n"
        "iii. third item\n"
        "(4) fourth item\n"
        "\u2022 fifth item\n"
        "\u25aa sixth item\n"
    )
    rules = split_criteria("NCT00000012", criteria)
    check_invariants(criteria, rules)
    assert texts(rules) == [
        "first item",
        "second item",
        "third item",
        "fourth item",
        "fifth item",
        "sixth item",
    ]


def test_numbers_inside_text_are_not_bullets() -> None:
    criteria = "Inclusion Criteria:\n* Dose of 1.5 mg/kg\n2.5 mg tablets allowed\n"
    rules = split_criteria("NCT00000013", criteria)
    check_invariants(criteria, rules)
    # "2.5 mg ..." directly follows a rule line, so it continues that rule.
    assert len(rules) == 1


def test_crlf_and_tabs_keep_offsets_exact() -> None:
    criteria = "Inclusion Criteria:\r\n\r\n\t* Age >= 18\r\n\t\t* able to consent\r\n"
    rules = split_criteria("NCT00000014", criteria)
    check_invariants(criteria, rules)
    assert texts(rules) == ["Age >= 18", "able to consent"]
    assert rules[1].parent_ordinal == 1


def test_mixed_languages_and_symbols() -> None:
    criteria = (
        "Critères d'inclusion :\n"
        "* Patientes âgées de ≥ 18 ans\n"
        "Exclusion Criteria:\n"
        "* Embarazo o lactancia (pregnancy or breastfeeding)\n"
    )
    rules = split_criteria("NCT00000015", criteria)
    check_invariants(criteria, rules)
    # The French heading isn't recognised, so its rule waits for the
    # Exclusion heading and is then treated as inclusion.
    assert [r.section for r in rules] == ["inclusion", "exclusion"]
    assert rules[0].text == "Patientes âgées de ≥ 18 ans"


def test_duplicate_rules_get_unique_ids() -> None:
    criteria = "Exclusion Criteria:\n* Pregnancy\n* Pregnancy\n"
    rules = split_criteria("NCT00000016", criteria)
    check_invariants(criteria, rules)
    assert rules[1].rule_id == rules[0].rule_id + "-2"


def test_rule_ids_are_stable_when_other_text_changes() -> None:
    a = "Inclusion Criteria:\n1. Age >= 18\n2. Consent\n"
    b = "Inclusion Criteria:\n1. New first rule\n2. Age >= 18\n3. Consent\n"
    ids_a = {r.text: r.rule_id for r in split_criteria("NCT00000017", a)}
    ids_b = {r.text: r.rule_id for r in split_criteria("NCT00000017", b)}
    assert ids_a["Age >= 18"] == ids_b["Age >= 18"]
    assert ids_a["Consent"] == ids_b["Consent"]


def test_empty_text() -> None:
    assert split_criteria("NCT00000018", "") == []
    assert split_criteria("NCT00000018", "\n\n  \n") == []
