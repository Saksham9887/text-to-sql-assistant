"""Validation of LLM-generated SQL before it is executed.

The assistant only ever runs a single read-only SELECT. Validation is layered:

1. A small scanner removes comments and blanks out string literals, so a
   keyword hidden inside a string or comment cannot fool the checks.
2. The statement must start with SELECT or WITH and contain no write/DDL
   keywords and no second statement.
3. The database connection itself is opened read-only (see ``db.py``).
"""
from __future__ import annotations

import re


class UnsafeSQLError(ValueError):
    """Raised when generated SQL is not a single, read-only query."""


_FORBIDDEN = (
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE",
    "ATTACH", "DETACH", "PRAGMA", "VACUUM", "REINDEX",
)
_FORBIDDEN_RE = re.compile(r"\b(?:" + "|".join(_FORBIDDEN) + r")\b", re.IGNORECASE)
_START_RE = re.compile(r"^(?:SELECT|WITH)\b", re.IGNORECASE)


def _scan(sql: str) -> tuple[str, str]:
    """Return (executable_sql, check_sql).

    ``executable_sql`` keeps string literals but drops comments.
    ``check_sql`` also blanks the contents of quoted strings/identifiers.
    """
    exec_parts: list[str] = []
    check_parts: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c in ("'", '"'):
            start = i
            i += 1
            closed = False
            while i < n:
                if sql[i] == c:
                    if i + 1 < n and sql[i + 1] == c:  # doubled quote = escaped
                        i += 2
                        continue
                    closed = True
                    break
                i += 1
            if not closed:
                raise UnsafeSQLError("Unterminated quoted string.")
            i += 1
            exec_parts.append(sql[start:i])
            check_parts.append(c + c)
        elif sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j == -1 else j + 1
            exec_parts.append(" ")
            check_parts.append(" ")
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            if j == -1:
                raise UnsafeSQLError("Unterminated comment.")
            i = j + 2
            exec_parts.append(" ")
            check_parts.append(" ")
        else:
            exec_parts.append(c)
            check_parts.append(c)
            i += 1
    return "".join(exec_parts), "".join(check_parts)


def validate_sql(sql: str) -> str:
    """Return a cleaned, single read-only statement, or raise UnsafeSQLError."""
    if not sql or not sql.strip():
        raise UnsafeSQLError("Empty query.")
    if len(sql) > 5000:
        raise UnsafeSQLError("Query is too long.")

    exec_sql, check_sql = _scan(sql)
    if "`" in check_sql or "[" in check_sql:
        raise UnsafeSQLError("Backtick and bracket quoting are not allowed.")

    exec_sql = exec_sql.strip()
    check_sql = check_sql.strip()
    while check_sql.endswith(";"):
        check_sql = check_sql[:-1].rstrip()
        exec_sql = exec_sql.rstrip()[:-1].rstrip()

    if not check_sql:
        raise UnsafeSQLError("Empty query.")
    if ";" in check_sql:
        raise UnsafeSQLError("Only one statement is allowed.")
    if not _START_RE.match(check_sql):
        raise UnsafeSQLError("Only SELECT queries are allowed.")
    match = _FORBIDDEN_RE.search(check_sql)
    if match:
        raise UnsafeSQLError(f"Forbidden keyword: {match.group(0).upper()}")
    return exec_sql
