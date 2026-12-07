"""Build a compact, LLM-friendly description of a SQLite schema."""
from __future__ import annotations

import sqlite3


def _q(name: str) -> str:
    """Quote an SQL identifier."""
    return '"' + name.replace('"', '""') + '"'


def get_schema_text(conn: sqlite3.Connection, max_sample_values: int = 8) -> str:
    """Describe every table: columns, types, keys, and low-cardinality values.

    Listing the possible values of small text columns (for example a
    ``segment`` column) helps the model write correct WHERE clauses.
    """
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    lines: list[str] = []
    for table in tables:
        columns = conn.execute(f"PRAGMA table_info({_q(table)})").fetchall()
        fks = {
            row[3]: (row[2], row[4])
            for row in conn.execute(f"PRAGMA foreign_key_list({_q(table)})")
        }
        lines.append(f"TABLE {table}")
        for _cid, name, ctype, _notnull, _default, pk in columns:
            parts = [f"  - {name} {ctype or ''}".rstrip()]
            if pk:
                parts.append("PRIMARY KEY")
            if name in fks:
                ref_table, ref_col = fks[name]
                parts.append(f"FOREIGN KEY -> {ref_table}.{ref_col or 'id'}")
            if (ctype or "").upper().startswith(("TEXT", "VARCHAR", "CHAR")):
                values = [
                    row[0]
                    for row in conn.execute(
                        f"SELECT DISTINCT {_q(name)} FROM {_q(table)} "
                        f"WHERE {_q(name)} IS NOT NULL LIMIT {max_sample_values + 1}"
                    )
                ]
                if 0 < len(values) <= max_sample_values:
                    parts.append("possible values: " + ", ".join(repr(v) for v in values))
            lines.append(" | ".join(parts))
        lines.append("")
    return "\n".join(lines).strip()
