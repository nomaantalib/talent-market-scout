"""Compiled LangGraph StateGraph for Joveo Talent Market Scout."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from agent.checkpoint import create_checkpointer, create_memory_store
from agent.nodes import (
    analyze_batch_node,
    approve_plan_node,
    broaden_search_node,
    clarify_node,
    dispatch_batches_node,
    fetch_jobs_node,
    intake_node,
    plan_search_node,
    synthesize_brief_node,
)
from agent.routing import fan_out_batches, route_after_fetch, route_after_intake
from agent.state import ScoutState


def build_scout_graph(checkpointer=None, store=None):
    """Build and compile the Talent Market Scout LangGraph."""
    builder = StateGraph(ScoutState)

    builder.add_node("intake", intake_node)
    builder.add_node("clarify", clarify_node)
    builder.add_node("plan_search", plan_search_node)
    builder.add_node("approve_plan", approve_plan_node)
    builder.add_node("fetch_jobs", fetch_jobs_node)
    builder.add_node("broaden_search", broaden_search_node)
    builder.add_node("dispatch_batches", dispatch_batches_node)
    builder.add_node("analyze_batch", analyze_batch_node)
    builder.add_node("synthesize_brief", synthesize_brief_node)

    builder.add_edge(START, "intake")
    builder.add_conditional_edges(
        "intake",
        route_after_intake,
        {"clarify": "clarify", "plan_search": "plan_search"},
    )
    builder.add_edge("clarify", "plan_search")
    builder.add_edge("plan_search", "approve_plan")
    builder.add_edge("approve_plan", "fetch_jobs")
    builder.add_conditional_edges(
        "fetch_jobs",
        route_after_fetch,
        {"broaden_search": "broaden_search", "dispatch_batches": "dispatch_batches"},
    )
    builder.add_edge("broaden_search", "fetch_jobs")
    builder.add_conditional_edges("dispatch_batches", fan_out_batches, ["analyze_batch"])
    builder.add_edge("analyze_batch", "synthesize_brief")
    builder.add_edge("synthesize_brief", END)

    cp = checkpointer or create_checkpointer()
    st = store or create_memory_store()
    return builder.compile(checkpointer=cp, store=st)
