"""Core workflow: question -> SQL -> validate -> execute -> explain."""
from __future__ import annotations

import re
import sqlite3
import time
from dataclasses import dataclass, field

from .llm import LLMClient
from .safety import UnsafeSQLError, validate_sql
from .schema import get_schema_text

SQL_SYSTEM_PROMPT = """You are an expert SQLite analyst.
Given a database schema and a business question, write ONE SQLite SELECT query that answers it.

Rules:
- Return only the SQL query, with no explanation and no markdown fences.
- Use only the tables and columns in the schema. Never invent columns.
- Only read data: no INSERT, UPDATE, DELETE, DROP, ALTER, CREATE or PRAGMA.
- Dates are stored as TEXT in YYYY-MM-DD format; use strftime() for month or year logic.
- Use the foreign keys shown in the schema for joins.
- Window functions and CTEs are allowed.
- Round money and percentages to 2 decimal places.
- Give columns clear aliases."""

SUMMARY_SYSTEM_PROMPT = """You explain query results to a non-technical colleague in 2 to 3 sentences.
Use only the numbers present in the data you are given. Do not invent figures or causes."""


class AssistantError(RuntimeError):
    """Raised when no valid, working query could be produced."""


@dataclass
class QueryResult:
    question: str
    sql: str
    columns: list[str]
    rows: list[tuple]
    truncated: bool
    attempts: int
    summary: str | None = None
    errors: list[str] = field(default_factory=list)


_FENCE_RE = re.compile(r"```(?:sql)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)


def extract_sql(text: str) -> str:
    """Pull the SQL out of a model reply, tolerating markdown fences."""
    match = _FENCE_RE.search(text)
    return (match.group(1) if match else text).strip()


class Assistant:
    def __init__(
        self,
        conn: sqlite3.Connection,
        llm: LLMClient,
        *,
        max_rows: int = 50,
        max_retries: int = 1,
        timeout_s: float = 10.0,
        summarize: bool = True,
    ) -> None:
        self.conn = conn
        self.llm = llm
        self.max_rows = max_rows
        self.max_retries = max_retries
        self.timeout_s = timeout_s
        self.summarize = summarize
        self.schema = get_schema_text(conn)

    def ask(self, question: str) -> QueryResult:
        base_prompt = (
            f"Schema:\n{self.schema}\n\nQuestion: {question}\n\nReturn only the SQL query."
        )
        prompt = base_prompt
        errors: list[str] = []
        total_attempts = self.max_retries + 1

        for attempt in range(1, total_attempts + 1):
            raw = self.llm.complete(SQL_SYSTEM_PROMPT, prompt)
            sql = extract_sql(raw)
            try:
                safe_sql = validate_sql(sql)
                columns, rows, truncated = self._execute(safe_sql)
            except (UnsafeSQLError, sqlite3.Error) as exc:
                errors.append(f"attempt {attempt}: {exc}")
                prompt = (
                    f"{base_prompt}\n\nYour previous query was:\n{sql}\n\n"
                    f"It failed with this error:\n{exc}\n\n"
                    "Fix it and return only the corrected SQL query."
                )
                continue

            summary = None
            if self.summarize and rows:
                summary = self._summarize(question, safe_sql, columns, rows)
            return QueryResult(question, safe_sql, columns, rows, truncated, attempt, summary, errors)

        raise AssistantError(
            f"No working query after {total_attempts} attempt(s). Last error: {errors[-1]}"
        )

    def _execute(self, sql: str) -> tuple[list[str], list[tuple], bool]:
        deadline = time.monotonic() + self.timeout_s
        self.conn.set_progress_handler(
            lambda: 1 if time.monotonic() > deadline else 0, 10_000
        )
        try:
            cursor = self.conn.execute(sql)
            columns = [d[0] for d in cursor.description] if cursor.description else []
            rows = cursor.fetchmany(self.max_rows + 1)
        finally:
            self.conn.set_progress_handler(None, 0)
        truncated = len(rows) > self.max_rows
        return columns, rows[: self.max_rows], truncated

    def _summarize(self, question, sql, columns, rows) -> str | None:
        preview = "\n".join(
            [" | ".join(columns)] + [" | ".join(str(v) for v in row) for row in rows[:20]]
        )
        prompt = f"Question: {question}\n\nSQL used:\n{sql}\n\nResult (first rows):\n{preview}"
        try:
            return self.llm.complete(SUMMARY_SYSTEM_PROMPT, prompt).strip()
        except Exception:  # a failed summary must not lose the query result
            return None
