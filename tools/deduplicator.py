"""Deterministic deduplication of normalized JobPosting records."""

from __future__ import annotations

from schemas.posting import JobPosting


def deduplicate_postings(postings: list[JobPosting]) -> tuple[list[JobPosting], int]:
    """Remove duplicate postings by source_job_id and stable fingerprint.

    Returns (unique_postings, duplicates_removed).
    """
    seen_ids: set[str] = set()
    seen_fps: set[str] = set()
    unique: list[JobPosting] = []
    removed = 0

    for p in postings:
        if p.source_job_id in seen_ids or (p.fingerprint and p.fingerprint in seen_fps):
            removed += 1
            continue
        seen_ids.add(p.source_job_id)
        if p.fingerprint:
            seen_fps.add(p.fingerprint)
        unique.append(p)

    return unique, removed
