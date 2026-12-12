"""Bounded-depth dependency closure resolver for .og nodes."""

from __future__ import annotations

from context_engine.parser import OGNode


def resolve_dependencies(
    selected_ids: list[str],
    nodes: dict[str, OGNode],
    max_depth: int = 3,
) -> list[str]:
    """Resolve ->[:requires] edges in prerequisite-first order without cycles."""
    ordered: list[str] = []
    visited: set[str] = set()

    def _visit(nid: str, depth: int) -> None:
        if nid in visited or nid not in nodes or depth > max_depth:
            return
        visited.add(nid)
        for dep in nodes[nid].requires:
            _visit(dep, depth + 1)
        ordered.append(nid)

    for nid in selected_ids:
        _visit(nid, 0)

    return ordered
