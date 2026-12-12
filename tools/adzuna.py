"""Adzuna API client with retries, rate-limit handling, caching, and LangChain @tool."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from langchain_core.tools import tool

from tools.cache import FileResponseCache

COUNTRY_CURRENCY = {
    "in": "INR",
    "us": "USD",
    "gb": "GBP",
    "ca": "CAD",
    "au": "AUD",
    "de": "EUR",
    "fr": "EUR",
    "sg": "SGD",
}


@dataclass
class AdzunaFetchResult:
    results: list[dict[str, Any]] = field(default_factory=list)
    total_available: int = 0
    warnings: list[str] = field(default_factory=list)
    from_cache: bool = False
    is_stale: bool = False


def fetch_adzuna_raw(
    query: str,
    location: str,
    country: str = "in",
    max_days_old: int = 30,
    target_count: int = 50,
    cache: FileResponseCache | None = None,
    max_retries: int = 3,
    client: httpx.Client | None = None,
) -> AdzunaFetchResult:
    """Fetch raw job postings from Adzuna with exponential backoff and cache fallback."""
    app_id = os.getenv("ADZUNA_APP_ID", "").strip()
    app_key = os.getenv("ADZUNA_APP_KEY", "").strip()
    country_code = (country or os.getenv("ADZUNA_DEFAULT_COUNTRY", "us")).lower().strip()
    if country_code not in COUNTRY_CURRENCY:
        country_code = "us"

    cache_obj = cache or FileResponseCache()
    results_per_page = 50
    pages_needed = max(1, min(5, (target_count + results_per_page - 1) // results_per_page))

    all_results: list[dict[str, Any]] = []
    total_available = 0
    warnings: list[str] = []
    any_from_cache = False
    any_stale = False

    if not app_id or not app_key:
        return AdzunaFetchResult(
            results=[],
            total_available=0,
            warnings=["Adzuna API credentials (ADZUNA_APP_ID / ADZUNA_APP_KEY) are missing."],
        )

    own_client = client is None
    http_client = client or httpx.Client(timeout=15.0)
    try:
        for page in range(1, pages_needed + 1):
            req_params = {
                "what": query,
                "where": location,
                "results_per_page": results_per_page,
                "max_days_old": max_days_old,
                "country": country_code,
                "page": page,
            }
            cache_key = cache_obj.make_key(req_params)
            cached_payload, _ = cache_obj.get(cache_key, allow_stale=False)
            if cached_payload is not None:
                any_from_cache = True
                total_available = max(total_available, int(cached_payload.get("count", 0)))
                page_results = cached_payload.get("results", [])
                all_results.extend(page_results)
                if len(page_results) < results_per_page or len(all_results) >= target_count:
                    break
                continue

            url = f"https://api.adzuna.com/v1/api/jobs/{country_code}/search/{page}"
            api_params = {
                "app_id": app_id,
                "app_key": app_key,
                "what": query,
                "where": location,
                "results_per_page": results_per_page,
                "max_days_old": max_days_old,
            }

            payload: dict[str, Any] | None = None
            last_error = ""
            for attempt in range(max_retries):
                try:
                    resp = http_client.get(url, params=api_params, headers={"Accept": "application/json"})
                    if resp.status_code == 200:
                        payload = resp.json()
                        cache_obj.set(cache_key, payload)
                        break
                    if resp.status_code == 429:
                        retry_after = float(resp.headers.get("Retry-After", 2 ** attempt))
                        time.sleep(min(retry_after, 8.0))
                        last_error = f"HTTP 429 rate limited"
                    elif resp.status_code >= 500:
                        time.sleep(min(2 ** attempt, 4.0))
                        last_error = f"HTTP {resp.status_code} server error"
                    else:
                        last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                        break
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                    time.sleep(min(2 ** attempt, 4.0))

            if payload is None:
                stale_payload, is_stale = cache_obj.get(cache_key, allow_stale=True)
                if stale_payload is not None:
                    any_from_cache = True
                    any_stale = is_stale
                    warnings.append(
                        f"Adzuna API unavailable ({last_error}); using cached data (stale={is_stale})."
                    )
                    payload = stale_payload
                else:
                    warnings.append(f"Adzuna API request failed on page {page}: {last_error}")
                    break

            total_available = max(total_available, int(payload.get("count", 0)))
            page_results = payload.get("results", [])
            all_results.extend(page_results)
            if len(page_results) < results_per_page or len(all_results) >= target_count:
                break
    finally:
        if own_client:
            http_client.close()

    return AdzunaFetchResult(
        results=all_results[:target_count],
        total_available=total_available,
        warnings=warnings,
        from_cache=any_from_cache,
        is_stale=any_stale,
    )


@tool
def search_jobs_adzuna(
    query: str,
    location: str,
    country: str = "in",
    max_days_old: int = 30,
    target_count: int = 50,
) -> dict[str, Any]:
    """Search real job postings from the Adzuna Jobs API.

    Args:
        query: Job title or search keywords (e.g. 'Data Analyst').
        location: City, region, or state (e.g. 'Bangalore', 'Austin, TX').
        country: Two-letter Adzuna country code ('in', 'us', 'gb', 'ca', 'au').
        max_days_old: Maximum age of postings in days (1 to 90).
        target_count: Target number of postings to retrieve (10 to 250).
    """
    res = fetch_adzuna_raw(
        query=query,
        location=location,
        country=country,
        max_days_old=max_days_old,
        target_count=target_count,
    )
    return {
        "total_available": res.total_available,
        "returned_count": len(res.results),
        "warnings": res.warnings,
        "from_cache": res.from_cache,
        "is_stale": res.is_stale,
        "country": country,
        "results": res.results,
    }
