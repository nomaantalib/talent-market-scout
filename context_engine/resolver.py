"""Two-call ObjectGraph (.og) context resolver with BM25, dependencies, and deduplication."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from context_engine.dependency import resolve_dependencies
from context_engine.indexer import OGIndexEntry, build_index, total_corpus_tokens
from context_engine.parser import OGNode, parse_og_directory
from context_engine.retriever import BM25NodeRetriever
from context_engine.session_cache import SessionContextCache


@dataclass
class ResolvedContext:
    delivered_ids: list[str]
    skipped_ids: list[str]
    context_text: str
    delivered_tokens: int
    full_corpus_tokens: int
    tokens_saved: int
    index_entries: list[OGIndexEntry] = field(default_factory=list)


class OGContextEngine:
    """Hybrid .og Context Engine for selective, dependency-aware prompt context."""

    def __init__(self, context_dir: str | Path) -> None:
        self.nodes: dict[str, OGNode] = parse_og_directory(context_dir)
        self.index: list[OGIndexEntry] = build_index(self.nodes)
        self.retriever = BM25NodeRetriever(self.nodes)
        self.session_cache = SessionContextCache()
        self.full_tokens = total_corpus_tokens(self.nodes)

    def search_index(
        self,
        query: str,
        facets: dict[str, str] | None = None,
        top_k: int = 3,
    ) -> list[OGIndexEntry]:
        """Call 1: Return lightweight index entries matching query & facets."""
        matched_ids = self.retriever.search(query=query, facets=facets, top_k=top_k)
        index_map = {entry.id: entry for entry in self.index}
        return [index_map[nid] for nid in matched_ids if nid in index_map]

    def resolve_context(
        self,
        selected_ids: list[str],
        session_id: str = "default",
        facets: dict[str, str] | None = None,
        force_reload: bool = False,
    ) -> ResolvedContext:
        """Call 2: Resolve dependency closure, filter facets, deduplicate, and render."""
        closure_ids = resolve_dependencies(selected_ids, self.nodes)

        # Apply strict facet filter if provided (e.g., currency=INR skips currency=USD)
        if facets:
            filtered_closure: list[str] = []
            for nid in closure_ids:
                node_facets = self.nodes[nid].facets
                if all(
                    node_facets.get(k.lower(), v).lower() == v.lower()
                    for k, v in facets.items()
                ):
                    filtered_closure.append(nid)
            closure_ids = filtered_closure

        to_deliver, skipped = self.session_cache.filter_new(
            session_id=session_id,
            node_ids=closure_ids,
            force_reload=force_reload,
        )

        rendered_blocks = [self.nodes[nid].full_text for nid in to_deliver]
        context_text = "\n\n---\n\n".join(rendered_blocks)
        delivered_tokens = sum(self.nodes[nid].approx_tokens for nid in to_deliver)
        tokens_saved = max(0, self.full_tokens - delivered_tokens)

        return ResolvedContext(
            delivered_ids=to_deliver,
            skipped_ids=skipped,
            context_text=context_text,
            delivered_tokens=delivered_tokens,
            full_corpus_tokens=self.full_tokens,
            tokens_saved=tokens_saved,
        )

    def resolve_for_stage(
        self,
        query: str,
        session_id: str = "default",
        facets: dict[str, str] | None = None,
        top_k: int = 2,
        force_reload: bool = False,
    ) -> ResolvedContext:
        """Convenience: Call 1 (BM25 index search) + Call 2 (dependency resolution)."""
        entries = self.search_index(query=query, facets=facets, top_k=top_k)
        selected_ids = [e.id for e in entries]
        resolved = self.resolve_context(
            selected_ids=selected_ids,
            session_id=session_id,
            facets=facets,
            force_reload=force_reload,
        )
        resolved.index_entries = entries
        return resolved
