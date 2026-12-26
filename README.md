# Guardrailed Agentic Text-to-SQL Assistant (Portfolio Demo)

> **Sanitized Reference Implementation:** Uses 100% synthetic hyperlocal food-delivery data (no proprietary schemas, credentials, or production records). Demonstrates the architecture and safety patterns behind building auditable, read-only Text-to-SQL workflows for stakeholder analytics.

## Why This Matters

Stakeholders constantly wait on ad-hoc SQL pulls for routine KPIs (AOV, SLA breach rates, funnel conversion, vendor turnaround). Giving an LLM direct database access without guardrails creates unacceptable risks: DDL/DML mutations, runaway full-table scans, hallucinated columns, and silent wrong answers.

This project implements a **defense-in-depth agentic Text-to-SQL loop**:

```mermaid
flowchart LR
    Q[User Question] --> SI[Schema Inspector<br/>Grounding]
    SI --> P[SQL Planner<br/>LLM or Offline Demo]
    P --> V{SQL Validator<br/>Read-Only Safeguards}
    V -- Invalid --> R[Bounded Error Repair<br/>max 2 retries]
    R --> V
    V -- Valid --> E[SQLAlchemy Executor<br/>Row Cap & Read-Only]
    E --> O[Structured JSON Answer<br/>SQL + Rows + Audit Trail]
```

## Safeguards Implemented

- **Schema Grounding (`src/schema_inspector.py`):** Dynamically inspects table definitions, column types, foreign keys, and allowlisted values from SQLAlchemy metadata so prompts only expose approved tables.
- **Strict Read-Only Validation (`src/sql_validator.py`):**
  - Blocks multi-statement SQL (`;`), SQL comments (`--`, `/* */`), and non-read keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`, `ATTACH`, `PRAGMA`, `EXEC`, etc.).
  - Allows **only** `SELECT` and `WITH ... SELECT` CTE statements.
  - Enforces an explicit **table allowlist** (including CTE-aware table extraction so CTE aliases don't trigger false positives).
  - Enforces a **maximum `LIMIT`** cap automatically.
- **Bounded Repair Loop (`src/assistant.py`):** On validation or execution errors, feeds structured error diagnostics back to the planner up to `max_retries=2` times before safely abstaining.
- **Read-Only Execution (`src/query_executor.py`):** Opens SQLite in URI read-only mode (`mode=ro`) with `PRAGMA query_only = ON` (and supports read-only MySQL connection strings via `READ_ONLY_DATABASE_URL`), caps fetched rows, and returns typed execution telemetry (`elapsed_ms`, `row_count`, `truncated`).
- **Auditable Structured JSON Output:** Every answer includes the natural-language question, validated SQL, row results, validation audit trace, retry count, and explicit error/abstention state.

## Quickstart (Zero API Keys Required)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Seed the synthetic food-delivery database (SQLite)
python schema/seed_db.py

# 2. Run the end-to-end demo (includes safe questions + blocked injection test)
python demo.py

# 3. Run the unit & integration test suite
pytest -v
```

### Using with Live MySQL + an LLM Provider

1. Copy `.env.example` to `.env`.
2. Point `DATABASE_URL` to a **dedicated read-only database user** (see `schema/mysql_schema.sql` for an example schema + least-privilege `GRANT SELECT` statement).
3. Plug your preferred LLM client (OpenAI, Gemini, Anthropic, Ollama, etc.) into a subclass/callable matching the `SQLPlanner` protocol in `src/assistant.py`.

## Project Structure

```text
01_text_to_sql_assistant/
├── schema/
│   ├── seed_db.py              # Generates synthetic SQLite DB (5 tables, 50+ clusters)
│   └── mysql_schema.sql        # Equivalent MySQL DDL + read-only user grant example
├── src/
│   ├── schema_inspector.py     # Allowlisted schema grounding context builder
│   ├── sql_validator.py        # Read-only AST/token guardrails + LIMIT injection
│   ├── query_executor.py       # SQLAlchemy read-only executor with row cap & timing
│   ├── prompt_templates.py     # Schema-grounded prompt + structured JSON contract
│   └── assistant.py            # Agentic generate -> validate -> repair -> execute loop
├── tests/
│   └── test_sql_validator.py   # Safeguard & end-to-end workflow tests
├── demo.py                     # Offline runnable walkthrough
├── .env.example
└── requirements.txt
```

## Evaluation Checklist for Production

Before rolling out a Text-to-SQL assistant to stakeholders:
- Curate a **golden question → SQL** evaluation set covering edge cases (date windows, NULL handling, cancellations vs. completed orders).
- Track **valid-SQL rate**, **execution accuracy**, **blocked unsafe query rate**, **median latency**, and **retry rate**.
- Always enforce read-only permissions at the **database layer** in addition to application-level validation.

## Author

**Ashutosh Vikram Singh** — Generative AI Engineer  
[LinkedIn](https://www.linkedin.com/in/ashuviksin/) · ashuviksin@gmail.com
