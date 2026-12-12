"""Deterministic normalization of raw Adzuna job postings."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any

from schemas.posting import JobPosting
from tools.adzuna import COUNTRY_CURRENCY

HOURLY_RE = re.compile(r"\b(per hour|/hr|/hour|hourly)\b", re.IGNORECASE)
MONTHLY_RE = re.compile(r"\b(per month|/mo|/month|monthly)\b", re.IGNORECASE)

# Documented approximate FX rates to USD for cross-market salary normalization
FX_TO_USD: dict[str, float] = {
    "USD": 1.0,
    "INR": 0.0119,  # ~84 INR = 1 USD
    "GBP": 1.27,
    "EUR": 1.08,
    "CAD": 0.72,
    "AUD": 0.65,
    "SGD": 0.74,
}


def _detect_pay_period(raw_item: dict[str, Any], s_min: float | None, s_max: float | None) -> str:
    text = f"{raw_item.get('title', '')} {raw_item.get('description', '')}"
    if HOURLY_RE.search(text):
        return "hourly"
    if MONTHLY_RE.search(text):
        return "monthly"
    # Heuristic guard: values below 500 in US/GB/IN are almost certainly hourly rates
    sample = s_max or s_min
    if sample is not None and sample < 500:
        return "hourly"
    return "annual"


def _to_annual(value: float | None, period: str) -> float | None:
    if value is None or value <= 0:
        return None
    if period == "hourly":
        return round(value * 2080, 2)
    if period == "monthly":
        return round(value * 12, 2)
    return round(value, 2)


def _make_fingerprint(source_job_id: str, url: str, company: str, title: str, location: str) -> str:
    base = "|".join(
        [
            company.strip().lower(),
            title.strip().lower(),
            location.strip().lower(),
            url.split("?")[0].strip().lower() or source_job_id.strip().lower(),
        ]
    )
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:20]


def normalize_adzuna_results(
    raw_results: list[dict[str, Any]],
    country: str = "in",
    fetched_at: str | None = None,
) -> list[JobPosting]:
    """Convert raw Adzuna JSON objects into validated JobPosting models."""
    ts = fetched_at or datetime.now(timezone.utc).isoformat()
    currency = COUNTRY_CURRENCY.get(country.lower(), "USD")
    postings: list[JobPosting] = []

    for item in raw_results:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue

        job_id = str(item.get("id") or "").strip()
        url = str(item.get("redirect_url") or "").strip()
        company_obj = item.get("company") or {}
        company = str(company_obj.get("display_name") if isinstance(company_obj, dict) else company_obj or "Unknown").strip()
        loc_obj = item.get("location") or {}
        location = str(loc_obj.get("display_name") if isinstance(loc_obj, dict) else loc_obj or "").strip()
        description = str(item.get("description") or "").strip()
        created_at = str(item.get("created") or "").strip() or None

        raw_min = item.get("salary_min")
        raw_max = item.get("salary_max")
        s_min = float(raw_min) if isinstance(raw_min, (int, float)) and raw_min > 0 else None
        s_max = float(raw_max) if isinstance(raw_max, (int, float)) and raw_max > 0 else None

        period = _detect_pay_period(item, s_min, s_max) if (s_min or s_max) else "unknown"
        ann_min_local = _to_annual(s_min, period)
        ann_max_local = _to_annual(s_max, period)
        fx = FX_TO_USD.get(currency, 1.0)
        ann_min = round(ann_min_local * fx, 2) if ann_min_local is not None else None
        ann_max = round(ann_max_local * fx, 2) if ann_max_local is not None else None

        if not job_id:
            job_id = _make_fingerprint("", url, company, title, location)

        fp = _make_fingerprint(job_id, url, company, title, location)
        postings.append(
            JobPosting(
                source="Adzuna",
                source_job_id=job_id,
                source_url=url,
                fetched_at=ts,
                title=title,
                company=company or "Unknown",
                location=location,
                description=description,
                created_at=created_at,
                salary_min=s_min,
                salary_max=s_max,
                salary_currency="USD",
                salary_period=period,  # type: ignore[arg-type]
                annual_salary_min=ann_min,
                annual_salary_max=ann_max,
                salary_verified=(ann_min is not None or ann_max is not None)
                and str(item.get("salary_is_predicted", "0")) != "1",
                fingerprint=fp,
            )
        )

    return postings
