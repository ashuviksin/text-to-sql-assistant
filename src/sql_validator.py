"""Read-only SQL validation safeguards for Text-to-SQL pipelines."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

FORBIDDEN_KEYWORDS = frozenset(
    {
        "insert",
        "update",
        "delete",
        "drop",
        "alter",
        "truncate",
        "create",
        "replace",
        "attach",
        "detach",
        "pragma",
        "vacuum",
        "grant",
        "revoke",
        "exec",
        "execute",
        "call",
        "copy",
        "load_extension",
        "into",
    }
)

_COMMENT_PATTERN = re.compile(r"(--|/\*|\*/)")
_STRING_LITERAL_PATTERN = re.compile(r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"")
_CTE_NAME_PATTERN = re.compile(r"(?:\bwith\b(?:\s+recursive)?|,)\s*([a-zA-Z_][a-zA-Z0-9_]*)\s+as\s*\(", re.IGNORECASE)
_TABLE_REF_PATTERN = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_.]*)", re.IGNORECASE)
_LIMIT_PATTERN = re.compile(r"\blimit\s+(\d+)\b", re.IGNORECASE)


@dataclass(frozen=True)
class ValidationResult:
    is_valid: bool
    sanitized_sql: str | None
    errors: tuple[str, ...]
    referenced_tables: tuple[str, ...]
    limit_applied: int | None


def _strip_literals(sql: str) -> str:
    return _STRING_LITERAL_PATTERN.sub("''", sql)


def validate_read_only_sql(
    raw_sql: str,
    allowed_tables: Iterable[str],
    max_rows: int = 100,
) -> ValidationResult:
    """Validate that a SQL query is a single read-only SELECT/CTE over allowlisted tables."""
    errors: list[str] = []
    if not raw_sql or not raw_sql.strip():
        return ValidationResult(False, None, ("Query is empty.",), (), None)

    sql = raw_sql.strip()
    # Strip a single trailing semicolon, then forbid any remaining semicolons.
    if sql.endswith(";"):
        sql = sql[:-1].strip()

    if _COMMENT_PATTERN.search(_strip_literals(sql)):
        errors.append("SQL comments (-- or /* */) are not permitted.")

    stripped = _strip_literals(sql)
    if ";" in stripped:
        errors.append("Multiple SQL statements are not permitted.")

    first_token = stripped.split(None, 1)[0].lower() if stripped.split() else ""
    if first_token not in {"select", "with"}:
        errors.append("Only SELECT or WITH ... SELECT read-only queries are permitted.")

    tokens = set(re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", stripped.lower()))
    blocked = sorted(tokens & FORBIDDEN_KEYWORDS)
    if blocked:
        errors.append(f"Forbidden SQL keyword(s) detected: {', '.join(blocked)}.")

    cte_names = {m.lower() for m in _CTE_NAME_PATTERN.findall(stripped)}
    allowed_lower = {t.lower() for t in allowed_tables}
    referenced = [
        ref.split(".")[-1].lower()
        for ref in _TABLE_REF_PATTERN.findall(stripped)
    ]
    real_tables = sorted({tbl for tbl in referenced if tbl not in cte_names})

    unauthorized = [tbl for tbl in real_tables if tbl not in allowed_lower]
    if unauthorized:
        errors.append(
            f"Unauthorized or unknown table(s): {', '.join(unauthorized)}. "
            f"Allowed: {', '.join(sorted(allowed_lower))}."
        )

    if errors:
        return ValidationResult(False, None, tuple(errors), tuple(real_tables), None)

    limit_match = _LIMIT_PATTERN.search(stripped)
    if limit_match:
        requested = int(limit_match.group(1))
        if requested > max_rows:
            sanitized = _LIMIT_PATTERN.sub(f"LIMIT {max_rows}", sql, count=1)
            applied_limit = max_rows
        else:
            sanitized = sql
            applied_limit = requested
    else:
        sanitized = f"{sql}\nLIMIT {max_rows}"
        applied_limit = max_rows

    return ValidationResult(True, sanitized, (), tuple(real_tables), applied_limit)
