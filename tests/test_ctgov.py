"""Tests for the API client: paging, limits and retries, with no network."""

import urllib.error
import urllib.parse
from email.message import Message
from typing import Any

import pytest

from ingest.ctgov import FetchError, get_with_retry, iter_studies


def http_error(code: int, retry_after: str | None = None) -> urllib.error.HTTPError:
    headers = Message()
    if retry_after:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://example", code, "err", headers, None)


def study(i: int) -> dict[str, Any]:
    return {"protocolSection": {"identificationModule": {"nctId": f"NCT{i:08d}"}}}


def test_pages_follow_next_token_and_pause_between_requests() -> None:
    pages: dict[str | None, dict[str, Any]] = {
        None: {"totalCount": 3, "studies": [study(1), study(2)], "nextPageToken": "p2"},
        "p2": {"studies": [study(3)]},
    }
    urls: list[str] = []
    sleeps: list[float] = []

    def fetch(url: str) -> dict[str, Any]:
        urls.append(url)
        token = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("pageToken")
        return pages[token[0] if token else None]

    totals: list[int] = []
    got = list(
        iter_studies(
            "heart failure", fetch=fetch, sleep=sleeps.append, pause_s=2.0, on_total=totals.append
        )
    )
    assert len(got) == 3
    assert totals == [3]
    assert sleeps == [2.0]
    query = urllib.parse.parse_qs(urllib.parse.urlparse(urls[0]).query)
    assert query["query.cond"] == ["heart failure"]
    assert query["filter.overallStatus"] == ["RECRUITING"]
    assert query["pageSize"] == ["1000"]


def test_limit_stops_early() -> None:
    def fetch(url: str) -> dict[str, Any]:
        return {"studies": [study(i) for i in range(10)], "nextPageToken": "more"}

    assert len(list(iter_studies("x", limit=4, fetch=fetch, sleep=lambda s: None))) == 4


def test_retry_on_429_then_success() -> None:
    calls = {"n": 0}
    sleeps: list[float] = []

    def fetch(url: str) -> dict[str, Any]:
        calls["n"] += 1
        if calls["n"] < 3:
            raise http_error(429, retry_after="7")
        return {"ok": True}

    assert get_with_retry("u", fetch=fetch, sleep=sleeps.append, base_delay=2.0) == {"ok": True}
    assert sleeps == [7.0, 7.0]  # Retry-After wins when it is longer than the backoff


def test_backoff_grows_and_gives_up() -> None:
    sleeps: list[float] = []

    def fetch(url: str) -> dict[str, Any]:
        raise http_error(503)

    with pytest.raises(FetchError):
        get_with_retry("u", fetch=fetch, sleep=sleeps.append, max_retries=3, base_delay=1.0)
    assert sleeps == [1.0, 2.0, 4.0]


def test_client_errors_are_not_retried() -> None:
    def fetch(url: str) -> dict[str, Any]:
        raise http_error(400)

    with pytest.raises(FetchError):
        get_with_retry("u", fetch=fetch, sleep=lambda s: None)
