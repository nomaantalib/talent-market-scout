"""Normalized job posting schema with full provenance."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class JobPosting(BaseModel):
    source: str = Field(default="Adzuna")
    source_job_id: str
    source_url: str = ""
    fetched_at: str
    title: str
    company: str = "Unknown"
    location: str = ""
    description: str = ""
    created_at: str | None = None

    # Raw & normalized compensation (None means undisclosed, NEVER 0)
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str = "INR"
    salary_period: Literal["annual", "monthly", "hourly", "unknown"] = "annual"
    annual_salary_min: float | None = None
    annual_salary_max: float | None = None
    salary_verified: bool = False

    fingerprint: str = Field(default="", description="Stable deduplication fingerprint")
