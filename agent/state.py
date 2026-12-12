"""Typed LangGraph State schema for Talent Market Scout."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from schemas.posting import JobPosting
from schemas.report import MarketBrief
from schemas.request import HiringRequest, SearchPlan


class ScoutState(TypedDict, total=False):
    # Input & session identity
    raw_query: str
    thread_id: str
    user_id: str

    # Step 1 & 2: Intake & HITL clarification
    request: HiringRequest
    is_clear: bool
    clarifying_questions: list[str]
    clarifying_answers: list[str]

    # Step 3: Search planning, fetching & retries
    search_plan: SearchPlan | None
    search_retries: int
    raw_postings: list[dict[str, Any]]
    postings: list[JobPosting]
    duplicates_removed: int

    # Step 4: Parallel batch analysis (Send API)
    batch_skills: Annotated[list[str], operator.add]

    # Provenance, warnings, assumptions & .OG telemetry
    warnings: Annotated[list[str], operator.add]
    assumptions: Annotated[list[str], operator.add]
    og_tokens_delivered: int
    og_tokens_saved: int
    og_nodes_delivered: list[str]

    # Step 5: Final structured output
    brief: MarketBrief | None
    brief_markdown: str
    error: str | None
