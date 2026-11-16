"""El agente: un bucle modelo -> herramienta -> modelo, con guardarraíles y trazas.

Orden de una pregunta:
  1. Alcance (scope.py): si pregunta por datos que no tenemos, se responde sin llamar al modelo.
  2. Bucle: el modelo elige herramientas (tools.py) hasta responder, con un máximo de pasos.
  3. Respaldo (grounding.py): cada cifra de la respuesta debe salir de los resultados. Si no,
     se le pide UNA corrección; si sigue sin respaldo, la respuesta se marca.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .db import ReadOnlyDB
from .grounding import unsupported_numbers
from .llm import LLM, LLMError
from .scope import check_scope
from .tools import TOOLS, ToolContext, call_tool

MAX_STEPS = 8

SYSTEM_PROMPT = """Eres un analista de datos de fútbol. Respondes en español, de forma breve y \
objetiva, usando SOLO cifras que devuelvan las herramientas.

Datos: StatsBomb Open Data, {competitions}. No hay otras temporadas ni competiciones.

Cómo trabajar:
- Usa la herramienta específica que encaje: rank_players (rankings), player_form (forma),
  pair_chemistry (parejas que funcionan juntas), compare_players (comparar jugadores),
  pass_network (quién pasa a quién), team_table (clasificación). run_sql solo si ninguna sirve
  (antes, describe_tables para ver las columnas).
- Si una herramienta devuelve un error, corrige los argumentos y vuelve a llamarla (por ejemplo,
  con el nombre completo de uno de los candidatos que te propone).
- Estructura de la respuesta: PRIMERO responde a la pregunta (si hay "summary", su primer
  elemento: p. ej. best_pair es la pareja que funciona mejor) con su cifra; DESPUÉS el contexto
  y los AVISOS de "notes" (muestra pequeña, métrica usada, comparación con lo más habitual).
- Cita las cifras como vienen (puedes redondear a 2 decimales). No calcules cifras nuevas.
- Di la métrica y la temporada (La Liga 2015/16). Si no se puede responder con estos datos, dilo.
- Sin emojis. Los gráficos se generan solos: no los describas.

Equipos válidos: {teams}.

Tablas (para run_sql; pide sus columnas con describe_tables antes de escribir SQL):
{tables}
"""


@dataclass
class Step:
    kind: str  # "llm" | "tool" | "grounding"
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
    warnings: list[str] = field(default_factory=list)
    unsupported_numbers: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    total_ms: float = 0.0
    stopped_reason: str = "answered"  # answered | out_of_scope | max_steps | llm_error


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
            tables=db.table_list(),
        )
        self.tool_schemas = [t.schema() for t in TOOLS]

    def ask(self, question: str) -> Answer:
        p = self.llm.profile
        answer = Answer(question=question, text="", profile=p.name, model=p.model)
        start = time.perf_counter()

        # 1. Alcance: sin modelo, sin coste.
        reason = check_scope(question)
        if reason:
            answer.text = f"No puedo responder a eso con los datos que tengo. {reason}"
            answer.stopped_reason = "out_of_scope"
            answer.total_ms = (time.perf_counter() - start) * 1000
            return answer

        ctx = ToolContext(self.db, self.out_dir)
        evidence: list = [question]  # de aquí pueden salir las cifras de la respuesta
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": question},
        ]
        grounding_retry_used = False

        # 2. Bucle modelo -> herramientas.
        for _ in range(MAX_STEPS):
            t0 = time.perf_counter()
            try:
                reply = self.llm.chat(messages, self.tool_schemas)
            except LLMError as exc:
                # Un fallo del modelo es un resultado más: respuesta clara y traza guardada.
                answer.steps.append(
                    Step("llm", (time.perf_counter() - t0) * 1000, {"error": str(exc)})
                )
                answer.stopped_reason = "llm_error"
                answer.text = f"No he podido completar la respuesta: {exc}"
                answer.warnings.append(str(exc))
                break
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
            window = getattr(p, "context_window", 0)
            if window and reply.input_tokens >= 0.9 * window:
                answer.warnings.append(
                    f"Contexto casi lleno: {reply.input_tokens} de {window} tokens. "
                    "El modelo puede haber perdido parte de la conversación."
                )
            messages.append(reply.raw_message)

            if reply.tool_calls:
                for call in reply.tool_calls:
                    t0 = time.perf_counter()
                    result = call_tool(ctx, call.name, call.arguments)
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
                    evidence += [call.arguments, result]
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.id,
                            "content": json.dumps(result, ensure_ascii=False, default=str),
                        }
                    )
                continue

            # 3. Respuesta final: ¿cada cifra está respaldada por los datos?
            text = strip_thinking(reply.content)
            missing = unsupported_numbers(text, evidence)
            answer.steps.append(Step("grounding", 0, {"unsupported": missing}))
            if missing and not grounding_retry_used:
                grounding_retry_used = True
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Revisión automática: estas cifras de tu respuesta no aparecen en los "
                            f"resultados de las herramientas: {', '.join(missing)}. Reescribe la "
                            "respuesta usando solo cifras de los resultados (o consulta lo que falte)."
                        ),
                    }
                )
                continue
            answer.text = text
            if missing:
                answer.unsupported_numbers = missing
                answer.warnings.append(
                    f"Cifras sin respaldo en los datos: {', '.join(missing)}. Revísalas."
                )
            break
        else:
            answer.stopped_reason = "max_steps"
            answer.text = "No he llegado a una respuesta en el número máximo de pasos."

        answer.queries = ctx.queries
        answer.charts = ctx.charts
        answer.total_ms = (time.perf_counter() - start) * 1000
        answer.cost_usd = self.llm.cost_usd(answer.input_tokens, answer.output_tokens)
        return answer


def strip_thinking(text: str) -> str:
    """Algunos modelos (qwen3) devuelven su razonamiento entre <think>...</think>."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def write_trace(answer: Answer, trace_dir: Path = Path("traces")) -> Path:
    """Una línea JSON por pregunta: base para medir latencia, coste y errores (fase 3)."""
    trace_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    path = trace_dir / f"{now:%Y-%m-%d}.jsonl"
    record = {"trace_id": uuid.uuid4().hex, "ts": now.isoformat(), **asdict(answer)}
    with path.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return path
