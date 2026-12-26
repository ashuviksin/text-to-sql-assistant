"""SQLAlchemy read-only query executor with row caps and execution telemetry."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError


@dataclass(frozen=True)
class ExecutionResult:
    ok: bool
    columns: tuple[str, ...]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    elapsed_ms: float
    error: str | None = None


def create_read_only_sqlite_engine(db_path: Path) -> Engine:
    """Create a SQLAlchemy engine pointing at a SQLite DB in read-only URI mode."""
    resolved = db_path.resolve()
    engine = create_engine(f"sqlite:///file:{resolved}?mode=ro&uri=true", future=True)

    @event.listens_for(engine, "connect")
    def _enforce_query_only(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA query_only = ON;")
        cursor.close()

    return engine


class ReadOnlyQueryExecutor:
    """Executes pre-validated SQL statements with safe row capping."""

    def __init__(self, engine: Engine, max_rows: int = 100) -> None:
        self.engine = engine
        self.max_rows = max_rows

    def execute(self, validated_sql: str) -> ExecutionResult:
        start = time.perf_counter()
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text(validated_sql))
                columns = tuple(result.keys())
                fetched = result.fetchmany(self.max_rows + 1)
                truncated = len(fetched) > self.max_rows
                trimmed = fetched[: self.max_rows]
                rows = [dict(zip(columns, row)) for row in trimmed]
                elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
                return ExecutionResult(
                    ok=True,
                    columns=columns,
                    rows=rows,
                    row_count=len(rows),
                    truncated=truncated,
                    elapsed_ms=elapsed_ms,
                )
        except SQLAlchemyError as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return ExecutionResult(
                ok=False,
                columns=(),
                rows=[],
                row_count=0,
                truncated=False,
                elapsed_ms=elapsed_ms,
                error=str(exc.__cause__ or exc),
            )
