"""Pydantic schemas for requests, job postings, and the structured Market Brief."""

from schemas.posting import JobPosting
from schemas.report import (
    CompensationSummary,
    ConfidenceLevel,
    EmployerCount,
    HiringOutlook,
    HiringOutlookLabel,
    InsightItem,
    MarketBrief,
    Recommendations,
    RunNotes,
    SkillCount,
)
from schemas.request import HiringRequest, IntakeAssessment, SearchPlan

__all__ = [
    "CompensationSummary",
    "ConfidenceLevel",
    "EmployerCount",
    "HiringOutlook",
    "HiringOutlookLabel",
    "HiringRequest",
    "InsightItem",
    "IntakeAssessment",
    "JobPosting",
    "MarketBrief",
    "Recommendations",
    "RunNotes",
    "SearchPlan",
    "SkillCount",
]
