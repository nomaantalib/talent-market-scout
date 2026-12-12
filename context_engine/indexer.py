"""Compact index builder for Call 1 of the two-call .og retrieval protocol."""

from __future__ import annotations

from dataclasses import dataclass

from context_engine.parser import OGNode


@dataclass(frozen=True)
class OGIndexEntry:
    id: str
    node_type: str
    dense: str
    facets: dict[str, str]
    approx_tokens: int


def build_index(nodes: dict[str, OGNode]) -> list[OGIndexEntry]:
    """Build lightweight index entries without full body payloads."""
    return [
        OGIndexEntry(
            id=node.id,
            node_type=node.node_type,
            dense=node.dense,
            facets=node.facets,
            approx_tokens=node.approx_tokens,
        )
        for node in nodes.values()
    ]


def total_corpus_tokens(nodes: dict[str, OGNode]) -> int:
    """Estimate total tokens if all .og nodes were loaded whole."""
    return sum(node.approx_tokens for node in nodes.values())
