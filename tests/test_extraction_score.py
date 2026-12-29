"""The extraction scorer and its frozen labels."""

from __future__ import annotations

from typing import Any

import pytest

from eval.labels.extraction_score import HERE, read, score, wilson
from extract.fields import _CHECKS, FIELDS

SAMPLE = read(HERE / "sample.jsonl")
LABELS = read(HERE / "labels.jsonl")


def perfect() -> list[dict[str, Any]]:
    label = {r["rule_id"]: r for r in LABELS}
    return [
        {
            "rule_id": r["rule_id"],
            "content_hash": r["content_hash"],
            "facts": [{**f, "quote": "q"} for f in label[r["rule_id"]]["facts"]],
            "join": label[r["rule_id"]]["join"] or "all",
            "complete": bool(label[r["rule_id"]]["complete"]),
        }
        for r in SAMPLE
    ]


def test_labels_cover_the_sample_with_allowed_values() -> None:
    assert [r["rule_id"] for r in LABELS] == [r["rule_id"] for r in SAMPLE]
    assert len({r["rule_id"] for r in LABELS}) == 150
    for r, rule in zip(LABELS, SAMPLE, strict=True):
        for fact in r["facts"] + r["optional"]:
            # the rule text stands in for the quote: numbers must be written there
            checked, why = _CHECKS[fact["field"]](fact, rule["text"])
            if fact["field"] in ("stage", "biomarker", "prior_treatment"):
                assert checked is not None, why
            else:
                for n in (fact["min"], fact["max"]):
                    assert n in (None, 0) or str(n) in rule["text"]
        assert r["join"] in (None, "all", "any")


def test_perfect_answers_score_one() -> None:
    out = score(SAMPLE, LABELS, perfect())
    assert out["mistakes"] == [] and out["unanswered"] == 0
    for f in FIELDS:
        assert out["fields"][f]["precision"] == out["fields"][f]["recall"] == 1.0
    assert out["join_right"][0] == out["join_right"][1] > 0
    assert out["complete_claims_right"][0] == out["complete_claims_right"][1] > 0


def test_wrong_missed_optional_and_unanswered() -> None:
    def rule(i: str, text: str) -> dict[str, Any]:
        return {"rule_id": i, "content_hash": "h", "text": text}

    def fact(name: str, status: str) -> dict[str, Any]:
        return {"field": "biomarker", "name": name, "status": status}

    sample = [rule("a", "HER2 positive"), rule("b", "ER positive"), rule("c", "Consent")]
    labels: list[dict[str, Any]] = [
        {"rule_id": "a", "facts": [fact("HER2", "positive")], "optional": [fact("ER", "low")]},
        {"rule_id": "b", "facts": [fact("ER", "positive")], "optional": []},
        {"rule_id": "c", "facts": [], "optional": []},
    ]
    labels = [{**x, "join": None, "complete": False} for x in labels]
    got = {
        "rule_id": "a",
        "content_hash": "h",
        "facts": [fact("HER2", "negative"), fact("ER", "low")],
        "join": "all",
        "complete": True,
    }
    out = score(sample, labels, [got])
    f = out["fields"]["biomarker"]
    assert (f["right"], f["wrong"], f["missed"]) == (0, 1, 1)
    assert out["unanswered"] == 1  # "b" had cues but no answer; "c" was rightly skipped
    assert out["complete_claims_right"] == [0, 1]
    with pytest.raises(ValueError, match="changed"):
        score(sample, labels, [{**got, "content_hash": "new"}])


def test_wilson() -> None:
    assert wilson(0, 0) is None
    low, high = wilson(9, 10) or (0, 0)
    assert 0.59 < low < 0.61 and 0.97 < high < 0.99
