# Talent Market Scout — Technical Write-Up

## 1. Architecture
The agent is built as an explicit **LangGraph `StateGraph`** backed by a typed `ScoutState` schema, a `MemorySaver` checkpointer (for thread-scoped pause/resume), and an `InMemoryStore` (for remembering user currency preferences across runs).

Two design choices define the system:
1. **Separation of Orchestration, Context, and Math:**
   - **LangGraph** controls execution flow, conditional routing (`clarify` vs `plan_search`; `broaden_search` max 2 retries vs `dispatch_batches`), and parallel batch fan-out via the **`Send` API** for >200 postings.
   - **Hybrid `.og` (ObjectGraph) Context Engine (`context_engine/`):** Instead of stuffing every instruction into every prompt, each stage performs two-call retrieval (BM25 index search → dependency closure over `->[:requires]` edges + session deduplication). This keeps prompts focused and reduces context token usage.
   - **Deterministic Python Analytics (`analysis/`):** Compensation statistics (min, Q1, median, Q3, disclosure rate), deduplication, employer counts, and canonical skill frequencies are computed deterministically in Python—never via LLM arithmetic.
2. **Structured Output & Tool Calling:** The Adzuna API is exposed as a LangChain `@tool` (`search_jobs_adzuna`) bound to `gemini-2.5-flash`. Final output is enforced through a Pydantic `MarketBrief` schema with a structured-output retry and deterministic fallback.

## 2. Human-in-the-Loop (HITL)
The HITL pause happens immediately after `intake` when `is_clear=False` (e.g., `"Engineer, Texas"`, where both the engineering discipline and city within Texas are ambiguous).
- `clarify_node` calls LangGraph's `interrupt({"questions": ...})`, persisting the full state under `thread_id`.
- When the user submits answers in Streamlit or the CLI, the caller invokes `graph.invoke(Command(resume={"answers": ...}), config={"configurable": {"thread_id": thread_id}})`.
- `clarify_node` parses the answers, updates `HiringRequest` (`role`, `location`, `country_code`), records the Q&A in `run_notes`, and routes to `plan_search`. Clear requests (e.g., `"Data Analyst, Bangalore"`) bypass `clarify` completely.

## 3. Failure Modes (Honest Assessment)
- **Salary Sparsity in Adzuna:** Many Adzuna listings—especially in India—do not disclose pay. When disclosure is 0%, the agent honestly marks compensation as unavailable rather than guessing, which limits pay-band precision.
- **Ambiguous User Answers on Resume:** If a user answers a clarifying question vaguely (e.g., `"any"`), the agent logs an assumption and proceeds with a broader search rather than looping indefinitely; this can return noisier postings.
- **Heuristic Pay-Period Detection:** When Adzuna omits explicit pay-period metadata, values `< 500` are treated as hourly (`* 2080`). Unusual stipends or part-time monthly rates could be misclassified.
- **LLM Quota / Malformed JSON:** On free-tier Gemini quota limits or malformed structured output, the agent retries once and then falls back to deterministic heuristic intake/summary so the run completes without crashing, though narrative prose becomes template-based.

## 4. What's Next
With more time, I would add:
1. **Durable Postgres Checkpointer & Store** (`langgraph-checkpoint-postgres`) for multi-user persistence across server restarts.
2. **Live FX Rate Normalization** (e.g., daily ECB/RBI rates) with explicit rate timestamps so multi-currency postings can be compared safely.
3. **Second HITL Gate (Search Plan Approval):** Let CSMs edit generated `title_variants` before hitting Adzuna.
4. **Evaluation Harness:** Automated regression suite measuring precision, latency, and `.og` token savings across a fixed benchmark of 20 hiring requests.
