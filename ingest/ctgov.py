"""Download studies from the ClinicalTrials.gov API v2.

Polite by default (DATA.md, Section 2): pages of up to 1,000, about 2 s between
requests, and retries with backoff on HTTP 429 and 5xx. No API key is needed.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

API = "https://clinicaltrials.gov/api/v2/studies"
USER_AGENT = "TrialCite-ingest (research project)"
FIELDS = ",".join(
    f"protocolSection.{m}"
    for m in (
        "identificationModule",
        "statusModule",
        "conditionsModule",
        "designModule",
        "eligibilityModule",
        "contactsLocationsModule",  # contacts inside it are dropped by parse.py
    )
)
RETRY_STATUS = {429, 500, 502, 503, 504}

Fetch = Callable[[str], dict[str, Any]]
Sleep = Callable[[float], None]


class FetchError(RuntimeError):
    pass


def _http_get_json(url: str, timeout: float = 60.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
    return data


def get_with_retry(
    url: str,
    fetch: Fetch = _http_get_json,
    sleep: Sleep = time.sleep,
    max_retries: int = 5,
    base_delay: float = 2.0,
) -> dict[str, Any]:
    """GET a JSON page, retrying 429 and 5xx with exponential backoff."""
    for attempt in range(max_retries + 1):
        try:
            return fetch(url)
        except urllib.error.HTTPError as e:
            if e.code not in RETRY_STATUS or attempt == max_retries:
                raise FetchError(f"HTTP {e.code} for {url}") from e
            retry_after = e.headers.get("Retry-After") if e.headers else None
            delay = float(retry_after) if retry_after and retry_after.isdigit() else 0.0
            sleep(max(delay, base_delay * 2**attempt))
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == max_retries:
                raise FetchError(f"network error for {url}: {e}") from e
            sleep(base_delay * 2**attempt)
    raise AssertionError("unreachable")


def study_url(condition: str, status: str, page_size: int, page_token: str | None) -> str:
    params = {
        "query.cond": condition,
        "filter.overallStatus": status,
        "pageSize": str(page_size),
        "fields": FIELDS,
        "countTotal": "true",
        "format": "json",
    }
    if page_token:
        params["pageToken"] = page_token
    return f"{API}?{urllib.parse.urlencode(params)}"


def iter_studies(
    condition: str,
    status: str = "RECRUITING",
    page_size: int = 1000,
    pause_s: float = 2.0,
    limit: int | None = None,
    fetch: Fetch = _http_get_json,
    sleep: Sleep = time.sleep,
    on_total: Callable[[int], None] | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield every study matching the condition and status, page by page."""
    token: str | None = None
    yielded = 0
    first = True
    while True:
        if not first:
            sleep(pause_s)
        page = get_with_retry(
            study_url(condition, status, page_size, token), fetch=fetch, sleep=sleep
        )
        if first and on_total is not None and "totalCount" in page:
            on_total(int(page["totalCount"]))
        first = False
        for study in page.get("studies", []):
            yield study
            yielded += 1
            if limit is not None and yielded >= limit:
                return
        token = page.get("nextPageToken")
        if not token:
            return


def data_timestamp(fetch: Fetch = _http_get_json) -> str | None:
    """The time ClinicalTrials.gov last refreshed its data (from /version)."""
    info = get_with_retry("https://clinicaltrials.gov/api/v2/version", fetch=fetch)
    ts = info.get("dataTimestamp")
    return str(ts) if ts else None
