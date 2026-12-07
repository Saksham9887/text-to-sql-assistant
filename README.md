# Text-to-SQL Assistant

Ask business questions about a retail database in plain English. An LLM writes the SQL, the tool checks that it is a safe read-only query, runs it, and explains the result in a few sentences.

```
question ──► prompt (schema + question) ──► LLM ──► SQL ──► validator ──► read-only SQLite ──► rows ──► LLM summary
                       ▲                                        │ error
                       └────────── retry with the error message ┘
```

## Why this exists

Simple questions such as "which region grew fastest last quarter?" often wait in an analyst's queue. This project is a small, end-to-end prototype of the fix: a natural-language interface over a SQL database, built with the safety checks and measurements that make it worth trusting.

## How it works

1. **Schema-grounded prompt.** The schema is read from the database itself: tables, columns, types, foreign keys, and the possible values of small text columns (for example `segment` = `'VIP'` or `'Regular'`). This helps the model write correct joins and filters.
2. **Layered safety.** Generated SQL is never trusted:
   - a scanner removes comments and blanks string literals, so keywords hidden inside strings or comments cannot bypass the checks;
   - only a single `SELECT` / `WITH` statement is accepted, and write or DDL keywords are rejected;
   - the connection is opened **read-only** (`mode=ro` plus `PRAGMA query_only`), so SQLite itself refuses writes;
   - results are capped (default 50 rows) and queries time out (default 10 s).
3. **Self-correction.** If a query fails validation or raises a SQLite error, the error is sent back to the model for one retry (configurable).
4. **Grounded explanations.** The summary prompt only sees the returned rows and is told not to invent numbers. A failed summary never loses the query result.
5. **Measured.** `text2sql.evaluate` scores the assistant against hand-written reference queries (execution accuracy).

## Project layout

```
text-to-sql-assistant/
├── main.py                  # CLI (single question or interactive)
├── text2sql/
│   ├── assistant.py         # question -> SQL -> validate -> execute -> summarise
│   ├── safety.py            # SQL validation
│   ├── schema.py            # schema introspection for the prompt
│   ├── llm.py               # LLM client (Anthropic) behind a tiny interface
│   ├── db.py                # read-only connection
│   ├── sample_data.py       # synthetic retail database generator
│   └── evaluate.py          # execution-accuracy evaluation
├── eval/questions.json      # 10 questions with reference SQL
├── tests/                   # pytest suite (runs without an API key)
└── requirements.txt
```

## Setup

Requires Python 3.9+ and an Anthropic API key (https://console.anthropic.com). Calls to the API are billed to your account; this project uses a handful of short requests per question.

```bash
git clone <your-repo-url>
cd text-to-sql-assistant
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

export ANTHROPIC_API_KEY="your-key"  # Windows PowerShell: $env:ANTHROPIC_API_KEY="your-key"
# optional: choose a different model
# export ANTHROPIC_MODEL="claude-sonnet-5-5"

python -m text2sql.sample_data --out data/retail.db
```

## Usage

```bash
python main.py "Which region had the highest revenue in 2025?"
python main.py                       # interactive mode
python main.py --db path/to/your.db "How many orders came from VIP customers?"
python main.py --no-summary "What is the monthly revenue for 2025?"
```

Every answer shows the SQL that was run, the result table, and a short summary, so you can check the query instead of trusting the explanation.

Example questions for the sample database:

- How many customers are in each segment?
- Which product category has the highest total revenue?
- What is the monthly revenue for 2025?
- Which store has the highest revenue in each region?
- For each month of 2025, what is the revenue growth compared with the previous month?

## The sample database

`text2sql.sample_data` generates a **synthetic** retail database (fixed random seed, so it is reproducible): `regions`, `stores`, `customers`, `products` and `sales` (50,000 rows by default). It contains no real business data. Point `--db` at your own SQLite file to use real data.

## Evaluation

`eval/questions.json` holds 10 questions of increasing difficulty (counts, joins, aggregation, window functions, month-over-month growth) with a reference SQL query for each.

```bash
python -m text2sql.evaluate --db data/retail.db
```

The metric is **execution accuracy**: the assistant's result set must match the reference result set. Row and column order are ignored and numbers are rounded to 2 decimals, but an extra column or different NULL handling counts as a miss, so the score is deliberately strict.

**Results:** _run the evaluation yourself and record the date, model and score here._

| Date | Model | Execution accuracy |
|------|-------|--------------------|
|      |       |                    |

## Tests

```bash
pytest
```

The tests use a scripted fake model, so they need no API key. They cover SQL validation (including attempts to hide a write statement in a comment or string), schema extraction, the read-only connection, retries, result truncation, and a check that all 10 reference queries run correctly.

## Limitations

- SQLite only, and tested on a small schema.
- The model can still write valid SQL that answers the wrong question. Always read the displayed SQL.
- The schema, small samples of column values, and the result rows used for the summary are sent to the LLM provider. Do not point it at sensitive data without a plan for that.
- This is a prototype: there is no authentication, rate limiting or query caching.
- The evaluation set is small (10 questions), so treat the score as an indication, not a benchmark.

## Ideas for next steps

- Support PostgreSQL or BigQuery and a larger schema, with table selection before prompting.
- Add a second reviewer step that checks the generated SQL against the question.
- Cache schema and repeated questions; log each query for auditing.
- Expand the evaluation set and track accuracy across models and prompt versions.
