"""CLI runner for Talent Market Scout (supports interactive HITL resume and sample export)."""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path

from dotenv import load_dotenv
from langgraph.types import Command

from agent.graph import build_scout_graph


def run_scout(query: str, auto_answers: list[str] | None = None, out_dir: str | None = None) -> None:
    load_dotenv()
    graph = build_scout_graph()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    result = graph.invoke({"raw_query": query, "thread_id": thread_id}, config=config)

    while "__interrupt__" in result and result["__interrupt__"]:
        payload = result["__interrupt__"][0].value
        if payload.get("type") == "search_plan_approval":
            plan = payload.get("search_plan", {})
            print("\n[PAUSE #2 - Search Plan Approval]")
            print(
                f"  Plan: titles={plan.get('title_variants')}, location='{plan.get('location')}', "
                f"country='{plan.get('country')}', max_days_old={plan.get('max_days_old')}, target={plan.get('target_count')}"
            )
            result = graph.invoke(Command(resume={"approved": True}), config=config)
        else:
            questions = payload.get("questions", [])
            print("\n[PAUSE #1 - Clarification Needed]")
            answers: list[str] = []
            for idx, q in enumerate(questions):
                print(f"  Q{idx + 1}: {q}")
                if auto_answers and idx < len(auto_answers):
                    ans = auto_answers[idx]
                    print(f"  A{idx + 1} (auto): {ans}")
                else:
                    ans = input(f"  A{idx + 1}: ").strip()
                answers.append(ans)
            result = graph.invoke(Command(resume={"answers": answers}), config=config)

    brief = result["brief"]
    md_text = result["brief_markdown"]
    print("\n" + md_text)

    if out_dir:
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        (out_path / "brief.json").write_text(json.dumps(brief.model_dump(), indent=2), encoding="utf-8")
        (out_path / "brief.md").write_text(md_text, encoding="utf-8")
        print(f"Saved sample outputs to {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Joveo Talent Market Scout from CLI.")
    parser.add_argument("query", help="Hiring request, e.g. 'Data Analyst, Bangalore'")
    parser.add_argument("--answers", nargs="*", help="Optional pre-filled answers for HITL pause")
    parser.add_argument("--out-dir", help="Directory to write brief.json and brief.md")
    args = parser.parse_args()
    run_scout(args.query, auto_answers=args.answers, out_dir=args.out_dir)
