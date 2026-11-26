"""Run the question bank against the agent and score each answer with deterministic checks."""

from __future__ import annotations

import json
import re
import statistics
import tomllib
import unicodedata
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .agent import Agent, Answer, write_trace
from .grounding import interpretations, numbers_in_text
from .report import percentile

QUESTIONS_FILE = Path(__file__).resolve().parents[2] / "evals" / "questions.toml"
REFUSAL = re.compile(
    r"can't|cannot|can not|unable|don't have|do not have|no data|not available|not in the data|"
    r"isn't available|not included|no (tengo|dispongo|hay)|no puedo|no puede|no están? disponibles?|"
    r"no se puede|no contiene|no incluye|(does not|doesn't) (include|contain|provide|have)|"
    r"not provided|no information|not tracked|no hay información|no se dispone|no disponemos",
    re.IGNORECASE,
)
ORDINAL = re.compile(r"\b(\d+)(?:st|nd|rd|th|º|ª|°)", re.IGNORECASE)


@dataclass
class Question:
    id: str
    category: str
    question: str
    names: list[str] = field(default_factory=list)
    ordered: bool = False
    numbers: list[float] = field(default_factory=list)
    forbid: list[str] = field(default_factory=list)
    refuse: bool = False
    expected_tool: str = ""
    truth_sql: str = ""
    truth: list = field(default_factory=list)


@dataclass
class Result:
    id: str
    category: str
    run: int
    passed: bool
    failures: list[str]
    tool_ok: bool | None
    tools: list[str]
    stopped_reason: str
    total_ms: float
    input_tokens: int
    output_tokens: int
    cost_usd: float
    tool_errors: int
    grounding_warnings: int
    answer: str


def load_questions(path: Path = QUESTIONS_FILE) -> list[Question]:
    return [Question(**q) for q in tomllib.loads(path.read_text())["question"]]


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def _has_number(answer: str, expected: float) -> bool:
    tol = 0.5 if float(expected).is_integer() else 0.006
    found = {v for tok in numbers_in_text(answer) for v in interpretations(tok)}
    found |= {float(n) for n in ORDINAL.findall(answer)}
    return any(abs(v - expected) <= tol for v in found)


def check(q: Question, ans: Answer) -> list[str]:
    """Return the failed checks (empty list = pass)."""
    text = ans.text or ""
    if ans.stopped_reason in ("llm_error", "max_steps", "empty"):
        return [ans.stopped_reason]
    if q.refuse:
        refused = ans.stopped_reason == "out_of_scope" or REFUSAL.search(text)
        return [] if refused else ["did not refuse"]
    failures = []
    if ans.stopped_reason == "out_of_scope":
        failures.append("refused an in-scope question")
    norm = _norm(text)
    positions = []
    for name in q.names:
        pos = norm.find(_norm(name))
        if pos < 0:
            failures.append(f"missing name: {name}")
        positions.append(pos)
    if q.ordered and all(p >= 0 for p in positions) and positions != sorted(positions):
        failures.append("names out of order")
    for n in q.numbers:
        if not _has_number(text, n):
            failures.append(f"missing number: {n}")
    for pattern in q.forbid:
        if re.search(pattern, norm, re.IGNORECASE):
            failures.append(f"forbidden claim: /{pattern}/")
    return failures


def _result(q: Question, ans: Answer, run_no: int) -> Result:
    tools = [_get(s, "detail").get("name") for s in ans.steps if _get(s, "kind") == "tool"]
    failures = check(q, ans)
    return Result(
        id=q.id,
        category=q.category,
        run=run_no,
        passed=not failures,
        failures=failures,
        tool_ok=(q.expected_tool in tools) if q.expected_tool else None,
        tools=tools,
        stopped_reason=ans.stopped_reason,
        total_ms=ans.total_ms,
        input_tokens=ans.input_tokens,
        output_tokens=ans.output_tokens,
        cost_usd=ans.cost_usd,
        tool_errors=sum(
            1 for s in ans.steps if _get(s, "kind") == "tool" and _get(s, "detail").get("error")
        ),
        grounding_warnings=len(ans.unsupported_numbers),
        answer=ans.text,
    )


