"""Tests for the fallback chain, the region rule and the cache. No network."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from matcher.llm import (
    AllProvidersFailed,
    Cache,
    FallbackChain,
    GeminiProvider,
    GroqProvider,
    LLMError,
    LLMResponse,
    RateLimited,
    gemini_allowed,
    parse_json,
)


@dataclass
class Fake:
    name: str
    is_gemini: bool = False
    fail: list[Exception] = field(default_factory=list)
    calls: int = 0

    def complete(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        self.calls += 1
        if self.fail:
            raise self.fail.pop(0)
        return LLMResponse('{"ok": true}', "fake", self.name, 10, 5, 0.01)


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += s


def chain(*providers: Fake, allow_gemini: bool = False, **kw: Any) -> FallbackChain:
    clock = Clock()
    return FallbackChain(
        list(providers), allow_gemini=allow_gemini, clock=clock, sleep=clock.sleep, **kw
    )


def test_main_model_forced_to_fail_falls_back() -> None:
    """Checkpoint 2: the fallback works when the main LLM is forced to fail."""
    main = Fake("main", fail=[LLMError("HTTP 500")])
    second = Fake("second")
    c = chain(main, second)
    resp = c.complete("s", "u")
    assert resp.model == "second"
    assert c.log[-1]["model"] == "fake/second"
    assert c.log[-1]["skipped"] == ["main"]


def test_rate_limited_provider_is_skipped_then_cooled_down() -> None:
    main = Fake("main", fail=[RateLimited("429", retry_after_s=30)])
    second = Fake("second")
    c = chain(main, second)
    c.complete("s", "u1")
    c.complete("s", "u2")
    assert main.calls == 1  # still cooling down on the second call
    assert second.calls == 2


def test_waits_for_cooldown_when_everything_is_limited() -> None:
    only = Fake("only", fail=[RateLimited("429", retry_after_s=5)])
    c = chain(only)
    assert c.complete("s", "u").model == "only"
    assert only.calls == 2


def test_all_failing_raises_with_every_attempt() -> None:
    a = Fake("a", fail=[LLMError("x")] * 10)
    b = Fake("b", fail=[LLMError("y")] * 10)
    c = chain(a, b, max_waits=1)
    with pytest.raises(AllProvidersFailed) as e:
        c.complete("s", "u")
    assert {name for name, _ in e.value.attempts} == {"a", "b"}


def test_gemini_is_skipped_unless_allowed() -> None:
    groq = Fake("groq", fail=[LLMError("down")] * 10)
    gem = Fake("gem", is_gemini=True)
    with pytest.raises(AllProvidersFailed):
        chain(groq, gem, max_waits=0).complete("s", "u")
    assert gem.calls == 0
    groq2 = Fake("groq", fail=[LLMError("down")])
    assert chain(groq2, gem, allow_gemini=True).complete("s", "u").model == "gem"


@pytest.mark.parametrize(
    ("country", "allowed"),
    [("IN", True), ("us", True), ("DE", False), ("FR", False), ("NO", False), ("CH", False),
     ("GB", False), (None, False), ("", False), ("XYZ", False)],
)  # fmt: skip
def test_region_rule_fails_closed(country: str | None, allowed: bool) -> None:
    assert gemini_allowed(country) is allowed


def test_cache_returns_answer_without_calling(tmp_path: Path) -> None:
    p = Fake("p")
    c = chain(p, cache=Cache(tmp_path / "c.sqlite"))
    first = c.complete("s", "u")
    second = c.complete("s", "u")
    assert p.calls == 1
    assert not first.cached and second.cached
    assert second.model == "p"
    assert c.log[-1]["cached"] is True


def test_groq_request_shape() -> None:
    seen: dict[str, Any] = {}

    def post(url: str, headers: dict[str, str], body: dict[str, Any], t: float) -> Any:
        seen.update(url=url, headers=headers, body=body)
        return {
            "choices": [{"message": {"content": "{}"}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 1},
        }

    r = GroqProvider("openai/gpt-oss-20b", "k", post=post).complete("sys", "usr", 100)
    assert r.input_tokens == 3
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["reasoning_effort"] == "low"
    assert seen["headers"]["Authorization"] == "Bearer k"


def test_gemma_gets_system_text_inline() -> None:
    seen: dict[str, Any] = {}

    def post(url: str, headers: dict[str, str], body: dict[str, Any], t: float) -> Any:
        seen.update(body=body)
        return {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}

    GeminiProvider("gemma-4-31b-it", "k", post=post).complete("SYS", "USR", 100)
    assert "systemInstruction" not in seen["body"]
    assert seen["body"]["contents"][0]["parts"][0]["text"].startswith("SYS")


def test_parse_json_tolerates_fences() -> None:
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure:\n{"a": [1]}') == {"a": [1]}
