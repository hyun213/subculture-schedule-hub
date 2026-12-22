"""Resilient stdlib HTTP client with retries, timeouts, and JSON/HTML helpers."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html, */*",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}


class HttpFetchError(Exception):
    """Raised when an HTTP fetch fails after retries."""


def fetch_text(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = 15,
    retries: int = 2,
) -> str:
    merged = dict(DEFAULT_HEADERS)
    if headers:
        merged.update(headers)

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers=merged)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            last_err = HttpFetchError(f"HTTP {exc.code} for {url}")
            if exc.code in (400, 401, 403, 404):
                break
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        if attempt < retries:
            time.sleep(0.6 * (attempt + 1))

    raise HttpFetchError(f"Failed to fetch {url}: {last_err}") from last_err


def fetch_json(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = 15,
    retries: int = 2,
) -> Any:
    text = fetch_text(url, headers=headers, timeout=timeout, retries=retries)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise HttpFetchError(f"Invalid JSON from {url}: {exc}") from exc
