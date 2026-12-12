"""Request, intake assessment, and search plan schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HiringRequest(BaseModel):
    raw_query: str = Field(..., description="Original user hiring request text")
    role: str = Field(default="", description="Extracted job role")
    location: str = Field(default="", description="Extracted target location")
    country_code: str = Field(default="in", description="Two-letter Adzuna country code")
    seniority: str | None = Field(default=None, description="Optional seniority level")
    work_mode: Literal["remote", "hybrid", "onsite"] | None = Field(
        default=None, description="Optional work arrangement"
    )
    currency: str | None = Field(default=None, description="Preferred reporting currency")


class IntakeAssessment(BaseModel):
    is_clear: bool = Field(
        ...,
        description="True if both role and location are specific enough to search without asking.",
    )
    role: str = Field(default="", description="Normalized role if identified")
    location: str = Field(default="", description="Normalized location if identified")
    country_code: str = Field(default="in", description="Adzuna country code (in, us, gb, ca, au)")
    seniority: str | None = Field(default=None)
    work_mode: Literal["remote", "hybrid", "onsite"] | None = Field(default=None)
    currency: str | None = Field(default=None)
    ambiguity_reasons: list[str] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="1 to 3 targeted clarifying questions if is_clear is False.",
    )


class SearchPlan(BaseModel):
    title_variants: list[str] = Field(default_factory=list, min_length=1, max_length=4)
    location: str = Field(...)
    country: str = Field(default="in")
    max_days_old: int = Field(default=30, ge=1, le=90)
    target_count: int = Field(default=50, ge=10, le=250)
