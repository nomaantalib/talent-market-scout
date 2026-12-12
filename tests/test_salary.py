"""Tests for deterministic salary calculation and pay period normalization."""

from analysis.salary import calculate_salary_summary
from schemas.posting import JobPosting


def _posting(pid: str, ann_min: float | None, ann_max: float | None, currency: str = "INR") -> JobPosting:
    return JobPosting(
        source_job_id=pid,
        fetched_at="2026-12-12T00:00:00Z",
        title="Data Analyst",
        salary_currency=currency,
        annual_salary_min=ann_min,
        annual_salary_max=ann_max,
    )


def test_missing_salary_never_fabricated():
    postings = [_posting("1", None, None), _posting("2", None, None)]
    summary = calculate_salary_summary(postings, target_currency="INR")
    assert summary.disclosed_count == 0
    assert summary.median is None
    assert summary.unavailable_reason is not None


def test_salary_quartiles_and_median():
    postings = [
        _posting("1", 400000, 600000),   # mid 500k
        _posting("2", 600000, 800000),   # mid 700k
        _posting("3", 800000, 1000000),  # mid 900k
        _posting("4", 1000000, 1200000), # mid 1.1M
        _posting("5", None, None),       # undisclosed
    ]
    summary = calculate_salary_summary(postings, target_currency="INR")
    assert summary.disclosed_count == 4
    assert summary.total_count == 5
    assert summary.disclosure_rate == 80.0
    assert summary.minimum == 500000.0
    assert summary.median == 800000.0
    assert summary.maximum == 1100000.0
    assert summary.q1 < summary.median < summary.q3
