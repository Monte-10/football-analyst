"""Summary of every traced question: outcomes, latency, tokens, tools and errors."""

from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path


def load_traces(trace_dir: Path) -> list[dict]:
    return [json.loads(line) for p in sorted(trace_dir.glob("*.jsonl")) for line in p.open()]


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, round(p * (len(values) - 1)))] if values else 0.0


def trace_report(trace_dir: Path = Path("traces")) -> str:
    traces = load_traces(trace_dir)
    if not traces:
        return "No traces yet."
    model_runs = [t for t in traces if t["stopped_reason"] != "out_of_scope"]
    secs = [t["total_ms"] / 1000 for t in model_runs]
    tools = Counter(
        s["detail"].get("name") for t in traces for s in t["steps"] if s["kind"] == "tool"
    )
    tool_errors = sum(
        1 for t in traces for s in t["steps"] if s["kind"] == "tool" and s["detail"].get("error")
    )
    lines = [
        f"# Trace report · {len(traces)} questions",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Outcomes | {', '.join(f'{k}: {v}' for k, v in Counter(t['stopped_reason'] for t in traces).most_common())} |",
        f"| Latency p50 / p95 / max | {percentile(secs, 0.5):.0f} s / {percentile(secs, 0.95):.0f} s / {max(secs or [0]):.0f} s |",
        f"| Tokens per question (in / out) | {statistics.mean([t['input_tokens'] for t in model_runs] or [0]):.0f} / {statistics.mean([t['output_tokens'] for t in model_runs] or [0]):.0f} |",
        f"| Total cost | ${sum(t['cost_usd'] for t in traces):.4f} |",
        f"| Tool calls / failed | {sum(tools.values())} / {tool_errors} |",
        f"| Answers with unsupported numbers | {sum(bool(t.get('unsupported_numbers')) for t in traces)} |",
        f"| Models | {', '.join(f'{k}: {v}' for k, v in Counter(t['model'] for t in traces).most_common())} |",
        "",
        "## Tools used",
        "",
        *[f"- `{name}`: {n}" for name, n in tools.most_common()],
        "",
        "## Slowest questions",
        "",
        *[
            f"- {t['total_ms'] / 1000:.0f} s · {t['stopped_reason']} · {t['question']}"
            for t in sorted(model_runs, key=lambda t: -t["total_ms"])[:5]
        ],
    ]
    return "\n".join(lines) + "\n"
