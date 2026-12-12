# Joveo Talent Market Scout

A human-in-the-loop (HITL) AI agent built with **LangGraph**, **LangChain**, **Google Gemini**, **Adzuna Jobs API**, **Pydantic**, and a **Hybrid ObjectGraph (`.og`) Context Engine** that turns a hiring request into an evidence-backed talent market brief.

---

## Key Capabilities

1. **Explicit LangGraph `StateGraph`:** Typed `ScoutState`, `MemorySaver` checkpointer for thread-scoped pause/resume, `InMemoryStore` for cross-run user currency preferences, and conditional routing (`clarify` vs `plan_search`; `broaden_search` up to 2 retries vs `dispatch_batches`).
2. **Human-in-the-Loop (`interrupt()` / `Command(resume=...)`):** Pauses on ambiguous requests (e.g., `"Engineer, Texas"`) to ask 1–3 targeted clarifying questions and resumes from the exact checkpoint. Skips the pause on clear requests (e.g., `"Data Analyst, Bangalore"`).
3. **Hybrid `.og` (ObjectGraph) Context Engine (`context_engine/` + `context/*.og`):**
   - **Two-call retrieval:** Call 1 searches a compact BM25 index (`::dense`, `::route`, `::tests`); Call 2 resolves `->[:requires]` dependencies in prerequisite-first order.
   - **Facet filtering & session deduplication:** Delivers role/country/currency-scoped context without repeating already-delivered nodes in the same thread.
4. **Deterministic Evidence Pipeline (`tools/` + `analysis/`):**
   - LangChain `@tool search_jobs_adzuna` bound to Gemini for tool calling.
   - Normalization (hourly/monthly → annual, `None` for missing salary — never `0`), deduplication by `source_job_id` + stable fingerprint, and rate-limit/cache fallback.
   - **All numbers computed in Python** (median, Q1, Q3, disclosure rate, employer frequency, canonical skill counts with alias merging like `Postgres` → `PostgreSQL`).
5. **Parallel Batch Analysis (`Send` API):** Handles >200 postings by fanning out batches of 50 via LangGraph `Send` and merging results.
6. **Structured Output (`MarketBrief`):** Validated Pydantic JSON + readable Markdown with calibrated confidence tags (`High` / `Medium` / `Low`) and `evidence_ids`.

---

## Architecture

```mermaid
flowchart TD
    START([START]) --> Intake[Intake & .OG Context]
    Intake --> Clear{Request Clear?}
    Clear -- No --> Clarify[Pause: interrupt 1-3 Qs]
    Clarify -->|Command resume| Plan[Plan Search]
    Clear -- Yes --> Plan
    Plan --> Fetch[Fetch Jobs via @tool + Normalize + Dedupe]
    Fetch --> Enough{Postings >= 5 or Retries >= 2?}
    Enough -- No --> Broaden[Broaden Search max 2 retries]
    Broaden --> Fetch
    Enough -- Yes --> Dispatch[Fan-out Batches via Send API]
    Dispatch --> Analyze[Analyze Batch Skills]
    Analyze --> Brief[Deterministic Metrics + Pydantic MarketBrief]
    Brief --> END([END])
```

---

## Setup & How to Run

### 1. Clone & Create Virtual Environment
```bash
git clone https://github.com/nomaantalib/talent-market-scout.git
cd talent-market-scout
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment Variables
```bash
cp .env.example .env
```
Fill in `.env`:
- `GEMINI_API_KEY` (Google AI Studio key)
- `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` ([developer.adzuna.com](https://developer.adzuna.com/))

### 3. Run Streamlit Web UI
```bash
streamlit run app.py
```

### 4. Run from CLI
```bash
# Clear request
python run_cli.py "Data Analyst, Bangalore"

# Ambiguous request (interactive pause/resume)
python run_cli.py "Engineer, Texas"
```

### 5. Run Automated Tests
```bash
pytest -v
```

---

## Sample Runs
See `samples/` for two complete runs (JSON + Markdown):
- `samples/clear_data_analyst_bangalore/` — `"Data Analyst, Bangalore"` (no pause)
- `samples/ambiguous_engineer_texas/` — `"Engineer, Texas"` (HITL pause → `"Software Engineer"`, `"Austin, TX"`)

---

## Known Limitations
- **Adzuna salary sparsity:** In markets like India (`in`), many postings omit salary; the agent reports salary as unavailable rather than fabricating a median.
- **In-memory checkpointer:** Uses `MemorySaver` and `InMemoryStore` for local execution; production deployments should swap in Postgres/SQLite-backed LangGraph checkpointers.
- **No cross-currency FX conversion:** If a search returns mixed currencies, compensation stats filter to the target currency rather than applying unverified FX rates.
