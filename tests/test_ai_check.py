"""Agreement maths for the AI label check (invented grades)."""

import math
from collections.abc import Iterator
from pathlib import Path

import pytest

from eval.labels.ai_check import kappa, system_prompt


def test_kappa_perfect_chance_and_worked_example() -> None:
    assert kappa([0, 1, 2, 2], [0, 1, 2, 2]) == 1.0
    # observed 0.5; expected 0.5 (each rater says 0 half the time) -> kappa 0
    assert kappa([0, 0, 1, 1], [0, 1, 0, 1]) == 0.0
    # 10 items, 8 agree: po = 0.8; a and b are each 5x2 5x0 -> pe = 0.5
    a = [2] * 5 + [0] * 5
    b = [2] * 4 + [0] + [0] * 4 + [2]
    assert math.isclose(kappa(a, b), 0.6)
    assert math.isnan(kappa([], []))


def test_system_prompt_carries_the_guide_rules() -> None:
    p = system_prompt()
    assert "Only what the case text says" in p
    assert "## 4." not in p  # stops before the rule-label section
    assert '"grade"' in p


def test_ask_retries_empty_answers_and_caches_only_readable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eval.labels import ai_check
    from matcher.llm import Cache, LLMResponse

    monkeypatch.setattr("eval.labels.ai_check.time.sleep", lambda s: None)
    replies = iter(["", '{"grade": 1, "deciding_rule": "Age 18-60", "reason": "too old"}'])

    class Fake:
        def complete(self, system: str, user: str, max_tokens: int) -> LLMResponse:
            return LLMResponse(next(replies), "fake", "m", None, None, 0.0)

    cache = Cache(tmp_path / "c.sqlite")
    got = ai_check.ask(Fake(), cache, "sys", "user")
    assert got is not None and got[0]["grade"] == 1
    hit = cache.get(cache.key("sys", "user"))
    assert hit is not None and '"grade": 1' in hit.text
    # a second call is answered from the cache, without the model
    assert ai_check.ask(Fake(), cache, "sys", "user")[0]["grade"] == 1  # type: ignore[index]


def test_daily_wait_reads_groq_messages() -> None:
    from eval.labels.ai_check import daily_wait

    msg = (
        "Rate limit reached ... on tokens per day (TPD): Limit 200000. Please try again in 7m12.5s."
    )
    assert daily_wait(msg) == 7 * 60 + 12.5
    assert daily_wait("tokens per day (TPD) ... Please try again in 34.992s") == 34.992
    assert daily_wait("tokens per minute (TPM) ... try again in 2s") is None
    assert daily_wait("tokens per day, no time given") is None


def test_ask_survives_a_dropped_connection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from http.client import RemoteDisconnected

    from eval.labels import ai_check
    from matcher.llm import Cache, LLMResponse

    monkeypatch.setattr("eval.labels.ai_check.time.sleep", lambda s: None)
    calls: Iterator[Exception | str] = iter(
        [RemoteDisconnected("closed"), '{"grade": 2, "reason": "fits"}']
    )

    class Flaky:
        def complete(self, system: str, user: str, max_tokens: int) -> LLMResponse:
            item = next(calls)
            if isinstance(item, Exception):
                raise item
            return LLMResponse(item, "fake", "m", None, None, 0.0)

    got = ai_check.ask(Flaky(), Cache(tmp_path / "c.sqlite"), "s", "u")
    assert got is not None and got[0]["grade"] == 2
