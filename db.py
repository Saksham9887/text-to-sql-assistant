"""Database helpers."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def connect_readonly(path: str | Path) -> sqlite3.Connection:
    """Open a SQLite database in read-only mode.

    Read-only at the connection level is the last line of defence: even if a
    generated query got past the validator, SQLite itself would refuse to
    write.
    """
    path = Path(path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Database not found: {path}")
    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only = ON")
    return conn
