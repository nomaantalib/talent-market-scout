"""Streamlit UI for Joveo Talent Market Scout (supports HITL interrupt/resume & visual analytics)."""

from __future__ import annotations

import json
import uuid

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from langgraph.types import Command

from agent.graph import build_scout_graph

load_dotenv()

st.set_page_config(page_title="Joveo Talent Market Scout", page_icon="🧭", layout="wide")


@st.cache_resource
def get_graph():
    return build_scout_graph()


def _init_session() -> None:
    if "thread_id" not in st.session_state:
        st.session_state.thread_id = str(uuid.uuid4())
    if "graph_result" not in st.session_state:
        st.session_state.graph_result = None
    if "interrupt_payload" not in st.session_state:
        st.session_state.interrupt_payload = None


def _donut_chart(df: pd.DataFrame, category_col: str, value_col: str, title: str) -> alt.Chart:
    return (
        alt.Chart(df)
        .mark_arc(innerRadius=48, outerRadius=95)
        .encode(
            theta=alt.Theta(field=value_col, type="quantitative"),
            color=alt.Color(field=category_col, type="nominal", legend=alt.Legend(orient="bottom")),
            tooltip=[
                alt.Tooltip(category_col, title="Category"),
                alt.Tooltip(value_col, title="Postings"),
            ],
        )
        .properties(title=title, height=280)
    )


_init_session()
graph = get_graph()

st.title("🧭 Joveo Talent Market Scout")
st.caption("LangGraph HITL Agent · Hybrid .OG Context Engine · Deterministic Evidence Pipeline")

with st.sidebar:
    st.subheader("Run Controls")
    if st.button("New Session / Reset"):
        st.session_state.thread_id = str(uuid.uuid4())
        st.session_state.graph_result = None
        st.session_state.interrupt_payload = None
        st.rerun()
    st.text(f"Thread ID: {st.session_state.thread_id[:8]}...")
    st.markdown(
        "**Example clear request:**\n`Data Analyst, Bangalore`\n\n"
        "**Example ambiguous request:**\n`Engineer, Texas`"
    )

query = st.text_input(
    "Enter hiring request (role, location, optional seniority/currency):",
    placeholder="e.g. Data Analyst, Bangalore  or  Engineer, Texas",
)

if st.button("Run Market Scout", type="primary", disabled=not query.strip()):
    st.session_state.thread_id = str(uuid.uuid4())
    st.session_state.interrupt_payload = None
    config = {"configurable": {"thread_id": st.session_state.thread_id}}
    with st.spinner("Running Talent Market Scout..."):
        result = graph.invoke(
            {"raw_query": query.strip(), "thread_id": st.session_state.thread_id},
            config=config,
        )
    if "__interrupt__" in result and result["__interrupt__"]:
        st.session_state.interrupt_payload = result["__interrupt__"][0].value
        st.session_state.graph_result = None
    else:
        st.session_state.graph_result = result
        st.session_state.interrupt_payload = None

# Handle HITL Interrupt Pauses (1: Clarification, 2: Search Plan Approval)
if st.session_state.interrupt_payload:
    payload = st.session_state.interrupt_payload
    if payload.get("type") == "search_plan_approval":
        plan = payload.get("search_plan", {})
        st.info("⏸️ Review & approve (or edit) the Search Plan before fetching Adzuna postings:")
        with st.form("approve_plan_form"):
            variants_str = st.text_input(
                "Title Variants (comma-separated)",
                value=", ".join(plan.get("title_variants", [])),
            )
            loc_str = st.text_input("Target Location", value=plan.get("location", ""))
            col_a, col_b = st.columns(2)
            max_days = col_a.number_input(
                "Max Posting Age (days)",
                min_value=1,
                max_value=90,
                value=int(plan.get("max_days_old", 30)),
            )
            target_cnt = col_b.number_input(
                "Target Postings Count",
                min_value=10,
                max_value=250,
                value=int(plan.get("target_count", 50)),
            )
            approved = st.form_submit_button("Approve & Fetch Jobs")
            if approved:
                config = {"configurable": {"thread_id": st.session_state.thread_id}}
                with st.spinner("Fetching postings & analysing market..."):
                    resumed = graph.invoke(
                        Command(
                            resume={
                                "title_variants": variants_str,
                                "location": loc_str,
                                "max_days_old": int(max_days),
                                "target_count": int(target_cnt),
                            }
                        ),
                        config=config,
                    )
                if "__interrupt__" in resumed and resumed["__interrupt__"]:
                    st.session_state.interrupt_payload = resumed["__interrupt__"][0].value
                else:
                    st.session_state.interrupt_payload = None
                    st.session_state.graph_result = resumed
                st.rerun()
    else:
        st.warning("⏸️ Clarification needed before searching the job market:")
        questions = payload.get("questions", [])
        with st.form("clarify_form"):
            answers: list[str] = []
            for idx, q in enumerate(questions):
                ans = st.text_input(f"Q{idx + 1}: {q}", key=f"clarify_q_{idx}")
                answers.append(ans)
            submitted = st.form_submit_button("Resume Agent")
            if submitted:
                config = {"configurable": {"thread_id": st.session_state.thread_id}}
                with st.spinner("Resuming workflow..."):
                    resumed = graph.invoke(Command(resume={"answers": answers}), config=config)
                if "__interrupt__" in resumed and resumed["__interrupt__"]:
                    st.session_state.interrupt_payload = resumed["__interrupt__"][0].value
                else:
                    st.session_state.interrupt_payload = None
                    st.session_state.graph_result = resumed
                st.rerun()

