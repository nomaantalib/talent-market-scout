"""Session-level context deduplication cache."""

from __future__ import annotations

from collections import defaultdict


class SessionContextCache:
    """Tracks node IDs already delivered per conversation thread/session."""

    def __init__(self) -> None:
        self._delivered: dict[str, set[str]] = defaultdict(set)

    def filter_new(
        self,
        session_id: str,
        node_ids: list[str],
        force_reload: bool = False,
    ) -> tuple[list[str], list[str]]:
        """Return (to_deliver, skipped_duplicates)."""
        if force_reload:
            self._delivered[session_id].update(node_ids)
            return list(node_ids), []

        seen = self._delivered[session_id]
        to_deliver: list[str] = []
        skipped: list[str] = []
        for nid in node_ids:
            if nid in seen:
                skipped.append(nid)
            else:
                seen.add(nid)
                to_deliver.append(nid)
        return to_deliver, skipped

    def reset(self, session_id: str) -> None:
        self._delivered.pop(session_id, None)
