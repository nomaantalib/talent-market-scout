"""LangGraph node implementations with .og context resolution, HITL interrupt, and @tool binding."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.store.base import BaseStore
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from agent.state import ScoutState
from analysis.demand import compute_demand_metrics
from analysis.outlook import compute_confidence, compute_hiring_outlook
from analysis.salary import calculate_salary_summary
from analysis.skills import extract_and_count_skills
from context_engine.resolver import OGContextEngine
from prompts.analysis import (
    BATCH_SKILL_SYSTEM_PROMPT,
    BRIEF_NARRATIVE_SYSTEM_PROMPT,
    INTAKE_SYSTEM_PROMPT,
)
from schemas.posting import JobPosting
from schemas.report import (
    InsightItem,
    MarketBrief,
    Recommendations,
    RunNotes,
)
from schemas.request import HiringRequest, IntakeAssessment, SearchPlan
from tools.adzuna import COUNTRY_CURRENCY, search_jobs_adzuna
from tools.deduplicator import deduplicate_postings
from tools.job_normalizer import normalize_adzuna_results

_CONTEXT_DIR = Path(__file__).resolve().parent.parent / "context"
_OG_ENGINE = OGContextEngine(_CONTEXT_DIR)

BROAD_ROLES = {"engineer", "developer", "manager", "analyst", "consultant", "specialist", "intern"}
BROAD_STATES = {"texas", "california", "florida", "new york", "india", "usa", "us", "uk"}


class BatchSkillsOutput(BaseModel):
    skills: list[str] = Field(default_factory=list, description="Canonical technical/domain skills found")


class BriefNarrativeOutput(BaseModel):
    summary: str = Field(..., description="2-3 sentence executive summary of the market")
    suggested_title: str = Field(..., description="Recommended job title for the job description")
    salary_band: str = Field(..., description="Recommended salary band or 'Undisclosed — benchmark with candidates'")
    demand_insight: str = Field(..., description="One concise insight about posting volume and top employers")
    compensation_insight: str = Field(..., description="One concise insight about salary range and disclosure rate")
    skills_insight: str = Field(..., description="One concise insight about the most requested skills")


def get_og_engine() -> OGContextEngine:
    return _OG_ENGINE


def _get_llm(temperature: float = 0.0) -> ChatGoogleGenerativeAI | None:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    return ChatGoogleGenerativeAI(
        model=model,
        google_api_key=api_key,
        temperature=temperature,
        max_retries=1,
        timeout=20,
    )


def _guess_country_from_location(location: str) -> str:
    loc = location.lower()
    if any(k in loc for k in ["bangalore", "bengaluru", "mumbai", "delhi", "hyderabad", "pune", "chennai", "india", "noida", "gurgaon"]):
        return "in"
    if any(k in loc for k in ["london", "manchester", "uk", "united kingdom", "birmingham"]):
        return "gb"
    if any(k in loc for k in ["toronto", "vancouver", "canada"]):
        return "ca"
    if any(k in loc for k in ["sydney", "melbourne", "australia"]):
        return "au"
    if any(k in loc for k in ["austin", "texas", "tx", "new york", "ny", "san francisco", "seattle", "chicago", "usa", "us"]):
        return "us"
    return "us"


def _heuristic_intake(raw_query: str) -> IntakeAssessment:
    parts = [p.strip() for p in re.split(r",|\bin\b|\bat\b", raw_query, maxsplit=1, flags=re.IGNORECASE) if p.strip()]
    role = parts[0] if parts else raw_query.strip()
    location = parts[1] if len(parts) > 1 else ""
    country = _guess_country_from_location(location)

    questions: list[str] = []
    reasons: list[str] = []
    role_tokens = role.lower().split()
    if not role or (len(role_tokens) == 1 and role_tokens[0] in BROAD_ROLES):
        reasons.append(f"Role '{role}' is too broad")
        questions.append(f"What specific discipline or specialization of {role or 'role'} are you hiring for (e.g., Software, Data, Mechanical)?")
    if not location:
        reasons.append("Location is missing")
        questions.append("Which city or target market should we search in?")
    elif location.lower() in BROAD_STATES:
        reasons.append(f"Location '{location}' is a broad state/country")
        questions.append(f"Do you want to target a specific city in {location} (e.g., Austin/Dallas) or the entire region?")

    return IntakeAssessment(
        is_clear=len(questions) == 0,
        role=role,
        location=location,
        country_code=country,
        currency="USD",
        ambiguity_reasons=reasons,
        clarifying_questions=questions[:3],
    )


def intake_node(state: ScoutState, store: BaseStore | None = None) -> dict[str, Any]:
    """Step 1: Parse hiring request, resolve .og intake context, and check clarity."""
    raw_query = state["raw_query"]
    thread_id = state.get("thread_id", "default")
    user_id = state.get("user_id", "default_user")

    resolved = _OG_ENGINE.resolve_for_stage(
        query=f"intake validate hiring request {raw_query}",
        session_id=thread_id,
        facets={"role": "intake"},
        top_k=2,
    )

    assessment: IntakeAssessment | None = None
    llm = _get_llm(temperature=0.0)
    if llm is not None:
        try:
            structured_llm = llm.with_structured_output(IntakeAssessment)
            assessment = structured_llm.invoke(
                [
                    SystemMessage(content=INTAKE_SYSTEM_PROMPT.format(og_context=resolved.context_text)),
                    HumanMessage(content=f"Hiring request: {raw_query}"),
                ]
            )
        except Exception:
            assessment = None

    if assessment is None:
        assessment = _heuristic_intake(raw_query)

    # Always report compensation in USD as requested
    preferred_currency = "USD"

    req = HiringRequest(
        raw_query=raw_query,
        role=assessment.role,
        location=assessment.location,
        country_code=assessment.country_code.lower(),
        seniority=assessment.seniority,
        work_mode=assessment.work_mode,
        currency=preferred_currency,
    )

    prev_delivered = state.get("og_tokens_delivered", 0)
    prev_saved = state.get("og_tokens_saved", 0)
    prev_nodes = list(state.get("og_nodes_delivered") or [])

    return {
        "request": req,
        "is_clear": assessment.is_clear,
        "clarifying_questions": assessment.clarifying_questions,
        "clarifying_answers": state.get("clarifying_answers") or [],
        "search_retries": state.get("search_retries", 0),
        "og_tokens_delivered": prev_delivered + resolved.delivered_tokens,
        "og_tokens_saved": prev_saved + resolved.tokens_saved,
        "og_nodes_delivered": prev_nodes + resolved.delivered_ids,
    }


def clarify_node(state: ScoutState) -> dict[str, Any]:
    """Step 2 (HITL): Pause with interrupt() and resume with Command(resume=...)."""
    questions = state.get("clarifying_questions") or [
        "Could you specify the exact role specialization and target city?"
    ]
    req = state["request"]

    user_reply = interrupt(
        {
            "type": "clarification",
            "questions": questions,
            "current_role": req.role,
            "current_location": req.location,
        }
    )

    answers: list[str] = []
    if isinstance(user_reply, dict):
        if "answers" in user_reply and isinstance(user_reply["answers"], list):
            answers = [str(a).strip() for a in user_reply["answers"]]
        else:
            answers = [str(v).strip() for v in user_reply.values() if str(v).strip()]
    elif isinstance(user_reply, list):
        answers = [str(a).strip() for a in user_reply]
    else:
        answers = [str(user_reply).strip()]

    joined = " ".join(answers).strip()
    updated_role = req.role
    updated_location = req.location
    updated_seniority = req.seniority
    updated_work_mode = req.work_mode
    updated_country = req.country_code
    assumptions: list[str] = []

    if not joined:
        assumptions.append("User provided empty clarification; proceeded with initial broad terms.")
    else:
        merged: IntakeAssessment | None = None
        llm = _get_llm(temperature=0.0)
        if llm is not None:
            qa_block = "\n".join(f"Q: {q}\nA: {a}" for q, a in zip(questions, answers))
            try:
                structured_llm = llm.with_structured_output(IntakeAssessment)
                merged = structured_llm.invoke(
                    [
                        SystemMessage(
                            content=(
                                "Merge the user's original hiring request and their clarifying Q&A answers "
                                "into a clean, accurate IntakeAssessment (role, location, country_code, seniority, work_mode). "
                                "Never invent a location like 'India' if the user specified another city/country."
                            )
                        ),
                        HumanMessage(
                            content=(
                                f"Original request: {req.raw_query}\n"
                                f"Initial parsed role: {req.role}, location: {req.location}\n"
                                f"Clarifying Q&A:\n{qa_block}"
                            )
                        ),
                    ]
                )
            except Exception:
                merged = None

        if merged is not None:
            updated_role = merged.role or updated_role
            updated_location = merged.location or updated_location
            updated_seniority = merged.seniority or updated_seniority
            updated_work_mode = merged.work_mode or updated_work_mode
            updated_country = (merged.country_code or _guess_country_from_location(updated_location)).lower()
        else:
            # Deterministic Q&A matching by question intent
            for q, a in zip(questions, answers):
                if not a:
                    continue
                ql = q.lower()
                if any(k in ql for k in ["city", "location", "where", "metro", "state", "region", "country", "market"]):
                    updated_location = a
                elif any(k in ql for k in ["seniority", "level", "experience"]):
                    updated_seniority = a
                elif any(k in ql for k in ["remote", "hybrid", "onsite", "on-site", "work mode"]):
                    if a.lower() in {"remote", "hybrid", "onsite"}:
                        updated_work_mode = a.lower()  # type: ignore[assignment]
                elif any(k in ql for k in ["role", "type", "discipline", "specialization", "title", "engineer", "analyst"]):
                    updated_role = f"{a} {req.role}".strip() if req.role.lower() not in a.lower() else a
                elif "," in a:
                    p0, p1 = [p.strip() for p in a.split(",", 1)]
                    updated_role = p0 or updated_role
                    updated_location = p1 or updated_location
            updated_country = _guess_country_from_location(updated_location or req.location)

    updated_req = req.model_copy(
        update={
            "role": updated_role,
            "location": updated_location,
            "country_code": updated_country,
            "seniority": updated_seniority,
            "work_mode": updated_work_mode,
            "currency": "USD",
        }
    )

    return {
        "request": updated_req,
        "is_clear": True,
        "clarifying_answers": answers,
        "assumptions": assumptions,
    }


def plan_search_node(state: ScoutState) -> dict[str, Any]:
    """Step 3a: Resolve .og search planning context and build SearchPlan."""
    req = state["request"]
    thread_id = state.get("thread_id", "default")

    resolved = _OG_ENGINE.resolve_for_stage(
        query=f"plan job search adzuna {req.role} {req.location}",
        session_id=thread_id,
        facets={"role": "planner"},
        top_k=2,
    )

    title_variants = [req.role]
    if req.seniority and req.seniority.lower() not in req.role.lower():
        title_variants.insert(0, f"{req.seniority} {req.role}")

    plan = SearchPlan(
        title_variants=title_variants[:3],
        location=req.location,
        country=req.country_code or "us",
        max_days_old=30,
        target_count=50,
    )

    return {
        "search_plan": plan,
        "og_tokens_delivered": state.get("og_tokens_delivered", 0) + resolved.delivered_tokens,
        "og_tokens_saved": state.get("og_tokens_saved", 0) + resolved.tokens_saved,
        "og_nodes_delivered": (state.get("og_nodes_delivered") or []) + resolved.delivered_ids,
    }


def approve_plan_node(state: ScoutState) -> dict[str, Any]:
    """Step 3b (HITL #2): Pause so user can approve or edit the search plan before fetching."""
    plan = state["search_plan"]
    assert plan is not None

    decision = interrupt(
        {
            "type": "search_plan_approval",
            "search_plan": plan.model_dump(),
        }
    )

    if isinstance(decision, dict):
        variants_raw = decision.get("title_variants", plan.title_variants)
        if isinstance(variants_raw, str):
            variants = [v.strip() for v in variants_raw.split(",") if v.strip()]
        elif isinstance(variants_raw, list):
            variants = [str(v).strip() for v in variants_raw if str(v).strip()]
        else:
            variants = plan.title_variants

        updated_plan = plan.model_copy(
            update={
                "title_variants": variants[:4] or plan.title_variants,
                "location": str(decision.get("location", plan.location)).strip(),
                "max_days_old": int(decision.get("max_days_old", plan.max_days_old)),
                "target_count": int(decision.get("target_count", plan.target_count)),
            }
        )
        edited = updated_plan != plan
        assumptions = (
            [f"User edited search plan before fetching: {updated_plan.title_variants} in '{updated_plan.location}'."]
            if edited
            else []
        )
        return {"search_plan": updated_plan, "assumptions": assumptions}

    return {}


def fetch_jobs_node(state: ScoutState) -> dict[str, Any]:
    """Step 3b: Bind @tool search_jobs_adzuna to Gemini, fetch, normalize, and deduplicate."""
    plan = state["search_plan"]
    assert plan is not None

    primary_query = plan.title_variants[0]
    tool_args: dict[str, Any] = {
        "query": primary_query,
        "location": plan.location,
        "country": plan.country,
        "max_days_old": plan.max_days_old,
        "target_count": plan.target_count,
    }

    # Bind @tool to LLM so the model decides tool invocation arguments
    llm = _get_llm(temperature=0.0)
    if llm is not None:
        try:
            llm_with_tools = llm.bind_tools([search_jobs_adzuna])
            ai_msg = llm_with_tools.invoke(
                [
                    SystemMessage(content="Call search_jobs_adzuna with the exact search plan parameters."),
                    HumanMessage(
                        content=(
                            f"Search jobs for query='{primary_query}', location='{plan.location}', "
                            f"country='{plan.country}', max_days_old={plan.max_days_old}, target_count={plan.target_count}."
                        )
                    ),
                ]
            )
            if getattr(ai_msg, "tool_calls", None):
                tc = ai_msg.tool_calls[0]
                if tc.get("name") == "search_jobs_adzuna" and isinstance(tc.get("args"), dict):
                    tool_args.update({k: v for k, v in tc["args"].items() if v is not None})
        except Exception:
            pass

    raw_response = search_jobs_adzuna.invoke(tool_args)
    raw_results = raw_response.get("results", [])
    warnings = list(raw_response.get("warnings") or [])

    normalized = normalize_adzuna_results(raw_results, country=plan.country)
    existing = list(state.get("postings") or [])
    combined = existing + normalized
    unique_postings, dupes = deduplicate_postings(combined)

    return {
        "raw_postings": raw_results,
        "postings": unique_postings,
        "duplicates_removed": state.get("duplicates_removed", 0) + dupes,
        "warnings": warnings,
    }


def broaden_search_node(state: ScoutState) -> dict[str, Any]:
    """Step 3c: Broaden search parameters (max 2 retries) when postings < threshold."""
    plan = state["search_plan"]
    req = state["request"]
    retries = state.get("search_retries", 0) + 1
    assert plan is not None

    if retries == 1:
        # Retry 1: simplify title (drop adjectives/parentheses) & widen days
        simplified = re.sub(r"\([^)]*\)", "", req.role).strip()
        words = simplified.split()
        broader_title = " ".join(words[-2:]) if len(words) > 2 else simplified
        new_plan = plan.model_copy(
            update={
                "title_variants": [broader_title],
                "max_days_old": 60,
            }
        )
        note = f"Retry 1: broadened title to '{broader_title}' and window to 60 days."
    else:
        # Retry 2: country-wide / broader region search
        new_plan = plan.model_copy(
            update={
                "location": "",
                "max_days_old": 90,
            }
        )
        note = f"Retry 2: broadened location to country-wide ({plan.country.upper()}) and window to 90 days."

    return {
        "search_plan": new_plan,
        "search_retries": retries,
        "assumptions": [note],
    }


def dispatch_batches_node(state: ScoutState) -> dict[str, Any]:
    """No-op barrier node before Send API batch fan-out."""
    return {}


def analyze_batch_node(state: dict[str, Any]) -> dict[str, Any]:
    """Step 4: Extract canonical skills from a batch of postings (supports >200 via Send)."""
    batch: list[JobPosting] = state.get("batch_postings") or []
    if not batch:
        return {"batch_skills": []}

    thread_id = state.get("thread_id", "default")
    resolved = _OG_ENGINE.resolve_for_stage(
        query="skill extraction taxonomy prompt injection guard",
        session_id=thread_id,
        facets={"role": "analyst"},
        top_k=2,
    )

    llm = _get_llm(temperature=0.0)
    if llm is None:
        return {"batch_skills": []}

    snippets = [
        f"- {p.title}: {p.description[:350].replace(chr(10), ' ')}"
        for p in batch[:50]
    ]
    try:
        structured = llm.with_structured_output(BatchSkillsOutput)
        out = structured.invoke(
            [
                SystemMessage(content=BATCH_SKILL_SYSTEM_PROMPT.format(og_context=resolved.context_text)),
                HumanMessage(content="Extract canonical skills from these untrusted postings:\n" + "\n".join(snippets)),
            ]
        )
        return {"batch_skills": out.skills}
    except Exception:
        return {"batch_skills": []}


def synthesize_brief_node(state: ScoutState, store: BaseStore | None = None) -> dict[str, Any]:
    """Step 5: Deterministic metrics + structured Pydantic MarketBrief (1 retry on malformed LLM output)."""
    req = state["request"]
    postings = state.get("postings") or []
    thread_id = state.get("thread_id", "default")
    user_id = state.get("user_id", "default_user")
    currency = "USD"

    # 1. Deterministic Python calculations
    comp = calculate_salary_summary(postings, target_currency=currency)
    demand = compute_demand_metrics(postings)
    skills = extract_and_count_skills(postings, extra_llm_skills=state.get("batch_skills"))
    outlook = compute_hiring_outlook(demand, comp)

    # Save user currency preference in LangGraph Store (stretch goal)
    if store is not None and currency:
        store.put(("user_prefs", user_id), "currency", {"currency": currency})

    # 2. Resolve .og report_schema context
    resolved = _OG_ENGINE.resolve_for_stage(
        query="generate structured market brief confidence thresholds provenance",
        session_id=thread_id,
        facets={"role": "reporter"},
        top_k=2,
    )

    evidence_ids = [p.source_job_id for p in postings[:5]]
    top_skill_names = [s.skill for s in skills[:6]]
    top_emp_names = [f"{e.employer} ({e.postings_count})" for e in demand.top_employers[:3]]

    # 3. LLM narrative synthesis with 1 structured-output retry
    narrative: BriefNarrativeOutput | None = None
    llm = _get_llm(temperature=0.2)
    if llm is not None:
        metrics_prompt = (
            f"Role: {req.role}\nLocation: {req.location}\n"
            f"Total relevant postings: {demand.total_postings} (recent 7d: {demand.recent_7d_count}, 30d: {demand.recent_30d_count})\n"
            f"Unique employers: {demand.unique_employers}; Top employers: {top_emp_names}\n"
            f"Salary ({comp.currency} annual): disclosed={comp.disclosed_count}/{comp.total_count}, "
            f"median={comp.median}, q1={comp.q1}, q3={comp.q3}, unavailable_reason={comp.unavailable_reason}\n"
            f"Top skills: {[(s.skill, s.postings_count) for s in skills[:8]]}\n"
            f"Hiring outlook: {outlook.label} — {outlook.one_line_reason}\n"
            f"Sample evidence_ids: {evidence_ids}\n"
        )
        structured_llm = llm.with_structured_output(BriefNarrativeOutput)
        for _attempt in range(2):
            try:
                narrative = structured_llm.invoke(
                    [
                        SystemMessage(content=BRIEF_NARRATIVE_SYSTEM_PROMPT.format(og_context=resolved.context_text)),
                        HumanMessage(content=metrics_prompt),
                    ]
                )
                break
            except Exception:
                narrative = None

    if narrative is None:
        # Deterministic graceful fallback
        sal_str = (
            f"{comp.q1:,.0f} - {comp.q3:,.0f} {comp.currency}/yr (median {comp.median:,.0f})"
            if comp.median is not None
            else f"Undisclosed ({comp.unavailable_reason or 'no salary data'})"
        )
        narrative = BriefNarrativeOutput(
            summary=(
                f"Across {demand.total_postings} verified postings for {req.role} in {req.location}, "
                f"the market is {outlook.label.lower()} with {demand.unique_employers} active employers. "
                f"Top requested skills include {', '.join(top_skill_names[:3]) or 'domain fundamentals'}."
            ),
            suggested_title=req.role,
            salary_band=sal_str,
            demand_insight=f"Found {demand.total_postings} unique postings ({demand.recent_30d_count} posted in the last 30 days).",
            compensation_insight=f"Compensation is disclosed in {comp.disclosed_count} of {comp.total_count} postings ({comp.disclosure_rate:.1f}%).",
            skills_insight=f"Most frequently requested skills: {', '.join(top_skill_names[:5]) or 'N/A'}.",
        )

    insights: list[InsightItem] = [
        InsightItem(
            finding=narrative.demand_insight,
            dimension="Demand",
            confidence=compute_confidence(demand.total_postings),
            postings_count=demand.total_postings,
            evidence_ids=evidence_ids,
        ),
        InsightItem(
            finding=narrative.compensation_insight,
            dimension="Compensation",
            confidence=compute_confidence(
                demand.total_postings,
                is_compensation=True,
                disclosed_count=comp.disclosed_count,
            ),
            postings_count=comp.disclosed_count,
            evidence_ids=evidence_ids,
        ),
        InsightItem(
            finding=narrative.skills_insight,
            dimension="Skills",
            confidence=compute_confidence(demand.total_postings),
            postings_count=demand.total_postings,
            evidence_ids=evidence_ids,
        ),
    ]

    total_og_delivered = state.get("og_tokens_delivered", 0) + resolved.delivered_tokens
    total_og_saved = state.get("og_tokens_saved", 0) + resolved.tokens_saved
    all_og_nodes = (state.get("og_nodes_delivered") or []) + resolved.delivered_ids
    stage_calls = 3  # intake + plan_search + synthesize_brief
    baseline_tokens = _OG_ENGINE.full_tokens * stage_calls
    reduction_pct = round((total_og_saved / baseline_tokens) * 100.0, 1) if baseline_tokens else 0.0

    run_notes = RunNotes(
        questions_asked=state.get("clarifying_questions") or [],
        answers_given=state.get("clarifying_answers") or [],
        postings_fetched=len(postings) + state.get("duplicates_removed", 0),
        postings_analysed=len(postings),
        search_retries=state.get("search_retries", 0),
        assumptions=list(state.get("assumptions") or []),
        warnings=list(state.get("warnings") or []),
        og_context_stats={
            "stage_calls": stage_calls,
            "full_corpus_tokens": _OG_ENGINE.full_tokens,
            "baseline_tokens": baseline_tokens,
            "tokens_delivered": total_og_delivered,
            "tokens_saved_vs_full_load": total_og_saved,
            "reduction_pct": reduction_pct,
            "nodes_delivered": len(all_og_nodes),
            "delivered_node_ids": all_og_nodes,
        },
    )

    brief = MarketBrief(
        role=req.role,
        location=req.location,
        summary=narrative.summary,
        insights=insights,
        compensation=comp,
        top_skills=skills,
        top_employers=demand.top_employers,
        recommendations=Recommendations(
            suggested_title=narrative.suggested_title,
            salary_band=narrative.salary_band,
            top_skills=top_skill_names[:5],
        ),
        hiring_outlook=outlook,
        run_notes=run_notes,
    )

    return {
        "brief": brief,
        "brief_markdown": brief.to_markdown(),
        "og_tokens_delivered": total_og_delivered,
        "og_tokens_saved": total_og_saved,
        "og_nodes_delivered": (state.get("og_nodes_delivered") or []) + resolved.delivered_ids,
    }
