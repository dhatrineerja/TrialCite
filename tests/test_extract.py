import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from extract import job
from extract.export import read_rows, write_rows
from extract.fields import EXAMPLES, EXTRACT_VERSION, cues, parse
from extract.load import read_results


def answer(*facts: dict[str, Any], join: str = "all", complete: bool = True) -> str:
    return json.dumps({"facts": list(facts), "join": join, "complete": complete})


def test_prompt_examples_pass_our_own_checks() -> None:
    for question, reply in EXAMPLES:
        rule = question.split("RULE: ")[1]
        e = parse(rule, reply)
        assert e.error is None and not e.dropped
        assert len(e.facts) == len(json.loads(reply)["facts"])


def test_age_kept_with_quote_from_rule() -> None:
    e = parse(
        "Age ≥ 18 years", answer({"field": "age", "min": 18, "max": None, "quote": "Age ≥ 18"})
    )
    assert e.complete
    assert e.facts[0]["min"] == 18 and not e.facts[0]["min_exclusive"]


@pytest.mark.parametrize(
    ("rule", "exclusive"),
    [
        ("Age > 18 years", True),
        ("Age >= 18 years", False),
        ("Age \\>= 18 years", False),
        ("Older than 18 years", True),
        ("Age greater than or equal to 18", False),
        ("Aged 18 or older", False),
    ],
)
def test_exclusive_lower_age(rule: str, exclusive: bool) -> None:
    quote = rule.replace("\\", "")
    e = parse(rule, answer({"field": "age", "min": 18, "max": None, "quote": quote}))
    assert e.facts[0]["min_exclusive"] is exclusive


@pytest.mark.parametrize(
    "fact",
    [
        {"field": "age", "min": 21, "max": None, "quote": "Age 18 or older"},  # wrong number
        {"field": "age", "min": 18, "max": None, "quote": "Adults only"},  # invented quote
        {"field": "age", "min": None, "max": None, "quote": "Age 18 or older"},  # no bounds
        {"field": "age", "min": True, "max": None, "quote": "Age 18 or older"},
        {"field": "weight", "min": 18, "quote": "Age 18 or older"},  # unknown field
        {"field": "stage", "values": ["V"], "quote": "Age 18 or older"},
        {"field": "biomarker", "name": "HER2", "status": "maybe", "quote": "Age 18 or older"},
        {"field": ["age"], "quote": "Age 18 or older"},
        "age 18",
    ],
)
def test_bad_facts_are_dropped_and_rule_is_not_complete(fact: Any) -> None:
    good = {"field": "age", "min": 18, "max": None, "quote": "Age 18 or older"}
    e = parse("Age 18 or older", answer(good, fact))
    assert len(e.facts) == 1 and len(e.dropped) == 1
    assert not e.complete


def test_months_are_not_an_age_in_years() -> None:
    rule = "Infants aged 6 months or older"
    fact = {"field": "age", "min": 6, "max": None, "quote": "aged 6 months or older"}
    assert parse(rule, answer(fact)).facts == ()


@pytest.mark.parametrize("bad", ["", "no facts here", "[1]", '{"facts": 3}', '{"facts": ['])
def test_unreadable_answers_are_errors_not_crashes(bad: str) -> None:
    e = parse("Age 18 or older", bad)
    assert e.error and e.facts == () and not e.complete


def test_text_around_the_json_is_ignored() -> None:
    fact = {"field": "stage", "values": ["III", "II"], "quote": "Stage II-III"}
    e = parse("Stage II-III breast cancer", f"```json\n{answer(fact)}\n``` done")
    assert e.facts[0]["values"] == ["II", "III"]


def test_cues() -> None:
    assert cues("Age 18 or older") == ["age"]
    assert "performance_status" in cues("ECOG 0-1")
    assert "biomarker" in cues("HER2-negative disease")
    assert cues("Able to give informed consent") == []


def rule(nct: str, ordinal: int, text: str, parent: int | None = None) -> dict[str, Any]:
    return {
        "rule_id": f"{nct}-{ordinal}",
        "nct_id": nct,
        "content_hash": "h",
        "ordinal": ordinal,
        "section": "inclusion",
        "depth": 0 if parent is None else 1,
        "parent_ordinal": parent,
        "group_label": None,
        "text": text,
    }


RULES = [
    rule("NCT1", 1, "Age 18 or older"),
    rule("NCT1", 2, "Able to give consent"),
    rule("NCT2", 1, "Age 18 or older"),
    rule("NCT2", 2, "One of the following:"),
    rule("NCT2", 3, "Stage II", parent=2),
]


def test_job_sends_repeated_rules_once_and_resumes(tmp_path: Path) -> None:
    rules = job.with_parents(RULES)
    assert rules[4]["parent"] == "One of the following:"
    path = tmp_path / "answers.jsonl"
    sent: list[str] = []

    def generate(chats: Any) -> list[str]:
        if sent:
            raise RuntimeError("session ended")
        sent.extend(c[-1]["content"] for c in chats)
        return [answer({"field": "age", "min": 18, "max": None, "quote": "Age 18 or older"})]

    with pytest.raises(RuntimeError):
        job.run(rules, generate, "m", path, batch_size=1, say=lambda _: None)
    with path.open("a", encoding="utf-8") as f:
        f.write('{"key": "cut o')  # the session died while writing
    assert len(job.load_answers(path, "m")) == 1
    assert job.load_answers(path, "another model") == {}

    again: list[str] = []

    def generate2(chats: Any) -> list[str]:
        again.extend(c[-1]["content"] for c in chats)
        return [answer({"field": "stage", "values": ["II"], "quote": "Stage II"}) for _ in chats]

    job.run(rules, generate2, "m", path, say=lambda _: None)
    assert len(again) == 1 and "PARENT: One of the following:" in again[0]
    rows = job.results(rules, job.load_answers(path, "m"), "m")
    assert [r["rule_id"] for r in rows] == ["NCT1-1", "NCT2-1", "NCT2-3"]
    assert job.summary(rules, rows)["rules_by_field"] == {"age": 2, "stage": 1}


def test_export_file_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "rules.jsonl.gz"
    assert write_rows(path, reversed(RULES)) == 5
    assert read_rows(path) == RULES
    plain = tmp_path / "rules.jsonl"
    plain.write_bytes(gzip.decompress(path.read_bytes()))
    assert read_rows(plain) == RULES


def test_kaggle_notebook_is_clean_and_compiles() -> None:
    path = Path(__file__).parent.parent / "notebooks" / "extract_rules_kaggle.ipynb"
    cells = json.loads(path.read_text(encoding="utf-8"))["cells"]
    code = [c for c in cells if c["cell_type"] == "code"]
    assert code
    for c in code:
        assert c["outputs"] == []
        compile("".join(c["source"]), "cell", "exec")


def test_load_refuses_other_versions_and_mixed_models(tmp_path: Path) -> None:
    path = tmp_path / "extracted.jsonl"

    def write(*rows: dict[str, Any]) -> None:
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    good = {"version": EXTRACT_VERSION, "model": "a"}
    write(good, good)
    assert len(read_results(path)) == 2
    write(good, {**good, "version": EXTRACT_VERSION + 1})
    with pytest.raises(ValueError, match="versions"):
        read_results(path)
    write(good, {**good, "model": "b"})
    with pytest.raises(ValueError, match="models"):
        read_results(path)
