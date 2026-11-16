"""Los guardarraíles de la herramienta SQL. No necesitan modelo ni datos reales."""

import duckdb
import pytest

from football_analyst.db import QueryRejected, ReadOnlyDB


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute("CREATE TABLE t AS SELECT range AS n FROM range(200)")
        con.execute("COMMENT ON TABLE t IS 'tabla de prueba'")
    ro = ReadOnlyDB(path, max_rows=50, timeout_s=1)
    yield ro
    ro.close()


def test_select_works(db):
    res = db.query("SELECT count(*) AS c FROM t")
    assert res.columns == ["c"] and res.rows == [(200,)] and not res.truncated


def test_with_select_is_allowed(db):
    assert db.query("WITH x AS (SELECT n FROM t) SELECT max(n) FROM x").rows == [(199,)]


def test_rows_are_capped_and_flagged(db):
    res = db.query("SELECT n FROM t")
    assert len(res.rows) == 50 and res.truncated


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM t",
        "DROP TABLE t",
        "INSERT INTO t VALUES (1)",
        "CREATE TABLE x AS SELECT 1",
        "SET enable_external_access = true",
        "ATTACH 'other.duckdb'",
        "COPY t TO 'out.csv'",
    ],
)
def test_non_select_is_rejected(db, sql):
    with pytest.raises(QueryRejected):
        db.query(sql)


def test_multiple_statements_rejected(db):
    with pytest.raises(QueryRejected, match="una sentencia"):
        db.query("SELECT 1; DROP TABLE t")


def test_reading_files_is_blocked(db):
    with pytest.raises(duckdb.PermissionException):
        db.query("SELECT * FROM read_csv('/etc/hosts')")


def test_slow_query_is_cancelled(db):
    with pytest.raises(QueryRejected, match="se canceló"):
        db.query(
            "SELECT count(*) FROM range(100000) a, range(100000) b WHERE a.range + b.range = 7"
        )


def test_database_is_read_only_even_if_validation_is_bypassed(db):
    # Defensa en profundidad: aunque alguien se saltase validate(), DuckDB no deja escribir.
    with pytest.raises(duckdb.Error):
        db.con.execute("DELETE FROM t")


def test_schema_description_includes_comments(db):
    assert "TABLE t -- tabla de prueba" in db.schema_description()


def test_table_list_and_filtered_schema(db):
    assert db.table_list() == "- t: tabla de prueba"
    assert db.schema_description(only=["no_existe"]) == ""
