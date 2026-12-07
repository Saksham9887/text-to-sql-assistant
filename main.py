"""Command-line interface: ask business questions in plain English.

Examples:
    python main.py "Which region had the highest revenue in 2025?"
    python main.py                 # interactive mode
"""
from __future__ import annotations

import argparse
import sys

from text2sql.assistant import Assistant, AssistantError
from text2sql.db import connect_readonly
from text2sql.llm import AnthropicClient


def format_table(columns: list[str], rows: list[tuple], max_width: int = 40) -> str:
    def cell(v) -> str:
        s = "NULL" if v is None else str(v)
        return s if len(s) <= max_width else s[: max_width - 3] + "..."

    body = [[cell(v) for v in row] for row in rows]
    widths = [
        max([len(c)] + [len(r[i]) for r in body]) for i, c in enumerate(columns)
    ]
    line = "-+-".join("-" * w for w in widths)
    out = [" | ".join(c.ljust(w) for c, w in zip(columns, widths)), line]
    out += [" | ".join(v.ljust(w) for v, w in zip(r, widths)) for r in body]
    return "\n".join(out)


def answer(assistant: Assistant, question: str) -> None:
    try:
        result = assistant.ask(question)
    except AssistantError as exc:
        print(f"\nCould not answer: {exc}\n")
        return
    print(f"\nSQL:\n{result.sql}\n")
    if result.rows:
        print(format_table(result.columns, result.rows))
        if result.truncated:
            print(f"(showing the first {len(result.rows)} rows)")
    else:
        print("No rows returned.")
    if result.summary:
        print(f"\nSummary: {result.summary}")
    if result.attempts > 1:
        print(f"\n(The first query failed; the answer came from attempt {result.attempts}.)")
    print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ask questions about a SQLite database in plain English.")
    parser.add_argument("question", nargs="*", help="Question to ask. Omit for interactive mode.")
    parser.add_argument("--db", default="data/retail.db", help="Path to the SQLite database.")
    parser.add_argument("--max-rows", type=int, default=50)
    parser.add_argument("--retries", type=int, default=1, help="Retries after a failed query.")
    parser.add_argument("--no-summary", action="store_true", help="Skip the plain-English summary.")
    args = parser.parse_args(argv)

    try:
        conn = connect_readonly(args.db)
        llm = AnthropicClient()
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"Error: {exc}")
        if isinstance(exc, FileNotFoundError):
            print("Create the sample database first: python -m text2sql.sample_data")
        return 1

    assistant = Assistant(
        conn, llm, max_rows=args.max_rows, max_retries=args.retries, summarize=not args.no_summary
    )

    if args.question:
        answer(assistant, " ".join(args.question))
        return 0

    print("Ask a question about the data (blank line or 'exit' to quit).")
    while True:
        try:
            question = input("question> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question or question.lower() in {"exit", "quit"}:
            break
        answer(assistant, question)
    return 0


if __name__ == "__main__":
    sys.exit(main())
