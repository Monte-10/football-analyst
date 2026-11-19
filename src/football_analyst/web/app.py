"""FastAPI server for the analyst UI: data endpoints, streamed agent answers, built frontend."""

from __future__ import annotations

import json
import queue
import re
import threading
import uuid
from collections.abc import Callable, Iterator
from dataclasses import asdict
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..agent import Agent, Step, write_trace
from ..db import ReadOnlyDB
from ..llm import LLM, load_profile
from ..scenarios import ScenarioError, best_xi, fit_with
from ..tools import POSITION_GROUPS, position_group
from . import data

CHART_NAME = re.compile(r"^[\w.-]+\.png$")


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    profile: str | None = None


def create_app(
    db_path: Path,
    results_dir: Path = Path("evals/results"),
    trace_dir: Path = Path("traces"),
    chart_dir: Path = Path("outputs"),
    dist_dir: Path | None = None,
    make_llm: Callable[[str | None], LLM] = lambda profile: LLM(load_profile(profile)),
) -> FastAPI:
    app = FastAPI(title="football-analyst", docs_url="/api/docs", openapi_url="/api/openapi.json")
    db = ReadOnlyDB(db_path)
    ask_lock = threading.Lock()  # one local model: one question at a time

    def found(fn, *args):
        try:
            return fn(*args)
        except data.NotFound as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/api/health")
    def health(profile: str | None = None) -> dict:
        try:
            p = load_profile(profile)
        except SystemExit as exc:
            raise HTTPException(422, str(exc)) from exc
        try:
            httpx.get(f"{p.base_url}/models", timeout=2).raise_for_status()
            reachable = True
        except httpx.HTTPError:
            reachable = False
        return {
            "profile": p.name,
            "model": p.model,
            "model_reachable": reachable,
            "busy": ask_lock.locked(),
        }

    @app.get("/api/overview")
    def overview() -> dict:
        return data.overview(db)

    @app.get("/api/teams")
    def teams() -> list[dict]:
        return data.league_table(db)

    @app.get("/api/teams/{name}")
    def team(name: str) -> dict:
        return found(data.team, db, name)

    @app.get("/api/players")
    def players(q: str = "", team: str = "", limit: int = Query(50, le=600)) -> list[dict]:
        return data.players(db, q, team, limit)

    @app.get("/api/players/{player_id}")
    def player(player_id: int) -> dict:
        return found(data.player, db, player_id)

    @app.get("/api/compare")
    def compare(ids: str) -> list[dict]:
        try:
            parsed = [int(i) for i in ids.split(",") if i]
        except ValueError as exc:
            raise HTTPException(422, "ids must be comma-separated integers") from exc
        if not 2 <= len(parsed) <= 4:
            raise HTTPException(422, "Compare 2 to 4 players")
        return found(data.compare, db, parsed)

    @app.get("/api/scenarios/best-xi")
    def scenario_best_xi(
        criterion: str = "balanced",
        formation: str = "4-3-3",
        min_minutes: int = Query(1500, ge=0, le=3500),
    ) -> dict:
        try:
            return best_xi(db, criterion, formation, min_minutes)
        except ScenarioError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/scenarios/fit")
    def scenario_fit(player_id: int, group: str = "", top: int = Query(10, le=30)) -> dict:
        if group and group not in POSITION_GROUPS:
            raise HTTPException(422, f"group must be one of {POSITION_GROUPS}")
        positions = None
        if group:
            rows = db.query("SELECT DISTINCT main_position FROM player_season", max_rows=200).rows
            positions = [r[0] for r in rows if position_group(r[0]) == group]
        try:
            return fit_with(db, player_id, top, positions)
        except ScenarioError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/api/quality")
    def quality() -> dict:
        return data.quality(results_dir, trace_dir)

    @app.get("/api/traces/{trace_id}")
    def trace(trace_id: str) -> dict:
        return found(data.trace, trace_dir, trace_id)

    @app.get("/api/charts/{name}")
    def chart(name: str) -> FileResponse:
        path = chart_dir / name
        if not CHART_NAME.match(name) or not path.is_file():
            raise HTTPException(404, "Chart not found")
        return FileResponse(path)

    @app.post("/api/ask")
    def ask(req: AskRequest) -> StreamingResponse:
        if not ask_lock.acquire(blocking=False):
            raise HTTPException(409, "The model is busy with another question")
        try:
            agent = Agent(make_llm(req.profile), db, chart_dir)
        except SystemExit as exc:  # unknown profile or missing API key
            ask_lock.release()
            raise HTTPException(422, str(exc)) from exc
        return StreamingResponse(
            _stream(agent, req.question, trace_dir, ask_lock), media_type="text/event-stream"
        )

    if dist_dir and (dist_dir / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist_dir / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            return FileResponse(dist_dir / "index.html")

    return app


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def _stream(agent: Agent, question: str, trace_dir: Path, lock: threading.Lock) -> Iterator[str]:
    """Runs the agent in a thread and forwards each step as a server-sent event."""
    events: queue.Queue = queue.Queue()
    trace_id = uuid.uuid4().hex

    def work() -> None:
        try:
            answer = agent.ask(question, on_step=lambda s: events.put(("step", _step(s))))
            write_trace(answer, trace_dir, trace_id)
            payload = asdict(answer)
            payload["charts"] = [f"/api/charts/{Path(c).name}" for c in answer.charts]
            events.put(("answer", {**payload, "trace_id": trace_id}))
        except Exception as exc:  # noqa: BLE001 - reported to the UI, never swallowed
            events.put(("error", {"message": str(exc)}))
        finally:
            events.put(None)
            lock.release()

    threading.Thread(target=work, daemon=True).start()
    yield _sse("start", {"trace_id": trace_id, "model": agent.llm.profile.model})
    while (item := events.get()) is not None:
        yield _sse(*item)


def _step(step: Step) -> dict:
    return {"kind": step.kind, "latency_ms": round(step.latency_ms), "detail": step.detail}
