"""Deterministic compensation statistics in Python (no LLM math)."""

from __future__ import annotations

import statistics

from schemas.posting import JobPosting
from schemas.report import CompensationSummary


def _midpoint(p: JobPosting) -> float | None:
    lo = p.annual_salary_min
    hi = p.annual_salary_max
    if lo is not None and hi is not None and lo > 0 and hi > 0:
        return (lo + hi) / 2.0
    if lo is not None and lo > 0:
        return lo
    if hi is not None and hi > 0:
        return hi
    return None


def calculate_salary_summary(
    postings: list[JobPosting],
    target_currency: str = "INR",
) -> CompensationSummary:
    """Compute annual salary min, Q1, median, Q3, max, and disclosure rate."""
    total = len(postings)
    if total == 0:
        return CompensationSummary(
            currency=target_currency,
            period="annual",
            disclosed_count=0,
            total_count=0,
            disclosure_rate=0.0,
            unavailable_reason="no postings available",
        )

    same_currency_vals: list[float] = []
    for p in postings:
        if p.salary_currency.upper() != target_currency.upper():
            continue
        mid = _midpoint(p)
        if mid is not None and mid > 0:
            same_currency_vals.append(mid)

    if not same_currency_vals:
        return CompensationSummary(
            currency=target_currency,
            period="annual",
            disclosed_count=0,
            total_count=total,
            disclosure_rate=0.0,
            unavailable_reason=f"0 of {total} postings disclosed {target_currency} salary",
        )

    values = sorted(same_currency_vals)
    disclosed = len(values)
    disclosure_rate = round((disclosed / total) * 100.0, 1)

    if disclosed >= 4:
        qs = statistics.quantiles(values, n=4)
        q1, q3 = qs[0], qs[2]
    elif disclosed >= 2:
        med = statistics.median(values)
        q1 = statistics.median([v for v in values if v <= med] or values)
        q3 = statistics.median([v for v in values if v >= med] or values)
    else:
        q1 = values[0]
        q3 = values[0]

    return CompensationSummary(
        currency=target_currency,
        period="annual",
        disclosed_count=disclosed,
        total_count=total,
        disclosure_rate=disclosure_rate,
        minimum=round(values[0], 2),
        q1=round(q1, 2),
        median=round(statistics.median(values), 2),
        q3=round(q3, 2),
        maximum=round(values[-1], 2),
        unavailable_reason=None,
    )
