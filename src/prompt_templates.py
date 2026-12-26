"""Schema-grounded prompt template and structured JSON output contract."""

from __future__ import annotations

SYSTEM_PROMPT = """You are a read-only analytics SQL assistant.
Rules:
1. Use ONLY the tables and columns listed in the provided schema.
2. Output a single SELECT or WITH ... SELECT query (no DDL, DML, comments, or multiple statements).
3. Always qualify ratios cleanly and handle division by zero.
4. Never invent table or column names; if the question cannot be answered from the schema, abstain.
5. Return strict JSON matching the output schema below.
"""

OUTPUT_JSON_SCHEMA = {
    "type": "object",
    "required": ["question", "status", "sql", "row_count", "summary", "audit"],
    "properties": {
        "question": {"type": "string"},
        "status": {"type": "string", "enum": ["success", "blocked", "error"]},
        "sql": {"type": ["string", "null"]},
        "row_count": {"type": "integer"},
        "rows": {"type": "array", "items": {"type": "object"}},
        "summary": {"type": "string"},
        "audit": {
            "type": "object",
            "properties": {
                "retries": {"type": "integer"},
                "referenced_tables": {"type": "array", "items": {"type": "string"}},
                "limit_applied": {"type": ["integer", "null"]},
                "elapsed_ms": {"type": "number"},
                "truncated": {"type": "boolean"},
                "validation_errors": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
}


def build_sql_generation_prompt(
    question: str,
    schema_context: str,
    max_rows: int = 100,
    previous_sql: str | None = None,
    error_feedback: str | None = None,
) -> str:
    """Build a schema-grounded prompt, optionally including error diagnostics for repair."""
    parts = [
        SYSTEM_PROMPT.strip(),
        "",
        schema_context.strip(),
        "",
        f"Row cap: LIMIT {max_rows}",
        f"Question: {question.strip()}",
    ]
    if previous_sql and error_feedback:
        parts.extend(
            [
                "",
                "Previous attempt failed validation/execution. Fix the error and return only valid SQL:",
                f"Previous SQL: {previous_sql}",
                f"Error: {error_feedback}",
            ]
        )
    return "\n".join(parts)
