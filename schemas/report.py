"""Structured Market Brief Pydantic schema and Markdown renderer."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ConfidenceLevel = Literal["High", "Medium", "Low"]
HiringOutlookLabel = Literal["Favourable", "Competitive", "Hard to fill"]


class InsightItem(BaseModel):
    finding: str
    dimension: Literal["Demand", "Compensation", "Skills", "Market"] = "Market"
    confidence: ConfidenceLevel
    postings_count: int = Field(..., ge=0)
    evidence_ids: list[str] = Field(default_factory=list)


class CompensationSummary(BaseModel):
    currency: str
    period: str = "annual"
    disclosed_count: int = 0
    total_count: int = 0
    disclosure_rate: float = 0.0
    minimum: float | None = None
    q1: float | None = None
    median: float | None = None
    q3: float | None = None
    maximum: float | None = None
    unavailable_reason: str | None = None


class SkillCount(BaseModel):
    skill: str
    postings_count: int
    share_pct: float


class EmployerCount(BaseModel):
    employer: str
    postings_count: int


class Recommendations(BaseModel):
    suggested_title: str
    salary_band: str
    top_skills: list[str] = Field(default_factory=list)


class HiringOutlook(BaseModel):
    label: HiringOutlookLabel
    one_line_reason: str


class RunNotes(BaseModel):
    questions_asked: list[str] = Field(default_factory=list)
    answers_given: list[str] = Field(default_factory=list)
    postings_fetched: int = 0
    postings_analysed: int = 0
    search_retries: int = 0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    og_context_stats: dict[str, Any] = Field(default_factory=dict)


class MarketBrief(BaseModel):
    role: str
    location: str
    summary: str = Field(..., description="2-3 sentences on the market for this role and location")
    insights: list[InsightItem] = Field(default_factory=list)
    compensation: CompensationSummary
    top_skills: list[SkillCount] = Field(default_factory=list)
    top_employers: list[EmployerCount] = Field(default_factory=list)
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes

    def to_markdown(self) -> str:
        comp = self.compensation
        median_str = (
            f"{comp.median:,.0f} {comp.currency}/yr"
            if comp.median is not None
            else "Undisclosed"
        )
        og = self.run_notes.og_context_stats
        og_summary = (
            f"{og.get('tokens_delivered', 0):,} tokens delivered vs {og.get('baseline_tokens', 0):,} baseline "
            f"({og.get('tokens_saved_vs_full_load', 0):,} saved · {og.get('reduction_pct', 0):.1f}% reduction)"
            if og
            else "N/A"
        )

        lines: list[str] = [
            f"# Talent Market Brief: {self.role} — {self.location}",
            "",
            "## Market Snapshot",
            "| Metric | Value |",
            "| :--- | :--- |",
            f"| **Target Role** | {self.role} |",
            f"| **Target Location** | {self.location} |",
            f"| **Postings Analysed** | {self.run_notes.postings_analysed} (fetched: {self.run_notes.postings_fetched}) |",
            f"| **Hiring Outlook** | **{self.hiring_outlook.label}** |",
            f"| **Median Annual Pay** | {median_str} |",
            f"| **Salary Disclosure** | {comp.disclosed_count}/{comp.total_count} ({comp.disclosure_rate:.1f}%) |",
            f"| **.OG Context Efficiency** | {og_summary} |",
            "",
            "## Executive Summary",
            self.summary,
            "",
            f"## Hiring Outlook: **{self.hiring_outlook.label}**",
            f"> {self.hiring_outlook.one_line_reason}",
            "",
            "## Key Insights & Evidence",
            "| Dimension | Confidence | Sample | Finding | Evidence IDs |",
            "| :--- | :---: | :---: | :--- | :--- |",
        ]
        for item in self.insights:
            ev = ", ".join(f"`{eid}`" for eid in item.evidence_ids[:3]) if item.evidence_ids else "N/A"
            safe_finding = item.finding.replace("|", "\\|")
            lines.append(
                f"| **{item.dimension}** | `{item.confidence}` | {item.postings_count} | {safe_finding} | {ev} |"
            )

        lines.extend(["", "## Compensation Benchmark"])
        if comp.median is not None:
            lines.extend(
                [
                    "| Statistic | Amount |",
                    "| :--- | :--- |",
                    f"| **Currency & Period** | {comp.currency} ({comp.period}) |",
                    f"| **Disclosure Rate** | {comp.disclosed_count} of {comp.total_count} postings ({comp.disclosure_rate:.1f}%) |",
                    f"| **Minimum** | {comp.minimum:,.0f} {comp.currency} |",
                    f"| **Q1 (25th Percentile)** | {comp.q1:,.0f} {comp.currency} |",
                    f"| **Median (50th Percentile)** | **{comp.median:,.0f} {comp.currency}** |",
                    f"| **Q3 (75th Percentile)** | {comp.q3:,.0f} {comp.currency} |",
                    f"| **Maximum** | {comp.maximum:,.0f} {comp.currency} |",
                ]
            )
        else:
            lines.append(
                f"> **Salary Data Unavailable:** {comp.unavailable_reason or 'No postings disclosed pay.'} "
                "(Missing salaries are never fabricated.)"
            )

        lines.extend(["", "## Top Requested Skills"])
        if self.top_skills:
            lines.extend(
                [
                    "| Rank | Skill | Postings | Share |",
                    "| :---: | :--- | :---: | :---: |",
                ]
            )
            for idx, sk in enumerate(self.top_skills[:10], start=1):
                lines.append(f"| {idx} | **{sk.skill}** | {sk.postings_count} | {sk.share_pct:.1f}% |")
        else:
            lines.append("- No clear skill signals extracted from the sampled postings.")

        lines.extend(["", "## Top Hiring Employers"])
        if self.top_employers:
            total_p = max(1, self.run_notes.postings_analysed)
            lines.extend(
                [
                    "| Rank | Employer | Active Postings | Share |",
                    "| :---: | :--- | :---: | :---: |",
                ]
            )
            for idx, emp in enumerate(self.top_employers[:5], start=1):
                share = (emp.postings_count / total_p) * 100.0
                lines.append(f"| {idx} | **{emp.employer}** | {emp.postings_count} | {share:.1f}% |")
        else:
            lines.append("- No employer data available.")

        lines.extend(
            [
                "",
                "## Client Recommendations (JD & Offer Strategy)",
                f"- **Suggested Job Title:** {self.recommendations.suggested_title}",
                f"- **Recommended Salary Band:** {self.recommendations.salary_band}",
                f"- **Lead Skills for Job Description:** {', '.join(self.recommendations.top_skills) or 'N/A'}",
                "",
                "## Run Notes & Audit Trail",
                f"- **Postings Fetched / Analysed:** {self.run_notes.postings_fetched} fetched → {self.run_notes.postings_analysed} unique analysed",
                f"- **Search Broadening Retries:** {self.run_notes.search_retries} (max 2)",
            ]
        )
        if og:
            node_list = ", ".join(f"`{nid}`" for nid in og.get("delivered_node_ids", [])) or f"{og.get('nodes_delivered', 0)} nodes"
            lines.append(
                f"- **.OG Context Engine:** {og.get('nodes_delivered', 0)} nodes delivered across "
                f"{og.get('stage_calls', 3)} stage calls ({og.get('tokens_delivered', 0):,} tokens vs "
                f"{og.get('baseline_tokens', 0):,} full-corpus baseline; **{og.get('tokens_saved_vs_full_load', 0):,} tokens saved / "
                f"{og.get('reduction_pct', 0):.1f}% reduction**)"
            )
            lines.append(f"  - **Resolved .OG Nodes:** {node_list}")
        if self.run_notes.questions_asked:
            lines.extend(
                [
                    "",
                    "### Clarifying Questions & User Answers (HITL)",
                    "| # | Question Asked | User Answer |",
                    "| :---: | :--- | :--- |",
                ]
            )
            for idx, (q, a) in enumerate(zip(self.run_notes.questions_asked, self.run_notes.answers_given), start=1):
                lines.append(f"| {idx} | {q.replace('|', '\\|')} | {a.replace('|', '\\|')} |")
        if self.run_notes.assumptions:
            lines.append(f"- **Assumptions:** {'; '.join(self.run_notes.assumptions)}")
        if self.run_notes.warnings:
            lines.append(f"- **Warnings:** {'; '.join(self.run_notes.warnings)}")

        return "\n".join(lines) + "\n"
