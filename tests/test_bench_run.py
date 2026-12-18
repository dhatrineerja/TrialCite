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
