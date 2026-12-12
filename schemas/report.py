"""Structured Market Brief Pydantic schema and Markdown renderer."""

from __future__ import annotations

from typing import Literal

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
    og_context_stats: dict[str, int] = Field(default_factory=dict)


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
        lines: list[str] = [
            f"# Talent Market Brief: {self.role} — {self.location}",
            "",
            "## Summary",
            self.summary,
            "",
            f"## Hiring Outlook: **{self.hiring_outlook.label}**",
            f"> {self.hiring_outlook.one_line_reason}",
            "",
            "## Key Insights",
        ]
        for item in self.insights:
            ev = ", ".join(item.evidence_ids[:3]) if item.evidence_ids else "N/A"
            lines.append(
                f"- **[{item.confidence} | {item.postings_count} postings]** ({item.dimension}) "
                f"{item.finding} _(evidence: {ev})_"
            )

        lines.extend(["", "## Compensation"])
        comp = self.compensation
        if comp.median is not None:
            lines.extend(
                [
                    f"- **Currency / Period:** {comp.currency} ({comp.period})",
                    f"- **Disclosure Rate:** {comp.disclosed_count}/{comp.total_count} ({comp.disclosure_rate:.1f}%)",
                    f"- **Range (Min / Q1 / Median / Q3 / Max):** "
                    f"{comp.minimum:,.0f} / {comp.q1:,.0f} / {comp.median:,.0f} / {comp.q3:,.0f} / {comp.maximum:,.0f} {comp.currency}",
                ]
            )
        else:
            lines.append(
                f"- **Salary Data:** Unavailable ({comp.unavailable_reason or 'no postings disclosed pay'})."
            )

        lines.extend(["", "## Top Requested Skills"])
        if self.top_skills:
            for sk in self.top_skills[:10]:
                lines.append(f"- **{sk.skill}**: {sk.postings_count} postings ({sk.share_pct:.1f}%)")
        else:
            lines.append("- No clear skill signals extracted.")

        lines.extend(["", "## Top Hiring Employers"])
        if self.top_employers:
            for emp in self.top_employers[:5]:
                lines.append(f"- **{emp.employer}**: {emp.postings_count} postings")
        else:
            lines.append("- No employer data available.")

        lines.extend(
            [
                "",
                "## Recommendations",
                f"- **Suggested Job Title:** {self.recommendations.suggested_title}",
                f"- **Recommended Salary Band:** {self.recommendations.salary_band}",
                f"- **Lead Skills for JD:** {', '.join(self.recommendations.top_skills) or 'N/A'}",
                "",
                "## Run Notes",
                f"- **Postings Fetched / Analysed:** {self.run_notes.postings_fetched} / {self.run_notes.postings_analysed}",
                f"- **Search Broadening Retries:** {self.run_notes.search_retries}",
            ]
        )
        if self.run_notes.questions_asked:
            lines.append("- **Clarifying Q&A:**")
            for q, a in zip(self.run_notes.questions_asked, self.run_notes.answers_given):
                lines.append(f"  - Q: {q} -> A: {a}")
        if self.run_notes.assumptions:
            lines.append(f"- **Assumptions:** {'; '.join(self.run_notes.assumptions)}")
        if self.run_notes.warnings:
            lines.append(f"- **Warnings:** {'; '.join(self.run_notes.warnings)}")
        if self.run_notes.og_context_stats:
            lines.append(f"- **.OG Context Stats:** {self.run_notes.og_context_stats}")

        return "\n".join(lines) + "\n"
