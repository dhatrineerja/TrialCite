"""Benchmark runner helpers, on tiny invented inputs (no TREC files in the repo)."""

from __future__ import annotations

from pathlib import Path

import pytest

from eval.benchmark.run import excluded_at_10, load_qrels, load_topics, measures

TOPICS = """<topics task="test">
<topic number="1">
A 50-year-old woman with
  invented breast cancer.
</topic>
<topic number="2">An invented man, 70.</topic>
</topics>
"""

QRELS = """1 0 NCT00000001 2
1 0 NCT00000002 1
1 0 NCT00000003 0
2 0 NCT00000004 2
"""


def test_topics_are_parsed_and_whitespace_collapsed(tmp_path: Path) -> None:
    p = tmp_path / "topics.xml"
    p.write_text(TOPICS, encoding="utf-8")
    assert load_topics(p) == {
        "1": "A 50-year-old woman with invented breast cancer.",
        "2": "An invented man, 70.",
    }


def test_empty_topics_file_fails(tmp_path: Path) -> None:
    p = tmp_path / "topics.xml"
    p.write_text("<topics></topics>", encoding="utf-8")
    with pytest.raises(ValueError):
        load_topics(p)


def test_qrels_and_measures(tmp_path: Path) -> None:
    p = tmp_path / "qrels.txt"
    p.write_text(QRELS, encoding="utf-8")
    qrels = load_qrels(p)
    assert qrels["1"] == {"NCT00000001": 2, "NCT00000002": 1, "NCT00000003": 0}
    run = {"1": ["NCT00000002", "NCT00000001", "NCT09999999"], "2": ["NCT00000004"]}
    m = measures(run, qrels)
    assert m["P(rel=2)@10"] == pytest.approx(0.1)  # one eligible in each top 10
    assert m["R(rel=2)@50"] == pytest.approx(1.0)
    assert m["Judged@10"] == pytest.approx((2 / 3 + 1) / 2, abs=1e-3)
    assert excluded_at_10(run, qrels) == pytest.approx(0.05)


def test_eval_command_rejects_unknown_steps() -> None:
    import pytest

    from eval.__main__ import main

    with pytest.raises(SystemExit) as e:
        main(["bench", "--steps", "download,nope"])
    assert e.value.code == 2


def test_exclusion_sample_and_score() -> None:
    from eval.benchmark.exclusion import sample, score

    ranked = {"1": [f"NCT{i:08d}" for i in range(12)]}
    qrels = {"1": {"NCT00000000": 1, "NCT00000001": 1, "NCT00000002": 2, "NCT00000011": 1}}
    picks = sample(ranked, qrels, per_grade=3)
    # only the top 10 count, so NCT00000011 is never picked
    assert sorted(picks) == [
        ("1", "NCT00000000", 1),
        ("1", "NCT00000001", 1),
        ("1", "NCT00000002", 2),
    ]
    assert sample(ranked, qrels, per_grade=3) == picks  # fixed seed

    excl_met = [{"section": "exclusion", "verdict": "met"}]
    rows = [
        {"grade": 1, "status": "conflict", "rules": excl_met, "error": None, "model": "m"},
        {"grade": 1, "status": "possible match", "rules": [], "error": None, "model": "m"},
        {"grade": 2, "status": "possible match", "rules": [], "error": None, "model": "m"},
        {"grade": 2, "status": "error", "rules": [], "error": "bad json", "model": "m"},
    ]
    s = score(rows)
    assert s["grade 1 (excluded)"]["flagged_conflict"] == 0.5
    assert s["grade 1 (excluded)"]["an_exclusion_rule_met"] == 0.5
    assert s["grade 2 (eligible)"]["trials"] == 1
    assert s["errors"] == 1
