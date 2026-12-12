"""Conditional routing functions and parallel Send API batch fan-out."""

from __future__ import annotations

from typing import Literal

from langgraph.types import Send

from agent.state import ScoutState

MIN_POSTINGS_THRESHOLD = 5
MAX_SEARCH_RETRIES = 2
BATCH_SIZE = 50


def route_after_intake(state: ScoutState) -> Literal["clarify", "plan_search"]:
    """Route to HITL clarify pause if ambiguous, otherwise directly to search planning."""
    if not state.get("is_clear", False):
        return "clarify"
    return "plan_search"


def route_after_fetch(state: ScoutState) -> Literal["broaden_search", "dispatch_batches"]:
    """Broaden search at most twice if too few relevant postings were found."""
    postings = state.get("postings") or []
    retries = state.get("search_retries", 0)
    if len(postings) < MIN_POSTINGS_THRESHOLD and retries < MAX_SEARCH_RETRIES:
        return "broaden_search"
    return "dispatch_batches"


def fan_out_batches(state: ScoutState) -> list[Send]:
    """Split postings into batches (handles >200 postings) using LangGraph Send API."""
    postings = state.get("postings") or []
    if not postings:
        return [Send("analyze_batch", {"batch_postings": [], "thread_id": state.get("thread_id", "default")})]

    sends: list[Send] = []
    for i in range(0, len(postings), BATCH_SIZE):
        chunk = postings[i : i + BATCH_SIZE]
        sends.append(
            Send(
                "analyze_batch",
                {
                    "batch_postings": chunk,
                    "thread_id": state.get("thread_id", "default"),
                    "batch_index": i // BATCH_SIZE,
                },
            )
        )
    return sends
