import json
from pathlib import Path

import pytest

from tests.conftest import FakeLLM
from text2sql.assistant import Assistant, AssistantError, extract_sql
from text2sql.evaluate import evaluate, normalize


def test_extract_sql_handles_fences():
    assert extract_sql("```sql\nSELECT 1\n```") == "SELECT 1"
    assert extract_sql("```\nSELECT 2\n```") == "SELECT 2"
    assert extract_sql("  SELECT 3  ") == "SELECT 3"


def test_answers_a_question(conn):
    llm = FakeLLM(["```sql\nSELECT COUNT(*) AS n FROM sales\n```", "There are 400 sales."])
    result = Assistant(conn, llm).ask("How many sales are there?")
    assert result.rows == [(400,)]
    assert result.columns == ["n"]
    assert result.summary == "There are 400 sales."
    assert result.attempts == 1


def test_prompt_contains_schema_and_question(conn):
    llm = FakeLLM(["SELECT 1"])
    Assistant(conn, llm, summarize=False).ask("Anything?")
    assert "TABLE sales" in llm.prompts[0]
    assert "Question: Anything?" in llm.prompts[0]


def test_retries_after_sql_error_and_feeds_error_back(conn):
    llm = FakeLLM(["SELECT nonexistent FROM sales", "SELECT COUNT(*) FROM sales"])
    result = Assistant(conn, llm, summarize=False).ask("count")
    assert result.attempts == 2
    assert result.rows == [(400,)]
    assert "no such column" in llm.prompts[1]
    assert result.errors


def test_unsafe_sql_is_never_executed(conn):
    llm = FakeLLM(["DELETE FROM sales", "DROP TABLE sales"])
    with pytest.raises(AssistantError):
        Assistant(conn, llm, summarize=False).ask("wipe it")
    assert conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 400


def test_gives_up_after_retries(conn):
    llm = FakeLLM(["SELECT bad FROM sales"] * 3)
    with pytest.raises(AssistantError):
        Assistant(conn, llm, max_retries=2, summarize=False).ask("q")
    assert llm.replies == []


def test_truncates_large_results(conn):
    llm = FakeLLM(["SELECT sale_id FROM sales"])
    result = Assistant(conn, llm, max_rows=5, summarize=False).ask("all ids")
    assert len(result.rows) == 5
    assert result.truncated is True


def test_summary_failure_does_not_lose_result(conn):
    class Flaky:
        def __init__(self):
            self.calls = 0

        def complete(self, system, user):
            self.calls += 1
            if self.calls == 1:
                return "SELECT 1 AS x"
            raise RuntimeError("API down")

    result = Assistant(conn, Flaky()).ask("one")
    assert result.rows == [(1,)]
    assert result.summary is None


def test_normalize_ignores_row_and_column_order_and_float_noise():
    a = [(1, 2.0001), (3, 4.0)]
    b = [(4.0, 3), (2.0, 1)]
    assert normalize(a) == normalize(b)


def test_gold_queries_all_run_and_match_themselves(conn):
    questions = json.loads(Path("eval/questions.json").read_text(encoding="utf-8"))
    gold = {q["question"]: q["gold_sql"] for q in questions}

    class GoldLLM:
        def complete(self, system, user):
            question = user.split("Question: ")[1].split("\n")[0]
            return gold[question]

    results = evaluate(conn, GoldLLM(), questions)
    assert all(r["passed"] for r in results), [r for r in results if not r["passed"]]
    assert len(results) == 10
