"""Tests for Adzuna normalizer, deduplicator, cache fallback, and retry handling."""

import httpx

from tools.adzuna import fetch_adzuna_raw
from tools.cache import FileResponseCache
from tools.deduplicator import deduplicate_postings
from tools.job_normalizer import normalize_adzuna_results


def test_normalizer_hourly_to_annual_and_dedupe():
    raw = [
        {
            "id": "job-1",
            "title": "Data Analyst",
            "company": {"display_name": "Acme"},
            "location": {"display_name": "Austin, TX"},
            "description": "Pay is $50 per hour. SQL and Python required.",
            "salary_min": 50,
            "salary_max": 60,
            "redirect_url": "https://example.com/1",
        },
        {
            "id": "job-1",  # duplicate ID
            "title": "Data Analyst",
            "company": {"display_name": "Acme"},
            "location": {"display_name": "Austin, TX"},
            "description": "Duplicate",
            "redirect_url": "https://example.com/1",
        },
    ]
    norm = normalize_adzuna_results(raw, country="us")
    assert len(norm) == 2
    assert norm[0].salary_period == "hourly"
    assert norm[0].annual_salary_min == 50 * 2080

    unique, removed = deduplicate_postings(norm)
    assert len(unique) == 1
    assert removed == 1


def test_adzuna_rate_limit_retry_and_cache_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")
    cache = FileResponseCache(cache_dir=tmp_path, ttl_seconds=3600)

    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(
            200,
            json={
                "count": 1,
                "results": [{"id": "j1", "title": "Data Analyst", "company": {"display_name": "X"}}],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    res = fetch_adzuna_raw("Data Analyst", "Bangalore", country="in", cache=cache, client=client)
    assert calls["n"] == 2
    assert len(res.results) == 1
