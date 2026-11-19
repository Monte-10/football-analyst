"""Read-only queries behind the web UI: JSON for the screens, not images."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from ..db import ReadOnlyDB
from ..report import load_traces, percentile
from ..tools import ToolContext, network_rows, normalize, position_group

PEER_MIN_MINUTES = 900
PERCENTILE_METRICS = {  # column: label
    "goals_per90": "Goals per 90",
    "non_penalty_xg_per90": "Non-penalty xG per 90",
    "shots_per90": "Shots per 90",
    "xa_per90": "xA per 90",
    "key_passes_per90": "Key passes per 90",
    "passes_per90": "Passes per 90",
    "pass_completion_pct": "Pass completion %",
}


class NotFound(LookupError):
    pass


def _rows(db: ReadOnlyDB, sql: str, params: list | None = None) -> list[dict]:
    res = db.query(sql, params, max_rows=5000)
    return [dict(zip(res.columns, r, strict=True)) for r in res.rows]


def overview(db: ReadOnlyDB) -> dict:
    def leaders(column: str, min_minutes: int = 0) -> list[dict]:
        return _rows(
            db,
            f"SELECT player_id, player_name, team, {column} AS value FROM player_season "
            f"WHERE minutes >= ? ORDER BY {column} DESC NULLS LAST, minutes DESC LIMIT 5",
            [min_minutes],
        )

    totals = _rows(
        db,
        "SELECT count(*) AS matches, sum(home_score + away_score) AS goals, "
        "(SELECT count(*) FROM events) AS events FROM matches",
    )[0]
    return {
        "season": "La Liga 2015/16",
        "totals": totals,
        "table": league_table(db),
        "leaders": {
            "goals": leaders("goals"),
            "assists": leaders("assists"),
            "xg": leaders("xg"),
            "npxg_plus_xa_per90": leaders("npxg_plus_xa_per90", PEER_MIN_MINUTES),
        },
    }


def league_table(db: ReadOnlyDB) -> list[dict]:
    table = _rows(
        db,
        "SELECT position, team, matches, points, wins, draws, losses, goals_for, goals_against, "
        "goal_difference, round(xg_for, 1) AS xg_for, round(xg_against, 1) AS xg_against "
        "FROM team_season ORDER BY position",
    )
    form = _rows(
        db,
        "SELECT team, string_agg(result, '' ORDER BY match_date) AS last5 FROM ("
        "SELECT team, result, match_date, row_number() OVER (PARTITION BY team "
        "ORDER BY match_date DESC) AS rn FROM team_matches) WHERE rn <= 5 GROUP BY team",
    )
    last5 = {r["team"]: r["last5"] for r in form}
    return [{**r, "last5": last5.get(r["team"], "")} for r in table]


def team(db: ReadOnlyDB, name: str) -> dict:
    season = _rows(db, "SELECT * FROM team_season WHERE team = ?", [name])
    if not season:
        raise NotFound(f"Team '{name}' not found")
    matches = _rows(
        db,
        "SELECT matchweek, match_date, opponent, home, goals_for, goals_against, "
        "round(xg_for, 2) AS xg_for, round(xg_against, 2) AS xg_against, result "
        "FROM team_matches WHERE team = ? ORDER BY match_date",
        [name],
    )
    squad = _rows(
        db,
        "SELECT player_id, player_name, main_position AS position, matches_played, minutes, "
        "goals, assists, round(xg, 2) AS xg, round(xa, 2) AS xa, npxg_plus_xa_per90 "
        "FROM player_season WHERE team = ? ORDER BY minutes DESC",
        [name],
    )
    form = _rows(
        db,
        "SELECT player_id, player_name, last5_goals, last5_assists, last5_npxg_plus_xa_per90, "
        "form_vs_season FROM player_form WHERE team = ? AND is_latest AND last5_minutes >= 300 "
        "ORDER BY last5_npxg_plus_xa_per90 DESC LIMIT 5",
        [name],
    )
    pairs = _rows(
        db,
        "SELECT player_a_name, player_b_name, matches_together, minutes_together, goals_against, "
        "xg_against_per90, xg_for_per90 FROM pair_on_pitch WHERE team = ? "
        "AND player_a_position LIKE '%Center Back' AND player_b_position LIKE '%Center Back' "
        "AND minutes_together >= 450 ORDER BY xg_against_per90",
        [name],
    )
    with tempfile.TemporaryDirectory() as tmp:
        nodes, _, links = network_rows(ToolContext(db, Path(tmp)), name)
    return {
        "season": season[0],
        "matches": matches,
        "squad": squad,
        "form": form,
        "centre_back_pairs": pairs,
        "pass_network": {
            "nodes": [
                {
                    "player_id": n[0],
                    "name": n[1],
                    "minutes": n[2],
                    "x": n[3],
                    "y": n[4],
                    "passes": n[5],
                }
                for n in nodes
            ],
            "links": [{"a": a, "b": b, "passes": p} for a, b, p in links],
        },
    }


def players(db: ReadOnlyDB, q: str = "", team: str = "", limit: int = 50) -> list[dict]:
    where, params = ["1 = 1"], []
    if q:
        where.append(
            "(strip_accents(lower(s.player_name)) LIKE ? "
            "OR strip_accents(lower(p.full_name)) LIKE ?)"
        )
        params += [f"%{normalize(q)}%"] * 2
    if team:
        where.append("s.team = ?")
        params.append(team)
    return _rows(
        db,
        "SELECT s.player_id, s.player_name, s.team, s.main_position AS position, s.minutes, "
        "s.goals, s.assists, round(s.xg, 2) AS xg FROM player_season s JOIN players p "
        f"USING (player_id) WHERE {' AND '.join(where)} ORDER BY s.minutes DESC LIMIT ?",
        [*params, limit],
    )


def _season_rows(db: ReadOnlyDB, where: str, params: list) -> list[dict]:
    return _rows(
        db,
        "SELECT player_id, player_name, team, main_position AS position, matches_played, starts, "
        "minutes, goals, non_penalty_goals, assists, shots, round(xg, 2) AS xg, "
        "round(non_penalty_xg, 2) AS non_penalty_xg, round(xa, 2) AS xa, key_passes, passes, "
        "pass_completion_pct, goals_per90, xg_per90, non_penalty_xg_per90, xa_per90, "
        "npxg_plus_xa_per90, key_passes_per90, round(shots * 90.0 / minutes, 2) AS shots_per90, "
        "round(passes * 90.0 / minutes, 1) AS passes_per90 "
        f"FROM player_season WHERE minutes > 0 AND {where}",
        params,
    )


def player(db: ReadOnlyDB, player_id: int) -> dict:
    stints = _season_rows(db, "player_id = ?", [player_id])
    if not stints:
        raise NotFound(f"Player {player_id} not found")
    main = max(stints, key=lambda r: r["minutes"])
    group = position_group(main["position"])
    peers = [
        r
        for r in _season_rows(db, "minutes >= ?", [PEER_MIN_MINUTES])
        if position_group(r["position"]) == group
    ]
    pct = []
    for col, label in PERCENTILE_METRICS.items():
        values = [r[col] for r in peers if r[col] is not None]
        mine = main[col]
        rank = (
            round(100 * sum(v <= mine for v in values) / len(values))
            if values and mine is not None
            else None
        )
        pct.append({"metric": col, "label": label, "value": mine, "percentile": rank})
    form = _rows(
        db,
        "SELECT f.match_date, f.matchweek, f.team, t.opponent, m.minutes, m.goals, m.assists, "
        "round(m.xg, 2) AS xg, round(m.xa, 2) AS xa, f.last5_npxg_plus_xa_per90, "
        "f.season_npxg_plus_xa_per90 FROM player_form f "
        "JOIN player_match m USING (match_id, player_id) "
        "JOIN team_matches t ON t.match_id = f.match_id AND t.team = f.team "
        "WHERE f.player_id = ? ORDER BY f.match_date",
        [player_id],
    )
    shots = _rows(
        db,
        "SELECT x, y, round(xg, 3) AS xg, outcome, is_goal, minute, body_part, shot_type "
        "FROM shots WHERE player_id = ? ORDER BY match_id, t",
        [player_id],
    )
    both = _rows(
        db,
        "SELECT CASE WHEN passer_id = ? THEN recipient_id ELSE passer_id END AS player_id, "
        "CASE WHEN passer_id = ? THEN recipient_name ELSE passer_name END AS player_name, "
        "sum(passes_completed) AS passes FROM pass_pairs WHERE ? IN (passer_id, recipient_id) "
        "GROUP BY ALL ORDER BY passes DESC LIMIT 8",
        [player_id, player_id, player_id],
    )
    to = {
        r["player_id"]: r["passes"]
        for r in _rows(
            db,
            "SELECT recipient_id AS player_id, passes_completed AS passes FROM pass_pairs "
            "WHERE passer_id = ?",
            [player_id],
        )
    }
    partners = [
        {
            **r,
            "passes_to": to.get(r["player_id"], 0),
            "passes_from": r["passes"] - to.get(r["player_id"], 0),
        }
        for r in both
    ]
    full = _rows(db, "SELECT full_name, country FROM players WHERE player_id = ?", [player_id])[0]
    return {
        "player": {**main, **full, "position_group": group},
        "stints": stints,
        "percentiles": {"peers": len(peers), "min_minutes": PEER_MIN_MINUTES, "metrics": pct},
        "form": form,
        "shots": shots,
        "partners": partners,
    }


def compare(db: ReadOnlyDB, ids: list[int]) -> list[dict]:
    out = []
    for pid in ids:
        rows = _season_rows(db, "player_id = ?", [pid])
        if not rows:
            raise NotFound(f"Player {pid} not found")
        out.append(max(rows, key=lambda r: r["minutes"]))
    return out


def quality(results_dir: Path, trace_dir: Path) -> dict:
    return {
        "agent_runs": [_agent_run(p) for p in sorted((results_dir / "agent").glob("*.json"))],
        "judge_runs": [_judge_run(p) for p in sorted((results_dir / "judge").glob("*.json"))],
        "traces": _traces_summary(trace_dir),
    }


def _agent_run(path: Path) -> dict:
    rows = json.loads(path.read_text())
    by_cat: dict[str, list[bool]] = {}
    by_q: dict[str, list[bool]] = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r["passed"])
        by_q.setdefault(r["id"], []).append(r["passed"])
    model_ms = [r["total_ms"] for r in rows if r["stopped_reason"] != "out_of_scope"]
    return {
        "name": path.stem,
        "answers": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "repeats": max(r["run"] for r in rows),
        "latency_p50_s": round(percentile(model_ms, 0.5) / 1000, 1) if model_ms else None,
        "latency_p95_s": round(percentile(model_ms, 0.95) / 1000, 1) if model_ms else None,
        "by_category": {c: {"passed": sum(v), "total": len(v)} for c, v in sorted(by_cat.items())},
        "by_question": {q: {"passed": sum(v), "total": len(v)} for q, v in by_q.items()},
        "failures": [
            {"id": r["id"], "run": r["run"], "failures": r["failures"], "answer": r["answer"]}
            for r in rows
            if not r["passed"]
        ],
    }


def _judge_run(path: Path) -> dict:
    rows = json.loads(path.read_text())
    judged = [r for r in rows if r.get("judged")]
    bad = [r for r in judged if r["expected"] == "bad"]
    good = [r for r in judged if r["expected"] == "good"]
    return {
        "name": path.stem,
        "cases": len(rows),
        "agreement": sum(r["judged"] == r["expected"] for r in judged),
        "judged": len(judged),
        "bad_caught": sum(r["judged"] == "bad" for r in bad),
        "bad_total": len(bad),
        "false_alarms": sum(r["judged"] == "bad" for r in good),
        "good_total": len(good),
        "rows": [
            {k: r.get(k) for k in ("id", "expected", "judged", "reason", "why")} for r in rows
        ],
    }


def _traces_summary(trace_dir: Path, recent: int = 40) -> dict:
    traces = load_traces(trace_dir) if trace_dir.exists() else []
    answered = [t for t in traces if t["stopped_reason"] != "out_of_scope"]
    ms = [t["total_ms"] for t in answered]
    reasons: dict[str, int] = {}
    for t in traces:
        reasons[t["stopped_reason"]] = reasons.get(t["stopped_reason"], 0) + 1
    return {
        "total": len(traces),
        "latency_p50_s": round(percentile(ms, 0.5) / 1000, 1) if ms else None,
        "latency_p95_s": round(percentile(ms, 0.95) / 1000, 1) if ms else None,
        "cost_usd": round(sum(t.get("cost_usd", 0) for t in traces), 4),
        "stopped_reasons": reasons,
        "recent": [_trace_brief(t) for t in traces[-recent:][::-1]],
    }


def _trace_brief(t: dict) -> dict:
    return {
        "trace_id": t["trace_id"],
        "ts": t["ts"],
        "question": t["question"],
        "model": t["model"],
        "total_s": round(t["total_ms"] / 1000, 1),
        "tokens": t["input_tokens"] + t["output_tokens"],
        "tools": [s["detail"].get("name") for s in t["steps"] if s["kind"] == "tool"],
        "stopped_reason": t["stopped_reason"],
        "warnings": t["warnings"],
    }


def trace(trace_dir: Path, trace_id: str) -> dict:
    for t in load_traces(trace_dir):
        if t["trace_id"] == trace_id:
            return t
    raise NotFound(f"Trace {trace_id} not found")
