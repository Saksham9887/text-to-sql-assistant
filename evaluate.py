"""Measure execution accuracy against hand-written gold queries.

For each question, the assistant's result set is compared with the result set
of a reference ("gold") query. Row order and column order are ignored, and
numbers are rounded to 2 decimals. This is strict: an extra column or a
different NULL handling counts as a miss.

Usage:
    python -m text2sql.evaluate --db data/retail.db
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from .assistant import Assistant, AssistantError
from .db import connect_readonly
from .llm import AnthropicClient, LLMClient


def normalize(rows: list[tuple]) -> list[tuple]:
    """Make result sets comparable: round floats, ignore column and row order."""

    def cell(value) -> str:
        if isinstance(value, float):
            value = round(value, 2)
        return str(value)

    return sorted(tuple(sorted(cell(v) for v in row)) for row in rows)


def run_gold(conn: sqlite3.Connection, sql: str) -> list[tuple]:
    return conn.execute(sql).fetchall()


def evaluate(conn: sqlite3.Connection, llm: LLMClient, questions: list[dict]) -> list[dict]:
    assistant = Assistant(conn, llm, summarize=False, max_rows=10_000)
    results = []
    for item in questions:
        gold = normalize(run_gold(conn, item["gold_sql"]))
        try:
            answer = assistant.ask(item["question"])
            passed = normalize(answer.rows) == gold
            results.append(
                {"question": item["question"], "passed": passed, "sql": answer.sql, "attempts": answer.attempts}
            )
        except AssistantError as exc:
            results.append({"question": item["question"], "passed": False, "sql": None, "error": str(exc)})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the text-to-SQL assistant.")
    parser.add_argument("--db", default="data/retail.db")
    parser.add_argument("--questions", default="eval/questions.json")
    args = parser.parse_args()

    questions = json.loads(Path(args.questions).read_text(encoding="utf-8"))
    conn = connect_readonly(args.db)
    results = evaluate(conn, AnthropicClient(), questions)

    for i, r in enumerate(results, start=1):
        print(f"[{'PASS' if r['passed'] else 'FAIL'}] Q{i}: {r['question']}")
        if not r["passed"]:
            print(f"        SQL: {r.get('sql') or r.get('error')}")
    passed = sum(r["passed"] for r in results)
    print(f"\nExecution accuracy: {passed}/{len(results)} ({100 * passed / len(results):.0f}%)")


if __name__ == "__main__":
    main()
