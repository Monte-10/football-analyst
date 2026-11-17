"""Read-only DuckDB access for the agent.

The SQL is written by a language model, so it is treated as untrusted input.
The protections are layered; if one fails, the next one stops it:
  1. The database is opened read-only (DuckDB rejects any write).
  2. External access disabled and configuration locked: the SQL cannot read files from disk or
     URLs (read_csv('/etc/passwd'), httpfs...) nor turn that back on with SET.
  3. Only ONE statement is accepted and it must be a SELECT (WITH ... SELECT included).
  4. Row limit: the result is cut and the model is told it was cut.
  5. Time limit: a query that takes too long is interrupted.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import duckdb


class QueryRejected(ValueError):
    """The query did not pass the guardrails (it was not run)."""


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


class ReadOnlyDB:
    def __init__(self, path: Path | str, max_rows: int = 50, timeout_s: float = 10.0):
        self.max_rows = max_rows
        self.timeout_s = timeout_s
        self.con = duckdb.connect(
            str(path),
            read_only=True,
            config={"enable_external_access": False, "lock_configuration": True},
        )

    def close(self) -> None:
        self.con.close()

    @staticmethod
    def validate(sql: str) -> str:
        """Return the cleaned SQL or raise QueryRejected."""
        sql = sql.strip().rstrip(";").strip()
        if not sql:
            raise QueryRejected("The query is empty.")
        try:
            statements = duckdb.extract_statements(sql)
        except duckdb.Error as exc:  # syntax error: sent back to the model so it can fix it
            raise QueryRejected(f"Invalid SQL: {exc}") from exc
        if len(statements) != 1:
            raise QueryRejected("Only one SQL statement per call is allowed.")
        if statements[0].type != duckdb.StatementType.SELECT:
            raise QueryRejected("Only read queries (SELECT) are allowed.")
        return sql

    def query(
        self, sql: str, params: list | None = None, max_rows: int | None = None
    ) -> QueryResult:
        """Run a SELECT. Values that come from the model go in `params` (? placeholders), never
        pasted into the SQL text: that way they cannot inject code.

        max_rows: defaults to the agent's limit (50). Only the tools' internal lookups (e.g. the
        player list used to resolve a name) ask for more."""
        sql = self.validate(sql)
        limit = max_rows or self.max_rows
        # Ask for one row more than the limit to know whether there were more results.
        wrapped = f"SELECT * FROM ({sql}) AS q LIMIT {int(limit) + 1}"
        timer = threading.Timer(self.timeout_s, self.con.interrupt)
        start = time.perf_counter()
        timer.start()
        try:
            cur = self.con.execute(wrapped, params or [])
            rows = cur.fetchall()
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
        """One line per table with its comment: what always goes into the prompt."""
        rows = self.con.execute(
            "SELECT table_name, comment FROM duckdb_tables() WHERE schema_name='main' "
            "ORDER BY table_name"
        ).fetchall()
        return "\n".join(f"- {t}: {c or ''}".rstrip(": ") for t, c in rows)

    def schema_description(self, only: list[str] | None = None) -> str:
        """Schema as text (tables, columns, types and comments). `only` filters tables."""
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
