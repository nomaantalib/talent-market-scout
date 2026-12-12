"""Idempotent file cache for Adzuna API responses with stale-fallback support."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any


class FileResponseCache:
    """Simple JSON file cache keyed by request fingerprint."""

    def __init__(self, cache_dir: str | Path = ".cache/adzuna", ttl_seconds: int = 3600) -> None:
        self.cache_dir = Path(cache_dir)
        self.ttl_seconds = ttl_seconds

    @staticmethod
    def make_key(params: dict[str, Any]) -> str:
        canonical = json.dumps(params, sort_keys=True, ensure_ascii=True)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]

    def get(self, key: str, allow_stale: bool = False) -> tuple[dict[str, Any] | None, bool]:
        """Return (payload, is_stale)."""
        path = self.cache_dir / f"{key}.json"
        if not path.exists():
            return None, False
        try:
            wrapper = json.loads(path.read_text(encoding="utf-8"))
            age = time.time() - float(wrapper.get("cached_at", 0))
            is_stale = age > self.ttl_seconds
            if is_stale and not allow_stale:
                return None, False
            return wrapper.get("payload"), is_stale
        except Exception:
            return None, False

    def set(self, key: str, payload: dict[str, Any]) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self.cache_dir / f"{key}.json"
        wrapper = {"cached_at": time.time(), "payload": payload}
        path.write_text(json.dumps(wrapper, ensure_ascii=False), encoding="utf-8")
