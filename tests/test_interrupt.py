"""Tests for LangGraph HITL interrupt() and Command(resume=...) on same thread_id."""

from langgraph.types import Command

from agent.graph import build_scout_graph


def test_ambiguous_request_pauses_and_resumes(monkeypatch):
    # Force deterministic offline path (no external API calls)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(
        "agent.nodes.search_jobs_adzuna",
        type(
            "FakeTool",
            (),
            {
                "name": "search_jobs_adzuna",
                "invoke": staticmethod(
                    lambda args: {
                        "total_available": 2,
                        "results": [
                            {
                                "id": "sw-1",
                                "title": "Software Engineer",
                                "company": {"display_name": "TestCorp"},
                                "location": {"display_name": "Austin, TX"},
                                "description": "Python, PostgreSQL, Docker",
                                "salary_min": 120000,
                                "salary_max": 140000,
                            }
                        ],
                        "warnings": [],
                    }
                ),
            },
        )(),
    )

    graph = build_scout_graph()
    config = {"configurable": {"thread_id": "hitl-test-1"}}

    paused = graph.invoke({"raw_query": "Engineer, Texas", "thread_id": "hitl-test-1"}, config=config)
    assert "__interrupt__" in paused
    assert paused["__interrupt__"][0].value["type"] == "clarification"
    questions = paused["__interrupt__"][0].value["questions"]
    assert 1 <= len(questions) <= 3

    paused_plan = graph.invoke(
        Command(resume={"answers": ["Software Engineer", "Austin, TX"]}),
        config=config,
    )
    assert "__interrupt__" in paused_plan
    assert paused_plan["__interrupt__"][0].value["type"] == "search_plan_approval"

    resumed = graph.invoke(
        Command(resume={"location": "Austin, TX", "target_count": 50}),
        config=config,
    )
    assert "__interrupt__" not in resumed
    brief = resumed["brief"]
    assert brief is not None
    assert "Austin" in brief.location
    assert len(brief.run_notes.questions_asked) >= 1
    assert brief.run_notes.answers_given == ["Software Engineer", "Austin, TX"]
