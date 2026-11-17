"""The agent: a model -> tool -> model loop, with guardrails and traces.

How a question is handled:
  1. Scope (scope.py): if it asks about data we do not have, answer without calling the model.
  2. Loop: the model picks tools (tools.py) until it answers, up to a maximum number of steps.
  3. Grounding (grounding.py): every number in the answer must come from the tool results. If
     not, the model gets ONE chance to fix it; if numbers are still unsupported, the answer is
     flagged.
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

SYSTEM_PROMPT = """You are a football data analyst. Answer briefly and objectively, in the same \
language as the question, using ONLY figures returned by the tools.

Data: StatsBomb Open Data, {competitions}. There are no other seasons or competitions.

How to work:
- Use the specific tool that fits: rank_players (rankings), player_form (form),
  pair_chemistry (pairs that work well together), compare_players (compare players),
  pass_network (who passes to whom), team_table (league table). Use run_sql only if none fits
  (call describe_tables first to see the columns).
- If a tool returns an error, fix the arguments and call it again (for example, with the full
  name of one of the candidates it suggests).
- Answer structure: FIRST answer the question (if there is a "summary", its first item: e.g.
  best_pair is the pair that works best) with its figure; THEN the context and the WARNINGS from
  "notes" (small sample, metric used, comparison with the most common option).
- Quote figures as returned (you may round to 2 decimals). Do not compute new figures.
- State the metric and the season (La Liga 2015/16). If the data cannot answer it, say so.
- No emojis. Charts are generated automatically: do not describe them.

Valid teams: {teams}.

Tables (for run_sql; get their columns with describe_tables before writing SQL):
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
    queries: list[dict] = field(default_factory=list)  # SQL that ran, with its result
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

        # 1. Scope: no model call, no cost.
        reason = check_scope(question)
        if reason:
            answer.text = f"I can't answer that with the data I have. {reason}"
            answer.stopped_reason = "out_of_scope"
            answer.total_ms = (time.perf_counter() - start) * 1000
            return answer

        ctx = ToolContext(self.db, self.out_dir)
        evidence: list = [question]  # the answer's numbers may only come from here
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": question},
        ]
        grounding_retry_used = False

        # 2. Model -> tools loop.
        for _ in range(MAX_STEPS):
            t0 = time.perf_counter()
            try:
                reply = self.llm.chat(messages, self.tool_schemas)
            except LLMError as exc:
                # A model failure is just another outcome: a clear answer and a saved trace.
                answer.steps.append(
                    Step("llm", (time.perf_counter() - t0) * 1000, {"error": str(exc)})
                )
                answer.stopped_reason = "llm_error"
                answer.text = f"I could not finish the answer: {exc}"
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
                    f"Context almost full: {reply.input_tokens} of {window} tokens. "
                    "The model may have lost part of the conversation."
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

            # 3. Final answer: is every number backed by the data?
            text = strip_thinking(reply.content)
            missing = unsupported_numbers(text, evidence)
            answer.steps.append(Step("grounding", 0, {"unsupported": missing}))
            if missing and not grounding_retry_used:
                grounding_retry_used = True
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Automatic check: these numbers in your answer do not appear in the "
                            f"tool results: {', '.join(missing)}. Rewrite the answer using only "
                            "figures from the results (or query what is missing)."
                        ),
                    }
                )
                continue
            answer.text = text
            if missing:
                answer.unsupported_numbers = missing
                answer.warnings.append(
                    f"Numbers not backed by the data: {', '.join(missing)}. Check them."
                )
            break
        else:
            answer.stopped_reason = "max_steps"
            answer.text = "I did not reach an answer within the maximum number of steps."

        answer.queries = ctx.queries
        answer.charts = ctx.charts
        answer.total_ms = (time.perf_counter() - start) * 1000
        answer.cost_usd = self.llm.cost_usd(answer.input_tokens, answer.output_tokens)
        return answer


def strip_thinking(text: str) -> str:
    """Some models (qwen3) return their reasoning inside <think>...</think>."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def write_trace(answer: Answer, trace_dir: Path = Path("traces")) -> Path:
    """One JSON line per question: the basis for measuring latency, cost and errors (phase 3)."""
    trace_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    path = trace_dir / f"{now:%Y-%m-%d}.jsonl"
    record = {"trace_id": uuid.uuid4().hex, "ts": now.isoformat(), **asdict(answer)}
    with path.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return path
