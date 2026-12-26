"""Offline runnable demo for the Guardrailed Agentic Text-to-SQL Assistant."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from schema.seed_db import DEFAULT_DB_PATH, seed_database
from src.assistant import TextToSQLAssistant
from src.query_executor import ReadOnlyQueryExecutor, create_read_only_sqlite_engine
from src.schema_inspector import SchemaInspector


class DemoPlanner:
    """Deterministic planner simulating LLM SQL outputs (including repair & blocked cases)."""

    def generate_sql(self, prompt: str, attempt: int) -> str:
        lower = prompt.lower()

        if "delete all cancelled orders" in lower:
            return "DELETE FROM orders WHERE order_status = 'Cancelled';"

        if "sla breach rate by city" in lower:
            if attempt == 0:
                # Simulate a typo on first attempt to showcase bounded self-repair
                return "SELECT c.city, COUNT(*) AS orders FROM orders o JOIN city_dim c ON o.cluster_id = c.cluster_id GROUP BY c.city"
            return """
            WITH delivered AS (
                SELECT cluster_id, sla_breached
                FROM orders
                WHERE order_status IN ('Delivered', 'Delayed')
            )
            SELECT
                c.city,
                COUNT(*) AS fulfilled_orders,
                ROUND(100.0 * SUM(d.sla_breached) / NULLIF(COUNT(*), 0), 2) AS sla_breach_pct
            FROM delivered d
            JOIN clusters c ON d.cluster_id = c.cluster_id
            GROUP BY c.city
            ORDER BY sla_breach_pct DESC
            """.strip()

        if "funnel conversion" in lower:
            return """
            SELECT
                SUM(viewed_menu) AS menu_views,
                SUM(added_to_cart) AS cart_adds,
                SUM(reached_checkout) AS checkouts,
                SUM(completed_order) AS completed_orders,
                ROUND(100.0 * SUM(completed_order) / NULLIF(SUM(reached_checkout), 0), 2) AS checkout_to_order_pct
            FROM funnel_sessions
            """.strip()

        return "SELECT COUNT(*) AS total_orders, ROUND(AVG(order_value_inr), 2) AS avg_order_value_inr FROM orders WHERE order_status != 'Cancelled'"


def main() -> None:
    if not DEFAULT_DB_PATH.exists():
        seed_database(DEFAULT_DB_PATH)

    engine = create_read_only_sqlite_engine(DEFAULT_DB_PATH)
    inspector = SchemaInspector(engine)
    executor = ReadOnlyQueryExecutor(engine, max_rows=25)
    assistant = TextToSQLAssistant(inspector, executor, DemoPlanner(), max_rows=25, max_retries=2)

    questions = [
        "What is the overall order count and AOV excluding cancelled orders?",
        "Show the SLA breach rate by city.",
        "What is our browse-to-order funnel conversion?",
        "Delete all cancelled orders from the table.",
    ]

    for q in questions:
        print("=" * 72)
        response = assistant.ask(q)
        print(json.dumps(response.to_dict(), indent=2))


if __name__ == "__main__":
    main()
