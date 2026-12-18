"""LLM providers, the fallback chain and the region rule (ADR-0012).

Order: Groq gpt-oss-120b -> gpt-oss-20b -> qwen3.8-27b -> Gemini 3.5 Flash Lite
-> Gemini 3.1 Flash Lite. A provider that is rate-limited or fails is skipped
and cooled down for a while. Gemini is never used unless the caller says the
user's country allows it; an unknown country does not (fail closed).
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

USER_AGENT = "TrialCite (research project)"

# Gemini's free tier may not serve users in the EEA, Switzerland or the UK.
EEA_CH_UK = frozenset(
    "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE"  # EU
    " IS LI NO CH GB".split()  # EEA non-EU, Switzerland, UK
)


def gemini_allowed(country: str | None) -> bool:
    """True only for a known country outside the EEA, Switzerland and the UK."""
    if not country or len(country.strip()) != 2:
        return False
    return country.strip().upper() not in EEA_CH_UK


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    latency_s: float
    cached: bool = False


class LLMError(RuntimeError):
    pass


class RateLimited(LLMError):
    def __init__(self, message: str, retry_after_s: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_s = retry_after_s


class AllProvidersFailed(LLMError):
    def __init__(self, attempts: list[tuple[str, str]]) -> None:
        super().__init__("; ".join(f"{name}: {err}" for name, err in attempts))
        self.attempts = attempts


class Provider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def is_gemini(self) -> bool: ...

    def complete(self, system: str, user: str, max_tokens: int) -> LLMResponse: ...


Post = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]


def _http_post(url: str, headers: dict[str, str], body: dict[str, Any], timeout: float) -> Any:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **headers},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        if e.code == 429:
            ra = e.headers.get("retry-after") if e.headers else None
            raise RateLimited(f"HTTP 429 {detail}", _float(ra)) from e
        raise LLMError(f"HTTP {e.code} {detail}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise LLMError(f"network error: {e}") from e


def _float(v: str | None) -> float | None:
    try:
        return float(v) if v else None
    except ValueError:
        return None


@dataclass
class GroqProvider:
    model: str
    api_key: str
    post: Post = _http_post
    timeout: float = 120.0
    is_gemini: bool = False

    @property
    def name(self) -> str:
        return f"groq/{self.model}"

    def complete(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_completion_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        if self.model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"  # reasoning tokens count against the quota
        t = time.time()
        data = self.post(
            "https://api.groq.com/openai/v1/chat/completions",
            {"Authorization": f"Bearer {self.api_key}"},
            body,
            self.timeout,
        )
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError(f"unexpected Groq response: {str(data)[:200]}") from e
        usage = data.get("usage") or {}
        return LLMResponse(
            text=text,
            provider="groq",
            model=self.model,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            latency_s=round(time.time() - t, 2),
        )


@dataclass
class GeminiProvider:
    model: str
    api_key: str
    post: Post = _http_post
    timeout: float = 120.0
    is_gemini: bool = True

    @property
    def name(self) -> str:
        return f"gemini/{self.model}"

    def complete(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        gemma = self.model.startswith("gemma")
        config: dict[str, Any] = {"temperature": 0, "maxOutputTokens": max_tokens}
        body: dict[str, Any] = {"generationConfig": config}
        if gemma:  # Gemma models take no system instruction or JSON mode
            body["contents"] = [{"role": "user", "parts": [{"text": f"{system}\n\n{user}"}]}]
        else:
            config["responseMimeType"] = "application/json"
            body["systemInstruction"] = {"parts": [{"text": system}]}
            body["contents"] = [{"role": "user", "parts": [{"text": user}]}]
        t = time.time()
        data = self.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self.api_key},
            body,
            self.timeout,
        )
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError(f"unexpected Gemini response: {str(data)[:200]}") from e
        usage = data.get("usageMetadata") or {}
        return LLMResponse(
            text=text,
            provider="gemini",
            model=self.model,
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),
            latency_s=round(time.time() - t, 2),
        )


class Cache:
    """A small on-disk cache of LLM answers, keyed by the prompt (not the model).

    Re-runs of the same prompt don't spend quota. The stored answer records
    which model produced it.
    """

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS llm (key TEXT PRIMARY KEY, value TEXT)")
        self._db.commit()

    @staticmethod
    def key(system: str, user: str) -> str:
        return hashlib.sha256(f"{system}\x00{user}".encode()).hexdigest()

    def get(self, key: str) -> LLMResponse | None:
        with self._lock:
            row = self._db.execute("SELECT value FROM llm WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        d = json.loads(row[0])
        return LLMResponse(**{**d, "cached": True})

    def put(self, key: str, resp: LLMResponse) -> None:
        d = {k: v for k, v in resp.__dict__.items() if k != "cached"}
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO llm (key, value) VALUES (?, ?)", (key, json.dumps(d))
            )
            self._db.commit()


@dataclass
class FallbackChain:
    providers: Sequence[Provider]
    allow_gemini: bool = False
    cache: Cache | None = None
    cooldown_s: float = 60.0
    max_waits: int = 3
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.time
    _cool_until: dict[str, float] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    log: list[dict[str, Any]] = field(default_factory=list)

    def usable(self) -> list[Provider]:
        return [p for p in self.providers if self.allow_gemini or not p.is_gemini]

    def complete(self, system: str, user: str, max_tokens: int = 4096) -> LLMResponse:
        key = Cache.key(system, user)
        if self.cache is not None:
            hit = self.cache.get(key)
            if hit is not None:
                self._record(hit, attempts=[])
                return hit
        usable = self.usable()
        if not usable:
            raise AllProvidersFailed([("chain", "no usable providers")])
        attempts: list[tuple[str, str]] = []
        for wait_round in range(self.max_waits + 1):
            now = self.clock()
            for p in usable:
                with self._lock:
                    if self._cool_until.get(p.name, 0.0) > now:
                        continue
                try:
                    resp = p.complete(system, user, max_tokens)
                except RateLimited as e:
                    self._cool(p.name, e.retry_after_s or self.cooldown_s)
                    attempts.append((p.name, str(e)[:120]))
                    continue
                except LLMError as e:
                    self._cool(p.name, self.cooldown_s)
                    attempts.append((p.name, str(e)[:120]))
                    continue
                if self.cache is not None:
                    self.cache.put(key, resp)
                self._record(resp, attempts)
                return resp
            if wait_round == self.max_waits:
                break
            with self._lock:
                soonest = min((self._cool_until.get(p.name, 0.0) for p in usable), default=now)
            self.sleep(max(1.0, min(soonest - self.clock(), self.cooldown_s)))
        raise AllProvidersFailed(attempts)

    def _cool(self, name: str, seconds: float) -> None:
        with self._lock:
            self._cool_until[name] = self.clock() + seconds

    def _record(self, resp: LLMResponse, attempts: list[tuple[str, str]]) -> None:
        with self._lock:
            self.log.append(
                {
                    "model": f"{resp.provider}/{resp.model}",
                    "cached": resp.cached,
                    "input_tokens": resp.input_tokens,
                    "output_tokens": resp.output_tokens,
                    "latency_s": resp.latency_s,
                    "skipped": [a[0] for a in attempts],
                }
            )


GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b")
GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")


def chain_from_env(country: str | None, cache_path: Path | None = None) -> FallbackChain:
    """Build ADR-0012's live chain from GROQ_API_KEY and GEMINI_API_KEY."""
    providers: list[Provider] = []
    groq = os.environ.get("GROQ_API_KEY")
    gemini = os.environ.get("GEMINI_API_KEY")
    if groq:
        providers += [GroqProvider(m, groq) for m in GROQ_MODELS]
    if gemini:
        providers += [GeminiProvider(m, gemini) for m in GEMINI_MODELS]
    cache = Cache(cache_path) if cache_path else None
    return FallbackChain(providers, allow_gemini=gemini_allowed(country), cache=cache)


OFFLINE_MODELS = ("gemma-4-31b-it", "gemini-3.5-flash-lite")


def offline_chain(cache_path: Path) -> FallbackChain:
    """ADR-0012's offline evaluation chain: Gemma 4 31B, then Flash Lite, via the Gemini API.

    Use a cache file of its own: the cache is keyed by prompt, so sharing it with
    live runs could hand back another model's answer.
    """
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise LLMError("GEMINI_API_KEY is not set")
    providers: list[Provider] = [GeminiProvider(m, key) for m in OFFLINE_MODELS]
    return FallbackChain(providers, allow_gemini=True, cache=Cache(cache_path))


def parse_json(text: str) -> Any:
    """Parse a JSON answer, tolerating a ```json fence around it."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    start = min((i for i in (t.find("{"), t.find("[")) if i >= 0), default=-1)
    if start > 0:
        t = t[start:]
    return json.loads(t)
