"""Rule-based hiring outlook and calibrated confidence scoring."""

from __future__ import annotations

from analysis.demand import DemandMetrics
from schemas.report import CompensationSummary, ConfidenceLevel, HiringOutlook


def compute_confidence(postings_count: int, is_compensation: bool = False, disclosed_count: int = 0) -> ConfidenceLevel:
    """Calibrated confidence thresholds based on sample size and completeness."""
    if is_compensation:
        if disclosed_count >= 10:
            return "High"
        if disclosed_count >= 3:
            return "Medium"
        return "Low"

    if postings_count >= 20:
        return "High"
    if postings_count >= 6:
        return "Medium"
    return "Low"


def compute_hiring_outlook(
    demand: DemandMetrics,
    comp: CompensationSummary,
) -> HiringOutlook:
    """Deterministic hiring outlook classification with evidence-backed reason."""
    n = demand.total_postings
    employers = demand.unique_employers

    if n == 0:
        return HiringOutlook(
            label="Hard to fill",
            one_line_reason="No active matching postings were found in the target market.",
        )

    if n < 10:
        return HiringOutlook(
            label="Hard to fill",
            one_line_reason=f"Thin market supply with only {n} relevant postings across {employers} employers.",
        )

    if employers >= 15 and n >= 25:
        return HiringOutlook(
            label="Competitive",
            one_line_reason=(
                f"{n} active postings across {employers} distinct employers indicate strong competition for talent."
            ),
        )

    if comp.disclosed_count >= 5 and n >= 15:
        return HiringOutlook(
            label="Favourable",
            one_line_reason=(
                f"Healthy volume ({n} postings) with transparent pay benchmarks ({comp.disclosure_rate:.0f}% disclosed)."
            ),
        )

    return HiringOutlook(
        label="Competitive",
        one_line_reason=f"{n} relevant postings across {employers} employers; clear JD skills and pay bands matter.",
    )
