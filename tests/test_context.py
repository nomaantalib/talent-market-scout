"""Tests for the Hybrid .OG Context Engine."""

from pathlib import Path

from context_engine.resolver import OGContextEngine

CONTEXT_DIR = Path(__file__).resolve().parent.parent / "context"


def test_two_call_index_and_dependency_closure():
    engine = OGContextEngine(CONTEXT_DIR)
    # Call 1: synonym routing ("CTC" should match salary-analysis via ::route)
    entries = engine.search_index("What expected CTC should we offer?", facets={"role": "analyst"})
    ids = [e.id for e in entries]
    assert "salary-analysis" in ids

    # Call 2: dependency closure should automatically include salary-policy before salary-analysis
    resolved = engine.resolve_context(["salary-analysis"], session_id="t1")
    assert "salary-policy" in resolved.delivered_ids
    assert resolved.delivered_ids.index("salary-policy") < resolved.delivered_ids.index("salary-analysis")
    assert resolved.tokens_saved > 0


def test_session_context_deduplication():
    engine = OGContextEngine(CONTEXT_DIR)
    first = engine.resolve_context(["salary-analysis"], session_id="dup-session")
    assert "salary-policy" in first.delivered_ids

    # Second call in same session skips already-delivered nodes
    second = engine.resolve_context(["salary-analysis"], session_id="dup-session")
    assert second.delivered_ids == []
    assert "salary-policy" in second.skipped_ids
    assert "salary-analysis" in second.skipped_ids

    # Explicit force_reload re-delivers
    reloaded = engine.resolve_context(["salary-analysis"], session_id="dup-session", force_reload=True)
    assert "salary-analysis" in reloaded.delivered_ids


def test_facet_filtering_country_currency():
    engine = OGContextEngine(CONTEXT_DIR)
    resolved_in = engine.resolve_context(
        ["currency-in", "currency-us"],
        session_id="facet-in",
        facets={"country": "IN", "currency": "INR"},
    )
    assert "currency-in" in resolved_in.delivered_ids
    assert "currency-us" not in resolved_in.delivered_ids
