"""Read-only DuckDB access for SQL written by an LLM (untrusted input)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import duckdb


class QueryRejected(ValueError):
    """The query broke a guardrail and was not run."""


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple]
    truncated: bool
    elapsed_ms: float
    sql: str = field(repr=False)

    def as_dict(self) -> dict:
        return {
            "columns": self.columns,
            "rows": [list(r) for r in self.rows],
            "row_count": len(self.rows),
            "truncated": self.truncated,
        }


def _plain(v):
    return float(v) if isinstance(v, Decimal) else v  # DECIMAL columns: JSON-friendly numbers


class ReadOnlyDB:
    def __init__(self, path: Path | str, max_rows: int = 50, timeout_s: float = 10.0):
        self.max_rows = max_rows
        self.timeout_s = timeout_s
        self._lock = threading.Lock()  # one DuckDB connection, shared by the web server's threads
        self.con = duckdb.connect(
            str(path),
            read_only=True,
            config={"enable_external_access": False, "lock_configuration": True},
        )

    def close(self) -> None:
        self.con.close()

    @staticmethod
    def validate(sql: str) -> str:
        sql = sql.strip().rstrip(";").strip()
        if not sql:
            raise QueryRejected("The query is empty.")
        try:
            statements = duckdb.extract_statements(sql)
        except duckdb.Error as exc:
            raise QueryRejected(f"Invalid SQL: {exc}") from exc
        if len(statements) != 1:
            raise QueryRejected("Only one SQL statement per call is allowed.")
        if statements[0].type != duckdb.StatementType.SELECT:
            raise QueryRejected("Only read queries (SELECT) are allowed.")
        return sql

    def query(
        self, sql: str, params: list | None = None, max_rows: int | None = None
    ) -> QueryResult:
        """Values from the model go in params, never in the SQL text."""
        sql = self.validate(sql)
        limit = max_rows or self.max_rows
        # One extra row tells us whether the result was cut.
        wrapped = f"SELECT * FROM ({sql}) AS q LIMIT {int(limit) + 1}"
        with self._lock:
            timer = threading.Timer(self.timeout_s, self.con.interrupt)
            start = time.perf_counter()
            timer.start()
            try:
                cur = self.con.execute(wrapped, params or [])
                rows = [tuple(_plain(v) for v in r) for r in cur.fetchall()]
                columns = [d[0] for d in cur.description]
            except duckdb.InterruptException as exc:
                raise QueryRejected(
                    f"The query took more than {self.timeout_s:.0f} s and was cancelled."
                ) from exc
            finally:
                timer.cancel()
        elapsed_ms = (time.perf_counter() - start) * 1000
        truncated = len(rows) > limit
        return QueryResult(columns, rows[:limit], truncated, elapsed_ms, sql)

    def table_list(self) -> str:
        """One line per table: the only schema the prompt always carries."""
        rows = self.con.execute(
            "SELECT table_name, comment FROM duckdb_tables() WHERE schema_name='main' "
            "ORDER BY table_name"
        ).fetchall()
        return "\n".join(f"- {t}: {c or ''}".rstrip(": ") for t, c in rows)

    def schema_description(self, only: list[str] | None = None) -> str:
        tables = self.con.execute(
            "SELECT table_name, comment FROM duckdb_tables() WHERE schema_name='main' "
            "ORDER BY table_name"
        ).fetchall()
        if only:
            tables = [t for t in tables if t[0] in set(only)]
        lines = []
        for table, comment in tables:
            lines.append(f"TABLE {table} -- {comment or ''}".rstrip(" -"))
            cols = self.con.execute(
                "SELECT column_name, data_type, comment FROM duckdb_columns() "
                "WHERE schema_name='main' AND table_name=? ORDER BY column_index",
                [table],
            ).fetchall()
            for name, dtype, ccomment in cols:
                suffix = f"  -- {ccomment}" if ccomment else ""
                lines.append(f"  {name} {dtype}{suffix}")
        return "\n".join(lines)
