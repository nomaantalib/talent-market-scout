"""Streamlit UI for Joveo Talent Market Scout (supports HITL interrupt/resume)."""

from __future__ import annotations

import json
import uuid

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

# Handle HITL Interrupt Pause
if st.session_state.interrupt_payload:
    payload = st.session_state.interrupt_payload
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
            with st.spinner("Resuming workflow and analysing market..."):
                resumed = graph.invoke(Command(resume={"answers": answers}), config=config)
            if "__interrupt__" in resumed and resumed["__interrupt__"]:
                st.session_state.interrupt_payload = resumed["__interrupt__"][0].value
            else:
                st.session_state.interrupt_payload = None
                st.session_state.graph_result = resumed
            st.rerun()

# Render Final Structured Market Brief
if st.session_state.graph_result and st.session_state.graph_result.get("brief"):
    brief = st.session_state.graph_result["brief"]
    md_text = st.session_state.graph_result.get("brief_markdown") or brief.to_markdown()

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
        brief.run_notes.og_context_stats.get("tokens_saved_vs_full_load", 0),
    )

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
