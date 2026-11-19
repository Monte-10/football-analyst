from __future__ import annotations

import argparse
import os
from pathlib import Path

DB_PATH = Path(os.environ.get("FA_DB", "data/football.duckdb"))
RAW_DIR = Path("data/raw")
AGENT_RESULTS = Path("evals/results/agent")
JUDGE_RESULTS = Path("evals/results/judge")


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
        f"({len(res.rows)} rows{', truncated' if res.truncated else ''}, {res.elapsed_ms:.0f} ms)"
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
        print(f"--- SQL {i} ({q['row_count']} rows)\n{q['sql']}")
    for c in ans.charts:
        print(f"--- Chart: {c}")
    for w in ans.warnings:
        print(f"--- WARNING: {w}")
    tools = [s.detail.get("name") for s in ans.steps if s.kind == "tool"]
    errors = [s.detail["error"] for s in ans.steps if s.kind == "tool" and s.detail.get("error")]
    print(
        f"--- {ans.model} | {ans.total_ms / 1000:.1f} s | tools: {tools} | "
        f"tokens {ans.input_tokens}+{ans.output_tokens} | ${ans.cost_usd:.4f} | "
        f"self-corrected errors: {len(errors)} | {ans.stopped_reason}"
    )
    print(f"--- Trace: {write_trace(ans)}")


def cmd_eval(args: argparse.Namespace) -> None:
    from . import evals
    from .agent import Agent
    from .db import ReadOnlyDB
    from .llm import LLM, load_profile

    questions = evals.load_questions()
    if args.only:
        wanted = set(args.only.split(","))
        questions = [q for q in questions if q.id in wanted or q.category in wanted]
    profile = load_profile(args.profile)
    agent = Agent(LLM(profile), ReadOnlyDB(DB_PATH))
    total = len(questions) * args.repeats
    done = []

    def progress(r: evals.Result) -> None:
        done.append(r)
        mark = "PASS" if r.passed else "FAIL"
        reason = f"  {'; '.join(r.failures)}" if r.failures else ""
        print(
            f"[{len(done)}/{total}] {mark} {r.id} ({r.total_ms / 1000:.0f} s){reason}", flush=True
        )

    results = evals.run(agent, questions, args.repeats, on_result=progress)
    report = evals.summarize(results, profile.name, profile.model, args.repeats)
    print()
    print(report)
    print(f"--- Saved: {evals.save(results, report, AGENT_RESULTS, profile.name)}")


def cmd_rescore(args: argparse.Namespace) -> None:
    from . import evals
    from .report import load_traces

    traces = [t for t in load_traces(Path("traces")) if t["ts"] >= args.since]
    if args.until:
        traces = [t for t in traces if t["ts"] < args.until]
    results = evals.rescore(traces, evals.load_questions())
    repeats = max((r.run for r in results), default=0)
    label = f"{args.label} (rescored)"
    report = evals.summarize(results, label, traces[0]["model"] if traces else "-", repeats)
    print(report)
    print(f"--- Saved: {evals.save(results, report, AGENT_RESULTS, args.label)}")


def cmd_judge(args: argparse.Namespace) -> None:
    import json
    from datetime import UTC, datetime

    from . import evals, judge
    from .db import ReadOnlyDB
    from .llm import LLM, load_profile

    profile = load_profile(args.profile)
    llm, db = LLM(profile), ReadOnlyDB(DB_PATH)
    stamp = f"{datetime.now(UTC):%Y%m%d-%H%M}"

    if args.results:
        source = Path(args.results)
        questions = {q.id: q for q in evals.load_questions()}
        rows = judge.judge_results(
            llm,
            db,
            json.loads(source.read_text()),
            questions,
            on_row=lambda r: print(f"{r['id']} #{r['run']}: {r['good']} {r['reason']}", flush=True),
        )
        report = judge.results_report(rows, source.name, profile.name, profile.model)
        stem = f"{source.stem}-judged-{profile.name}"
    else:
        rows = judge.calibrate(
            llm,
            db,
            judge.load_cases(),
            on_case=lambda r: print(f"{r['id']}: {r['judged']} {r['reason']}", flush=True),
        )
        report = judge.calibration_report(rows, profile.name, profile.model)
        stem = f"{stamp}-judge-calibration-{profile.name}"
    out = JUDGE_RESULTS
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stem}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    (out / f"{stem}.md").write_text(report)
    print()
    print(report)
    print(f"--- Saved: {out / stem}.md")


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .web.app import create_app

    dist = Path(__file__).resolve().parents[2] / "web" / "dist"
    app = create_app(DB_PATH, Path("evals/results"), Path("traces"), Path("outputs"), dist)
    uvicorn.run(app, host=args.host, port=args.port)


def cmd_report(args: argparse.Namespace) -> None:
    from .report import trace_report

    print(trace_report(Path("traces")))


def main() -> None:
    parser = argparse.ArgumentParser(prog="football-analyst")
    sub = parser.add_subparsers(required=True)

    p = sub.add_parser("ingest", help="Download StatsBomb data and load it into DuckDB")
    p.add_argument("--competition", type=int, default=11, help="11 = La Liga")
    p.add_argument("--season", type=int, default=27, help="27 = 2015/16")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("ask", help="Ask the agent a question")
    p.add_argument("question")
    p.add_argument("--profile", help="Profile from models.toml (default: local)")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("sql", help="Run a query with the agent's guardrails")
    p.add_argument("query")
    p.set_defaults(func=cmd_sql)

    p = sub.add_parser("eval", help="Run the question bank and score the answers")
    p.add_argument("--profile", help="Profile from models.toml (default: local)")
    p.add_argument("--repeats", type=int, default=1, help="Runs per question")
    p.add_argument("--only", help="Comma-separated question ids or categories")
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("rescore", help="Score saved answers again, without calling the model")
    p.add_argument("--since", required=True, help="ISO timestamp, e.g. 2026-11-17T17:00")
    p.add_argument("--until", help="ISO timestamp (exclusive)")
    p.add_argument("--label", default="local", help="Name for the saved report")
    p.set_defaults(func=cmd_rescore)

    p = sub.add_parser("judge", help="LLM judge: calibrate it, or grade saved eval answers")
    p.add_argument("--profile", help="Judge profile from models.toml (default: local)")
    p.add_argument("--results", help="Eval results .json to grade (default: calibrate)")
    p.set_defaults(func=cmd_judge)

    p = sub.add_parser("serve", help="Web UI and API (http://localhost:8000)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("report", help="Summarise the traces")
    p.set_defaults(func=cmd_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
