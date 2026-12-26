"""Schema grounding helper built on top of SQLAlchemy inspection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from sqlalchemy import Engine, inspect


@dataclass(frozen=True)
class TableSchema:
    name: str
    columns: tuple[str, ...]
    foreign_keys: tuple[str, ...]


class SchemaInspector:
    """Extracts an allowlisted, prompt-friendly database schema summary."""

    def __init__(self, engine: Engine, allowed_tables: Iterable[str] | None = None) -> None:
        self.engine = engine
        inspector = inspect(engine)
        all_tables = sorted(inspector.get_table_names())
        if allowed_tables is None:
            self.allowed_tables = frozenset(all_tables)
        else:
            requested = {t.lower() for t in allowed_tables}
            self.allowed_tables = frozenset(t for t in all_tables if t.lower() in requested)

        self._tables: list[TableSchema] = []
        for table in sorted(self.allowed_tables):
            cols = tuple(f"{c['name']} ({c['type']})" for c in inspector.get_columns(table))
            fks = tuple(
                f"{', '.join(fk['constrained_columns'])} -> "
                f"{fk['referred_table']}({', '.join(fk['referred_columns'])})"
                for fk in inspector.get_foreign_keys(table)
            )
            self._tables.append(TableSchema(name=table, columns=cols, foreign_keys=fks))

    @property
    def tables(self) -> list[TableSchema]:
        return list(self._tables)

    def to_prompt_context(self) -> str:
        """Render the allowlisted schema into compact text for LLM grounding."""
        lines = [f"Dialect: {self.engine.dialect.name}", "Allowed Tables:"]
        for table in self._tables:
            lines.append(f"- {table.name}: {', '.join(table.columns)}")
            for fk in table.foreign_keys:
                lines.append(f"    FK: {fk}")
        return "\n".join(lines)
