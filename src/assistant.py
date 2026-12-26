"""Agentic Text-to-SQL workflow with grounding, validation, bounded repair, and JSON audit."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Protocol

from .prompt_templates import build_sql_generation_prompt
from .query_executor import ReadOnlyQueryExecutor
from .schema_inspector import SchemaInspector
from .sql_validator import validate_read_only_sql


class SQLPlanner(Protocol):
    """Protocol for any LLM client or deterministic mock planner."""

    def generate_sql(self, prompt: str, attempt: int) -> str:
        ...


@dataclass(frozen=True)
class AuditTrail:
    retries: int
    referenced_tables: list[str]
    limit_applied: int | None
    elapsed_ms: float
    truncated: bool
    validation_errors: list[str]


@dataclass(frozen=True)
class AssistantResponse:
    question: str
    status: str  # "success" | "blocked" | "error"
    sql: str | None
    row_count: int
    rows: list[dict[str, Any]]
    summary: str
    audit: AuditTrail

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TextToSQLAssistant:
    """Orchestrates schema grounding -> SQL generation -> validation -> bounded repair -> execution."""

    def __init__(
        self,
        inspector: SchemaInspector,
        executor: ReadOnlyQueryExecutor,
        planner: SQLPlanner,
        max_rows: int = 100,
        max_retries: int = 2,
    ) -> None:
        self.inspector = inspector
        self.executor = executor
        self.planner = planner
        self.max_rows = max_rows
        self.max_retries = max_retries
        self._schema_context = inspector.to_prompt_context()

    def ask(self, question: str) -> AssistantResponse:
        previous_sql: str | None = None
        error_feedback: str | None = None
        last_errors: list[str] = []

        for attempt in range(self.max_retries + 1):
            prompt = build_sql_generation_prompt(
                question=question,
                schema_context=self._schema_context,
                max_rows=self.max_rows,
                previous_sql=previous_sql,
                error_feedback=error_feedback,
            )
            candidate_sql = self.planner.generate_sql(prompt, attempt)
            validation = validate_read_only_sql(
                raw_sql=candidate_sql,
                allowed_tables=self.inspector.allowed_tables,
                max_rows=self.max_rows,
            )

            if not validation.is_valid or validation.sanitized_sql is None:
                last_errors = list(validation.errors)
                previous_sql = candidate_sql
                error_feedback = "; ".join(validation.errors)
                continue

            exec_result = self.executor.execute(validation.sanitized_sql)
            if exec_result.ok:
                summary = (
                    f"Returned {exec_result.row_count} row(s) in {exec_result.elapsed_ms} ms "
                    f"from {', '.join(validation.referenced_tables) or 'query'}."
                )
                return AssistantResponse(
                    question=question,
                    status="success",
                    sql=validation.sanitized_sql,
                    row_count=exec_result.row_count,
                    rows=exec_result.rows,
                    summary=summary,
                    audit=AuditTrail(
                        retries=attempt,
                        referenced_tables=list(validation.referenced_tables),
                        limit_applied=validation.limit_applied,
                        elapsed_ms=exec_result.elapsed_ms,
                        truncated=exec_result.truncated,
                        validation_errors=[],
                    ),
                )

            last_errors = [exec_result.error or "Unknown SQL execution error."]
            previous_sql = validation.sanitized_sql
            error_feedback = last_errors[0]

        status = "blocked" if any("Forbidden" in e or "Only SELECT" in e or "Unauthorized" in e or "Multiple" in e for e in last_errors) else "error"
        return AssistantResponse(
            question=question,
            status=status,
            sql=None,
            row_count=0,
            rows=[],
            summary=f"Query stopped after {self.max_retries + 1} attempt(s): {'; '.join(last_errors)}",
            audit=AuditTrail(
                retries=self.max_retries,
                referenced_tables=[],
                limit_applied=None,
                elapsed_ms=0.0,
                truncated=False,
                validation_errors=last_errors,
            ),
        )