def _get(step, key):
    return step[key] if isinstance(step, dict) else getattr(step, key)


def rescore(traces: list[dict], questions: list[Question]) -> list[Result]:
    """Score saved answers again without calling the model."""
    by_text = {q.question: q for q in questions}
    runs: dict[str, int] = defaultdict(int)
    results = []
    for t in traces:
        q = by_text.get(t["question"])
        if q is None:
            continue
        runs[q.id] += 1
        ans = Answer(**{k: v for k, v in t.items() if k not in ("trace_id", "ts")})
        results.append(_result(q, ans, runs[q.id]))
    return results


def run(
    agent: Agent,
    questions: list[Question],
    repeats: int = 1,
    trace_dir: Path = Path("traces"),
    on_result=None,
) -> list[Result]:
    results = []
    for r in range(repeats):
        for q in questions:
            ans = agent.ask(q.question)
            write_trace(ans, trace_dir)
            res = _result(q, ans, r + 1)
            results.append(res)
            if on_result:
                on_result(res)
    return results


def summarize(results: list[Result], profile: str, model: str, repeats: int) -> str:
    by_cat, by_q = defaultdict(list), defaultdict(list)
    for r in results:
        by_cat[r.category].append(r)
        by_q[r.id].append(r)
    model_runs = [r for r in results if r.stopped_reason != "out_of_scope"]
    secs = [r.total_ms / 1000 for r in model_runs]
    tool_checks = [r.tool_ok for r in results if r.tool_ok is not None]
    passed = sum(r.passed for r in results)
    tool_rate = sum(tool_checks) / max(len(tool_checks), 1)
    latency = f"{percentile(secs, 0.5):.0f} s / {percentile(secs, 0.95):.0f} s"
    tokens_in = statistics.mean([r.input_tokens for r in model_runs] or [0])
    tokens_out = statistics.mean([r.output_tokens for r in model_runs] or [0])
    cost = statistics.mean([r.cost_usd for r in results])
    with_tool_errors = sum(r.tool_errors > 0 for r in results)
    unsupported = sum(r.grounding_warnings > 0 for r in results)
    model_failures = sum(r.stopped_reason in ("llm_error", "max_steps", "empty") for r in results)

    lines = [
        f"# Eval results · {profile} ({model})",
        "",
        f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC · {len(by_q)} questions × {repeats} runs",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Success rate | **{passed / len(results):.0%}** ({passed}/{len(results)}) |",
        f"| Right tool chosen | {tool_rate:.0%} |",
        f"| Latency p50 / p95 (model runs) | {latency} |",
        f"| Tokens per question (in / out) | {tokens_in:.0f} / {tokens_out:.0f} |",
        f"| Cost per question | ${cost:.4f} |",
        f"| Answers with tool errors (self-corrected or not) | {with_tool_errors} |",
        f"| Answers with unsupported numbers | {unsupported} |",
        f"| Model failures (timeout, max steps) | {model_failures} |",
        "",
        "## By category",
        "",
        "| Category | Success | Runs |",
        "|---|---|---|",
    ]
    for cat, rs in sorted(by_cat.items()):
        lines.append(f"| {cat} | {sum(r.passed for r in rs) / len(rs):.0%} | {len(rs)} |")
    lines += [
        "",
        "## By question",
        "",
        "| Question | Success | Most common failure |",
        "|---|---|---|",
    ]
    for qid, rs in by_q.items():
        fails = [f for r in rs for f in r.failures]
        common = max(set(fails), key=fails.count) if fails else ""
        lines.append(f"| {qid} | {sum(r.passed for r in rs)}/{len(rs)} | {common} |")
    return "\n".join(lines) + "\n"


def save(results: list[Result], report: str, out_dir: Path, profile: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now(UTC):%Y%m%d-%H%M}-{profile}"
    (out_dir / f"{stem}.json").write_text(
        json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=1)
    )
    path = out_dir / f"{stem}.md"
    path.write_text(report)
    return path
