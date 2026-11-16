"""Línea de comandos.

football-analyst ingest                    # descarga y carga La Liga 2015/16
football-analyst ask "¿Quién ...?"         # pregunta al agente (modelo local por defecto)
football-analyst ask --profile deepseek "..."
football-analyst sql "SELECT ..."          # la misma herramienta SQL que usa el agente
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

DB_PATH = Path(os.environ.get("FA_DB", "data/football.duckdb"))
RAW_DIR = Path("data/raw")


def cmd_ingest(args: argparse.Namespace) -> None:
    from .ingest import statsbomb

    statsbomb.download(args.competition, args.season, RAW_DIR)
    statsbomb.load(DB_PATH, RAW_DIR, args.competition, args.season)


def cmd_sql(args: argparse.Namespace) -> None:
    from .db import ReadOnlyDB

    db = ReadOnlyDB(DB_PATH)
    res = db.query(args.query)
    print(" | ".join(res.columns))
    for row in res.rows:
        print(" | ".join(str(v) for v in row))
    print(
        f"({len(res.rows)} filas{', recortado' if res.truncated else ''}, {res.elapsed_ms:.0f} ms)"
    )


def cmd_ask(args: argparse.Namespace) -> None:
    from .agent import Agent, write_trace
    from .db import ReadOnlyDB
    from .llm import LLM, load_profile

    agent = Agent(LLM(load_profile(args.profile)), ReadOnlyDB(DB_PATH))
    ans = agent.ask(args.question)
    print(ans.text)
    print()
    for i, q in enumerate(ans.queries, 1):
        print(f"--- SQL {i} ({q['row_count']} filas)\n{q['sql']}")
    for c in ans.charts:
        print(f"--- Gráfico: {c}")
    for w in ans.warnings:
        print(f"--- AVISO: {w}")
    tools = [s.detail.get("name") for s in ans.steps if s.kind == "tool"]
    errors = [s.detail["error"] for s in ans.steps if s.kind == "tool" and s.detail.get("error")]
    print(
        f"--- {ans.model} | {ans.total_ms / 1000:.1f} s | herramientas: {tools} | "
        f"tokens {ans.input_tokens}+{ans.output_tokens} | ${ans.cost_usd:.4f} | "
        f"errores corregidos: {len(errors)} | {ans.stopped_reason}"
    )
    print(f"--- Traza: {write_trace(ans)}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="football-analyst")
    sub = parser.add_subparsers(required=True)

    p = sub.add_parser("ingest", help="Descarga StatsBomb y carga DuckDB")
    p.add_argument("--competition", type=int, default=11, help="11 = La Liga")
    p.add_argument("--season", type=int, default=27, help="27 = 2015/16")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("ask", help="Pregunta al agente")
    p.add_argument("question")
    p.add_argument("--profile", help="Perfil de models.toml (por defecto: local)")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("sql", help="Ejecuta una consulta con los guardarraíles del agente")
    p.add_argument("query")
    p.set_defaults(func=cmd_sql)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
