"""Deterministic demand, recency, and top employer frequency analysis."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

from schemas.posting import JobPosting
from schemas.report import EmployerCount


@dataclass
class DemandMetrics:
    total_postings: int
    recent_7d_count: int
    recent_30d_count: int
    unique_employers: int
    top_employers: list[EmployerCount]


def compute_demand_metrics(postings: list[JobPosting], top_n: int = 8) -> DemandMetrics:
    """Compute posting volume, recency counts, and employer concentration."""
    now = datetime.now(timezone.utc)
    recent_7d = 0
    recent_30d = 0
    employer_counter: Counter[str] = Counter()

    for p in postings:
        emp = (p.company or "Unknown").strip()
        if emp and emp.lower() != "unknown":
            employer_counter[emp] += 1

        if p.created_at:
            try:
                dt = datetime.fromisoformat(p.created_at.replace("Z", "+00:00"))
                age_days = (now - dt).total_seconds() / 86400.0
                if age_days <= 7:
                    recent_7d += 1
                if age_days <= 30:
                    recent_30d += 1
            except ValueError:
                pass

    top_employers = [
        EmployerCount(employer=emp, postings_count=cnt)
        for emp, cnt in employer_counter.most_common(top_n)
    ]

    return DemandMetrics(
        total_postings=len(postings),
        recent_7d_count=recent_7d,
        recent_30d_count=recent_30d,
        unique_employers=len(employer_counter),
        top_employers=top_employers,
    )
