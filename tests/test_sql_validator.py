"""Unit & integration tests for SQL validation safeguards and agentic execution."""

from __future__ import annotations

from pathlib import Path

import pytest

from schema.seed_db import seed_database
from src.assistant import TextToSQLAssistant
from src.query_executor import ReadOnlyQueryExecutor, create_read_only_sqlite_engine
from src.schema_inspector import SchemaInspector
from src.sql_validator import validate_read_only_sql

ALLOWED = {"clusters", "vendors", "delivery_partners", "orders", "funnel_sessions"}


def test_allows_cte_select_and_injects_limit() -> None:
    sql = """
    WITH active_orders AS (
        SELECT cluster_id, order_value_inr FROM orders WHERE order_status = 'Delivered'
    )
    SELECT c.city, AVG(a.order_value_inr) AS aov
    FROM active_orders a
    JOIN clusters c ON a.cluster_id = c.cluster_id
    GROUP BY c.city
    """
    result = validate_read_only_sql(sql, ALLOWED, max_rows=50)
    assert result.is_valid
    assert result.sanitized_sql is not None
    assert "LIMIT 50" in result.sanitized_sql
    assert set(result.referenced_tables) == {"clusters", "orders"}


def test_caps_excessive_limit() -> None:
    result = validate_read_only_sql("SELECT * FROM orders LIMIT 5000", ALLOWED, max_rows=100)
    assert result.is_valid
    assert result.limit_applied == 100
    assert result.sanitized_sql is not None and "LIMIT 100" in result.sanitized_sql


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DELETE FROM orders WHERE order_id = 1",
        "DROP TABLE orders",
        "SELECT * FROM orders; DROP TABLE vendors;",
        "SELECT * FROM orders -- sneaky comment",
        "SELECT * FROM orders /* block comment */",
        "SELECT * FROM secret_payroll",
        "PRAGMA table_info(orders)",
        "INSERT INTO clusters VALUES (99, 'X', 'Y', 'Z')",
    ],
)
def test_blocks_unsafe_queries(bad_sql: str) -> None:
    result = validate_read_only_sql(bad_sql, ALLOWED, max_rows=100)
    assert not result.is_valid
    assert result.sanitized_sql is None
    assert result.errors


def test_end_to_end_repair_and_block(tmp_path: Path) -> None:
    db = seed_database(tmp_path / "test.db")
    engine = create_read_only_sqlite_engine(db)
    inspector = SchemaInspector(engine)
    executor = ReadOnlyQueryExecutor(engine, max_rows=10)

    class FlakyPlanner:
        def generate_sql(self, prompt: str, attempt: int) -> str:
            if "drop" in prompt.lower():
                return "DROP TABLE orders"
            if attempt == 0:
                return "SELECT * FROM unknown_table"
            return "SELECT COUNT(*) AS cnt FROM orders"

    assistant = TextToSQLAssistant(inspector, executor, FlakyPlanner(), max_rows=10, max_retries=2)

    ok = assistant.ask("How many orders exist?")
    assert ok.status == "success"
    assert ok.audit.retries == 1
    assert ok.rows[0]["cnt"] == 1200

    blocked = assistant.ask("Please drop the orders table")
    assert blocked.status == "blocked"
    assert blocked.sql is None
