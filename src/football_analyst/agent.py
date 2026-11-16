"""El agente: un bucle modelo -> herramienta -> modelo, con trazas de cada paso."""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # sin ventana: solo guarda PNG
import matplotlib.pyplot as plt

from .db import QueryRejected, ReadOnlyDB
from .llm import LLM

MAX_STEPS = 6

SYSTEM_PROMPT = """Eres un analista de datos de fútbol. Respondes en español, de forma breve y \
objetiva, usando SOLO datos que hayas consultado con las herramientas.

Datos disponibles: StatsBomb Open Data, {competitions}. No hay datos de otras temporadas.

Reglas:
- Antes de responder, consulta los datos con run_sql (SQL de DuckDB, solo SELECT). Nunca respondas
  de memoria.
- Usa primero las tablas de MÉTRICAS, que ya están calculadas y probadas:
  - jugadores en la temporada (rankings, comparaciones): player_season
  - forma ("en mejor forma", "racha", "últimos partidos"): player_form; para la forma al final de
    la temporada filtra is_latest AND matchweek >= 37 y un mínimo de last5_minutes (p. ej. 300)
  - parejas ("qué pareja funciona mejor", "cuando coinciden"): pair_on_pitch, filtrando por
    player_a_position/player_b_position y minutes_together >= 450; para defensas ordena por
    xg_against_per90 (menos es mejor) y menciona también goals_against y los minutos juntos
  - quién pasa a quién: pass_pairs; equipos y clasificación: team_season, team_matches
- Si tienes que calcular algo a mano, agrega cada tabla por separado ANTES de unirlas (unir tiros
  con apariciones fila a fila multiplica los minutos).
- Si una muestra es pequeña (pocos minutos o partidos), avísalo en la respuesta.
- Para buscar jugadores usa player_name con ILIKE (p. ej. ILIKE '%messi%').
- Nombres de equipo válidos: {teams}.
- "Por 90 minutos" = total * 90 / minutos jugados (player_appearances.minutes). Para rankings por
  90 exige un mínimo de minutos (p. ej. 900) y dilo en la respuesta.
- Los goles en propia puerta no están en shots.
- Si la pregunta no se puede responder con estos datos, dilo claramente.
- Si el resultado es un ranking o una comparación, llama a make_chart con la misma consulta.
- Usa la métrica que pide la pregunta (si pide xG, xg_per90; si pide xG sin penaltis,
  non_penalty_xg_per90). En la respuesta di siempre el nombre exacto de la métrica y el filtro.
- En la respuesta final incluye la cifra clave y menciona que la fuente es StatsBomb. Sin emojis.

Esquema:
{schema}
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_sql",
            "description": "Ejecuta UNA consulta SELECT de DuckDB sobre los datos de fútbol y "
            "devuelve columnas y filas (máximo 50 filas).",
            "parameters": {
                "type": "object",
                "properties": {"sql": {"type": "string", "description": "Consulta SELECT."}},
                "required": ["sql"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "make_chart",
            "description": "Dibuja un gráfico de barras a partir de una consulta SELECT. Los datos "
            "salen de la consulta, no los escribas a mano.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {"type": "string", "description": "Consulta SELECT con los datos."},
                    "x": {"type": "string", "description": "Columna de etiquetas (p. ej. nombre)."},
                    "y": {"type": "string", "description": "Columna numérica a dibujar."},
                    "title": {"type": "string", "description": "Título del gráfico."},
                },
                "required": ["sql", "x", "y", "title"],
            },
        },
    },
]


@dataclass
class Step:
    kind: str  # "llm" | "tool"
    latency_ms: float
    detail: dict = field(default_factory=dict)


@dataclass
class Answer:
    question: str
    text: str
    profile: str
    model: str
    steps: list[Step] = field(default_factory=list)
    queries: list[dict] = field(default_factory=list)  # SQL ejecutado y su resultado
    charts: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    total_ms: float = 0.0
    stopped_reason: str = "answered"


class Agent:
    def __init__(self, llm: LLM, db: ReadOnlyDB, out_dir: Path = Path("outputs")):
        self.llm = llm
        self.db = db
        self.out_dir = out_dir
        teams = [
            r[0]
            for r in db.con.execute("SELECT DISTINCT home_team FROM matches ORDER BY 1").fetchall()
        ]
        comps = [
            f"{c} {s}"
            for c, s in db.con.execute(
                "SELECT DISTINCT competition, season FROM matches"
            ).fetchall()
        ]
        self.system_prompt = SYSTEM_PROMPT.format(
            competitions=", ".join(comps),
            teams=", ".join(teams),
            schema=db.schema_description(),
        )

    # ------------------------------------------------------------------ herramientas
    def _run_sql(self, args: dict, answer: Answer) -> dict:
        res = self.db.query(args.get("sql", ""))
        answer.queries.append({"sql": res.sql, **res.as_dict()})
        out = res.as_dict()
        if res.truncated:
            out["note"] = "Resultado recortado a 50 filas: agrega o filtra más."
        return out

    def _make_chart(self, args: dict, answer: Answer) -> dict:
        res = self.db.query(args.get("sql", ""))
        x, y = args.get("x"), args.get("y")
        if x not in res.columns or y not in res.columns:
            raise QueryRejected(f"Las columnas x/y deben estar en el resultado: {res.columns}")
        xi, yi = res.columns.index(x), res.columns.index(y)
        labels = [str(r[xi]) for r in res.rows][:20]
        values = [float(r[yi] or 0) for r in res.rows][:20]
        fig, ax = plt.subplots(figsize=(8, max(3, 0.4 * len(labels))))
        ax.barh(labels[::-1], values[::-1], color="#3b6ea8")
        ax.set_title(args.get("title", ""))
        ax.set_xlabel(y)
        fig.text(0.99, 0.01, "Datos: StatsBomb Open Data", ha="right", fontsize=7, color="gray")
        fig.tight_layout()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", args.get("title", "grafico").lower()).strip("-")[:50]
        path = self.out_dir / f"{slug or 'grafico'}.png"
        fig.savefig(path, dpi=120)
        plt.close(fig)
        answer.charts.append(str(path))
        return {"chart_path": str(path), "bars": len(labels)}

    def _call_tool(self, name: str, args: dict, answer: Answer) -> dict:
        if "_invalid_json" in args:
            return {"error": "Los argumentos no eran JSON válido. Vuelve a intentarlo."}
        handlers = {"run_sql": self._run_sql, "make_chart": self._make_chart}
        if name not in handlers:
            return {"error": f"La herramienta '{name}' no existe."}
        try:
            return handlers[name](args, answer)
        except QueryRejected as exc:  # el error vuelve al modelo para que se corrija
            return {"error": str(exc)}
        except Exception as exc:  # noqa: BLE001 -- cualquier fallo vuelve al modelo como texto
            return {"error": f"{type(exc).__name__}: {exc}"}

    # ------------------------------------------------------------------ bucle
    def ask(self, question: str) -> Answer:
        p = self.llm.profile
        answer = Answer(question=question, text="", profile=p.name, model=p.model)
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": question},
        ]
        start = time.perf_counter()
        for _ in range(MAX_STEPS):
            reply = self.llm.chat(messages, TOOLS)
            answer.input_tokens += reply.input_tokens
            answer.output_tokens += reply.output_tokens
            answer.steps.append(
                Step(
                    "llm",
                    reply.latency_ms,
                    {
                        "tool_calls": [c.name for c in reply.tool_calls],
                        "input_tokens": reply.input_tokens,
                        "output_tokens": reply.output_tokens,
                    },
                )
            )
            messages.append(reply.raw_message)
            if not reply.tool_calls:
                answer.text = strip_thinking(reply.content)
                break
            for call in reply.tool_calls:
                t0 = time.perf_counter()
                result = self._call_tool(call.name, call.arguments, answer)
                answer.steps.append(
                    Step(
                        "tool",
                        (time.perf_counter() - t0) * 1000,
                        {
                            "name": call.name,
                            "args": call.arguments,
                            "error": result.get("error"),
                        },
                    )
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": json.dumps(result, ensure_ascii=False, default=str),
                    }
                )
        else:
            answer.stopped_reason = "max_steps"
            answer.text = "No he llegado a una respuesta en el número máximo de pasos."
        answer.total_ms = (time.perf_counter() - start) * 1000
        answer.cost_usd = self.llm.cost_usd(answer.input_tokens, answer.output_tokens)
        return answer


def strip_thinking(text: str) -> str:
    """Algunos modelos (qwen3) devuelven su razonamiento entre <think>...</think>."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def write_trace(answer: Answer, trace_dir: Path = Path("traces")) -> Path:
    """Una línea JSON por pregunta: base para medir latencia, coste y errores (fase 3)."""
    trace_dir.mkdir(parents=True, exist_ok=True)
    path = trace_dir / f"{datetime.now(UTC):%Y-%m-%d}.jsonl"
    record = {"trace_id": uuid.uuid4().hex, "ts": datetime.now(UTC).isoformat(), **asdict(answer)}
    with path.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return path
