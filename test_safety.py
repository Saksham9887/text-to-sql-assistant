import pytest

from text2sql.safety import UnsafeSQLError, validate_sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "select * from sales;",
        "SELECT * FROM sales;;",
        "WITH t AS (SELECT 1 AS x) SELECT x FROM t",
        "SELECT 'delete me' AS note",
        "SELECT * FROM sales -- DROP TABLE sales",
        "SELECT /* UPDATE */ 1",
        "SELECT updated_at FROM t",
        'SELECT "drop" FROM t',
    ],
)
def test_allows_read_only_queries(sql):
    assert validate_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE sales",
        "DELETE FROM sales",
        "UPDATE sales SET quantity = 1",
        "INSERT INTO regions VALUES (9, 'X')",
        "SELECT 1; DROP TABLE sales",
        "SELECT 'a--' ; DROP TABLE sales",
        "SELECT 1; SELECT 2",
        "PRAGMA table_info(sales)",
        "ATTACH DATABASE 'x.db' AS x",
        "CREATE TABLE t (a INT)",
        "SELECT * FROM [sales]",
        "SELECT 'unterminated",
        "",
        "   ",
        "-- just a comment",
    ],
)
def test_rejects_unsafe_queries(sql):
    with pytest.raises(UnsafeSQLError):
        validate_sql(sql)


def test_strips_comments_and_trailing_semicolon():
    cleaned = validate_sql("SELECT 1 /* note */ ; -- done")
    assert cleaned == "SELECT 1"


def test_rejects_overlong_query():
    with pytest.raises(UnsafeSQLError):
        validate_sql("SELECT " + "1," * 5000 + "1")
