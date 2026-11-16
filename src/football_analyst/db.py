"""Acceso a DuckDB de solo lectura para el agente.

El SQL lo escribe un modelo de lenguaje, así que se trata como entrada no fiable.
Las protecciones van en capas; si una falla, la siguiente frena:
  1. La base de datos se abre en modo solo lectura (DuckDB rechaza cualquier escritura).
  2. Acceso externo desactivado y configuración bloqueada: el SQL no puede leer ficheros del
     disco ni URLs (read_csv('/etc/passwd'), httpfs...) ni volver a activarlo con SET.
  3. Solo se acepta UNA sentencia y tiene que ser SELECT (incluye WITH ... SELECT).
  4. Límite de filas: el resultado se recorta y se avisa al modelo de que está recortado.
  5. Tiempo máximo: una consulta que tarda demasiado se interrumpe.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import duckdb


class QueryRejected(ValueError):
    """La consulta no ha pasado los guardarraíles (no se ha ejecutado)."""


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
        """Devuelve el SQL limpio o lanza QueryRejected."""
        sql = sql.strip().rstrip(";").strip()
        if not sql:
            raise QueryRejected("La consulta está vacía.")
        try:
            statements = duckdb.extract_statements(sql)
        except duckdb.Error as exc:  # error de sintaxis: se le devuelve al modelo para que corrija
            raise QueryRejected(f"SQL no válido: {exc}") from exc
        if len(statements) != 1:
            raise QueryRejected("Solo se permite una sentencia SQL por llamada.")
        if statements[0].type != duckdb.StatementType.SELECT:
            raise QueryRejected("Solo se permiten consultas de lectura (SELECT).")
        return sql

    def query(
        self, sql: str, params: list | None = None, max_rows: int | None = None
    ) -> QueryResult:
        """Ejecuta un SELECT. Los valores que vienen del modelo van en `params` (marcadores ?),
        nunca pegados en el texto del SQL: así no pueden inyectar código.

        max_rows: por defecto el límite del agente (50). Solo las búsquedas internas de las
        herramientas (p. ej. la lista de jugadores para resolver un nombre) piden más."""
        sql = self.validate(sql)
        limit = max_rows or self.max_rows
        # Pedimos una fila más del límite para saber si había más resultados.
        wrapped = f"SELECT * FROM ({sql}) AS q LIMIT {int(limit) + 1}"
        timer = threading.Timer(self.timeout_s, self.con.interrupt)
        start = time.perf_counter()
        timer.start()
        try:
            cur = self.con.execute(wrapped, params or [])
            rows = cur.fetchall()
            columns = [d[0] for d in cur.description]
        except duckdb.InterruptException as exc:
            raise QueryRejected(f"La consulta superó {self.timeout_s:.0f} s y se canceló.") from exc
        finally:
            timer.cancel()
        elapsed_ms = (time.perf_counter() - start) * 1000
        truncated = len(rows) > limit
        return QueryResult(columns, rows[:limit], truncated, elapsed_ms, sql)

    def table_list(self) -> str:
        """Una línea por tabla con su comentario: lo que va siempre en el prompt."""
        rows = self.con.execute(
            "SELECT table_name, comment FROM duckdb_tables() WHERE schema_name='main' "
            "ORDER BY table_name"
        ).fetchall()
        return "\n".join(f"- {t}: {c or ''}".rstrip(": ") for t, c in rows)

    def schema_description(self, only: list[str] | None = None) -> str:
        """Esquema en texto (tablas, columnas, tipos y comentarios). `only` filtra tablas."""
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
