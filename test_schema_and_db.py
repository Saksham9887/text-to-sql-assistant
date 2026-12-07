import sqlite3

import pytest

from text2sql.schema import get_schema_text


def test_schema_lists_tables_keys_and_values(conn):
    schema = get_schema_text(conn)
    for table in ("regions", "stores", "customers", "products", "sales"):
        assert f"TABLE {table}" in schema
    assert "FOREIGN KEY -> regions.region_id" in schema
    assert "'VIP'" in schema and "'Regular'" in schema  # low-cardinality values
    assert "possible values" not in schema.split("TABLE sales")[1].split("sale_date")[1].split("\n")[0]


def test_connection_is_read_only(conn):
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("DELETE FROM sales")
