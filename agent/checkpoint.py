"""Checkpointer (MemorySaver) and Long-Term Memory (InMemoryStore)."""

from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore


def create_checkpointer() -> MemorySaver:
    """Create in-memory checkpointer for local HITL interrupt/resume."""
    return MemorySaver()


def create_memory_store() -> InMemoryStore:
    """Create LangGraph Store for cross-run user preferences (e.g., currency)."""
    return InMemoryStore()
