"""BM25 retriever with facet filtering over .og nodes."""

from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from context_engine.parser import OGNode

TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")


def _tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def _facet_matches(node: OGNode, facets: dict[str, str] | None) -> bool:
    if not facets:
        return True
    for k, v in facets.items():
        node_val = node.facets.get(k.lower())
        if node_val is not None and node_val.lower() != v.lower():
            return False
    return True


class BM25NodeRetriever:
    """Zero-extra-LLM-call BM25 retriever over .og nodes."""

    def __init__(self, nodes: dict[str, OGNode]) -> None:
        self._nodes = nodes
        self._node_ids = list(nodes.keys())
        corpus = [_tokenize(nodes[nid].searchable_text) for nid in self._node_ids]
        self._bm25 = BM25Okapi(corpus) if corpus else None

    def search(
        self,
        query: str,
        facets: dict[str, str] | None = None,
        top_k: int = 3,
    ) -> list[str]:
        """Return top-k matching node IDs filtered by optional facets."""
        if not self._bm25 or not self._node_ids:
            return []

        tokens = _tokenize(query)
        scores = self._bm25.get_scores(tokens)
        ranked = sorted(
            zip(self._node_ids, scores),
            key=lambda pair: pair[1],
            reverse=True,
        )

        results: list[str] = []
        for nid, score in ranked:
            node = self._nodes[nid]
            if not _facet_matches(node, facets):
                continue
            if score > 0 or len(results) == 0:
                results.append(nid)
            if len(results) >= top_k:
                break
        return results