# Render Final Structured Market Brief + Visual Analytics
if st.session_state.graph_result and st.session_state.graph_result.get("brief"):
    brief = st.session_state.graph_result["brief"]
    md_text = st.session_state.graph_result.get("brief_markdown") or brief.to_markdown()
    og = brief.run_notes.og_context_stats or {}

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Postings Analysed", brief.run_notes.postings_analysed)
    col2.metric("Hiring Outlook", brief.hiring_outlook.label)
    col3.metric(
        "Median Annual Pay",
        f"{brief.compensation.median:,.0f} {brief.compensation.currency}"
        if brief.compensation.median
        else "Undisclosed",
    )
    col4.metric(
        ".OG Tokens Saved",
        f"{og.get('tokens_saved_vs_full_load', 0):,}",
        delta=f"{og.get('reduction_pct', 0):.1f}% reduction" if og else None,
    )

    with st.expander("🔍 .OG Context Engine Telemetry (Why & How Tokens Were Saved)", expanded=False):
        st.write(
            f"Instead of sending the full `.og` knowledge base (~**{og.get('full_corpus_tokens', 0):,} tokens**) "
            f"on every LLM stage call ({og.get('stage_calls', 3)} calls = **{og.get('baseline_tokens', 0):,} baseline tokens**), "
            f"the Hybrid `.og` Engine used BM25 index search + `->[:requires]` dependency closure + session deduplication "
            f"to deliver only **{og.get('tokens_delivered', 0):,} tokens** across **{og.get('nodes_delivered', 0)} nodes**."
        )
        if og.get("delivered_node_ids"):
            st.code(", ".join(og["delivered_node_ids"]), language="text")

    # Accurate Pie / Donut Charts from verified MarketBrief data
    st.subheader("📊 Visual Market Breakdown (Verified Data)")
    chart_col1, chart_col2, chart_col3 = st.columns(3)

    with chart_col1:
        disclosed = brief.compensation.disclosed_count
        undisclosed = max(0, brief.compensation.total_count - disclosed)
        if brief.compensation.total_count > 0:
            sal_df = pd.DataFrame(
                [
                    {"Status": f"Disclosed ({disclosed})", "Count": disclosed},
                    {"Status": f"Undisclosed ({undisclosed})", "Count": undisclosed},
                ]
            )
            st.altair_chart(
                _donut_chart(sal_df, "Status", "Count", "Salary Disclosure Rate"),
                use_container_width=True,
            )
        else:
            st.info("No postings available for salary disclosure chart.")

    with chart_col2:
        if brief.top_employers:
            top_emp = brief.top_employers[:5]
            top_sum = sum(e.postings_count for e in top_emp)
            other_cnt = max(0, brief.run_notes.postings_analysed - top_sum)
            emp_rows = [{"Employer": e.employer, "Postings": e.postings_count} for e in top_emp]
            if other_cnt > 0:
                emp_rows.append({"Employer": "Other Employers", "Postings": other_cnt})
            emp_df = pd.DataFrame(emp_rows)
            st.altair_chart(
                _donut_chart(emp_df, "Employer", "Postings", "Hiring Employer Share"),
                use_container_width=True,
            )
        else:
            st.info("No employer breakdown available.")

    with chart_col3:
        if brief.top_skills:
            sk_df = pd.DataFrame(
                [{"Skill": s.skill, "Postings": s.postings_count} for s in brief.top_skills[:6]]
            )
            st.altair_chart(
                _donut_chart(sk_df, "Skill", "Postings", "Top 6 Skills (Posting Mentions)"),
                use_container_width=True,
            )
        else:
            st.info("No skill signals extracted.")

    st.markdown("---")
    st.markdown(md_text)

    dl1, dl2 = st.columns(2)
    dl1.download_button(
        "Download Market Brief (Markdown)",
        data=md_text,
        file_name="market_brief.md",
        mime="text/markdown",
    )
    dl2.download_button(
        "Download Market Brief (JSON)",
        data=json.dumps(brief.model_dump(), indent=2),
        file_name="market_brief.json",
        mime="application/json",
    )
