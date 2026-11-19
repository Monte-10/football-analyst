"""High-level tools always return context and a chart; run_sql is the plan B."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import charts, scenarios
from .db import QueryRejected, ReadOnlyDB


class ToolError(Exception):
    """Sent back to the model so it can fix its call."""


@dataclass
class ToolContext:
    db: ReadOnlyDB
    out_dir: Path
    queries: list[dict] = field(default_factory=list)
    charts: list[str] = field(default_factory=list)
    _teams: list[str] | None = None

    def sql(self, sql: str, params: list | None = None) -> tuple[list[str], list[tuple]]:
        """Shown to the model and recorded in the trace."""
        res = self.db.query(sql, params)
        self.queries.append({"sql": res.sql, "params": params or [], **res.as_dict()})
        return res.columns, res.rows

    def lookup(self, sql: str, params: list | None = None) -> list[tuple]:
        """Internal name lookup: no row limit, never shown to the model."""
        return self.db.query(sql, params, max_rows=5000).rows

    def teams(self) -> list[str]:
        if self._teams is None:
            self._teams = [r[0] for r in self.lookup("SELECT team FROM team_season ORDER BY team")]
        return self._teams

    def chart(self, path: str) -> str:
        self.charts.append(path)
        return path


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    handler: Callable[[ToolContext, dict], dict]

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


STOPWORDS = {"de", "del", "la", "el", "los", "las", "fc", "cf", "cd", "club", "ud", "rc", "sd"}
TEAM_ALIASES = {
    "atleti": "Atlético Madrid",
    "barca": "Barcelona",
    "depor": "RC Deportivo La Coruña",
    "athletic bilbao": "Athletic Club",
    "bilbao": "Athletic Club",
    "real madrid cf": "Real Madrid",
}
PLAYER_ALIASES = {"cristiano": "Cristiano Ronaldo", "cr7": "Cristiano Ronaldo"}


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().strip()


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", normalize(text)) if t not in STOPWORDS}


def resolve_team(ctx: ToolContext, name: str) -> str:
    teams = ctx.teams()
    key = normalize(name)
    if key in TEAM_ALIASES:
        return TEAM_ALIASES[key]
    for t in teams:
        if normalize(t) == key:
            return t
    wanted = _tokens(name)
    matches = [t for t in teams if wanted and wanted <= _tokens(t)]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ToolError(f"Team '{name}' not found in La Liga 2015/16. Teams: {', '.join(teams)}")
    raise ToolError(f"'{name}' is ambiguous: {', '.join(matches)}. Retry with the exact name.")


def resolve_player(ctx: ToolContext, name: str) -> int:
    rows = ctx.lookup(
        "SELECT p.player_id, p.player_name, p.full_name, "
        "string_agg(s.team, ' / ') AS teams, sum(s.minutes) AS minutes "
        "FROM players p JOIN player_season s USING (player_id) "
        "GROUP BY ALL ORDER BY minutes DESC"
    )
    key = normalize(PLAYER_ALIASES.get(normalize(name), name))
    wanted = _tokens(key)
    exact = [r for r in rows if key in (normalize(r[1]), normalize(r[2]))]
    if len(exact) == 1:
        return exact[0][0]
    # Short name first: Isco's full name also contains 'Suárez'.
    found = [r for r in rows if wanted and wanted <= _tokens(r[1])]
    if not found:
        found = [r for r in rows if wanted and wanted <= _tokens(r[2])]
    if len(found) == 1:
        return found[0][0]
    if not found:
        raise ToolError(f"Player '{name}' not found in La Liga 2015/16.")
    options = "; ".join(f"{r[1]} ({r[3]}, {r[4]:.0f} min)" for r in found[:8])
    raise ToolError(f"'{name}' is ambiguous. Candidates: {options}. Retry with the full name.")


POSITION_GROUPS = ["center_back", "full_back", "midfielder", "forward", "goalkeeper"]
POSITION_ALIASES = {
    "central": "center_back", "centrales": "center_back", "lateral": "full_back",
    "centrocampista": "midfielder", "delantero": "forward", "portero": "goalkeeper",
}  # fmt: skip


def position_group(position: str | None) -> str | None:
    p = position or ""
    if p == "Goalkeeper":
        return "goalkeeper"
    if "Center Back" in p:
        return "center_back"
    if p.endswith("Back"):
        return "full_back"
    if "Midfield" in p:
        return "midfielder"
    if "Forward" in p or "Wing" in p or "Striker" in p:
        return "forward"
    return None


def positions_in(ctx: ToolContext, group: str) -> list[str]:
    group = POSITION_ALIASES.get(group, group)
    if group not in POSITION_GROUPS:
        raise ToolError(f"Invalid position '{group}'. Use one of: {', '.join(POSITION_GROUPS)}")
    rows = ctx.lookup("SELECT DISTINCT main_position FROM player_season")
    return [r[0] for r in rows if position_group(r[0]) == group]


def _in_list(n: int) -> str:
    return ", ".join("?" * n)


def _table(columns: list[str], rows: list[tuple]) -> dict:
    return {"columns": columns, "rows": [list(r) for r in rows]}


METRICS = {  # metric: (column, label, per-90 or %?)
    "goals": ("goals", "goals", False),
    "assists": ("assists", "assists", False),
    "xg": ("xg", "xG", False),
    "non_penalty_xg": ("non_penalty_xg", "non-penalty xG", False),
    "xa": ("xa", "xA", False),
    "shots": ("shots", "shots", False),
    "key_passes": ("key_passes", "key passes", False),
    "minutes": ("minutes", "minutes", False),
    "goals_per90": ("goals_per90", "goals per 90", True),
    "xg_per90": ("xg_per90", "xG per 90", True),
    "non_penalty_xg_per90": ("non_penalty_xg_per90", "non-penalty xG per 90", True),
    "xa_per90": ("xa_per90", "xA per 90", True),
    "npxg_plus_xa_per90": ("npxg_plus_xa_per90", "non-penalty xG + xA per 90", True),
    "goal_contributions_per90": ("goal_contributions_per90", "goals + assists per 90", True),
    "key_passes_per90": ("key_passes_per90", "key passes per 90", True),
    "pass_completion_pct": ("pass_completion_pct", "pass completion %", True),
}


def rank_players(ctx: ToolContext, args: dict) -> dict:
    metric = args.get("metric")
    if metric not in METRICS:
        raise ToolError(f"Invalid metric '{metric}'. Use one of: {', '.join(METRICS)}")
    column, label, rate = METRICS[metric]  # closed list: safe to put in the SQL
    top = max(1, min(int(args.get("top") or 10), 20))
    min_minutes = args.get("min_minutes")
    min_minutes = int(min_minutes) if min_minutes is not None else (900 if rate else 0)
    where, params = ["minutes >= ?"], [min_minutes]
    notes = [f"Metric: {label} (column {column}). Season: La Liga 2015/16."]
    if min_minutes:
        notes.append(f"Only players with at least {min_minutes} minutes.")
    if args.get("team"):
        team = resolve_team(ctx, args["team"])
        where.append("team = ?")
        params.append(team)
        notes.append(f"Team: {team}.")
    if args.get("position"):
        pos = positions_in(ctx, args["position"])
        where.append(f"main_position IN ({_in_list(len(pos))})")
        params += pos
        notes.append(f"Position: {args['position']}.")
    cols, rows = ctx.sql(
        f"SELECT player_name, team, main_position AS position, minutes, {column} AS {column} "
        f"FROM player_season WHERE {' AND '.join(where)} "
        f"ORDER BY {column} DESC NULLS LAST, minutes DESC LIMIT ?",
        params + [top + 20],
    )
    cut = top
    while cut < len(rows) and rows[cut][4] == rows[top - 1][4]:
        cut += 1
    if cut > top:
        tied = ", ".join(r[0] for r in rows[top - 1 : cut])
        notes.append(f"TIE: {tied} share {rows[top - 1][4]} {label}; all of them are listed.")
    rows = rows[:cut]
    chart = ctx.chart(
        charts.bar_chart(
            [r[0] for r in rows],
            [float(r[4] or 0) for r in rows],
            f"Top {len(rows)}: {label}",
            label,
            ctx.out_dir,
        )
    )
    return {**_table(cols, rows), "metric_label": label, "notes": notes, "chart": chart}


def player_form(ctx: ToolContext, args: dict) -> dict:
    matchweek = int(args.get("matchweek") or 38)
    notes = [
        (
            "Form = non-penalty xG + xA per 90 over the player's last 5 matches PLAYED "
            "(last5_npxg_plus_xa_per90); form_vs_season > 0 means above their season average."
        )
    ]
    if args.get("player"):
        pid = resolve_player(ctx, args["player"])
        cols, rows = ctx.sql(
            "SELECT f.player_name, f.team, f.matchweek, f.minutes, m.goals, m.assists, "
            "f.last5_matches, f.last5_goals, f.last5_assists, f.last5_npxg_plus_xa_per90, "
            "f.season_npxg_plus_xa_per90, f.form_vs_season, f.match_date "
            "FROM player_form f JOIN player_match m USING (match_id, player_id) "
            "WHERE f.player_id = ? ORDER BY f.match_date",
            [pid],
        )
        if not rows:
            raise ToolError("That player has no matches this season.")
        upto = [r for r in rows if r[2] <= matchweek] or rows
        last = upto[-1]
        played = {r[2] for r in rows}
        missing = [w for w in range(1, max(played) + 1) if w not in played]
        summary = {
            "player": last[0],
            "team": last[1],
            "as_of_matchweek": last[2],
            "last5_goals": last[7],
            "last5_assists": last[8],
            "last5_npxg_plus_xa_per90": last[9],
            "season_npxg_plus_xa_per90": last[10],
            "form_vs_season": last[11],
        }
        if missing:
            notes.append(f"Did not play in matchweeks {missing}.")
        if last[6] < 5:
            notes.append(f"Window of only {last[6]} matches (start of season): unreliable.")
        chart = ctx.chart(
            charts.form_chart(
                [r[12] for r in rows],
                [float(r[9] or 0) for r in rows],
                [r[4] for r in rows],
                float(rows[0][10] or 0),
                f"{last[0]}: form over the season",
                ctx.out_dir,
            )
        )
        return {**_table(cols, rows), "summary": summary, "notes": notes, "chart": chart}

    top = max(1, min(int(args.get("top") or 5), 20))
    where, params = ["rn = 1", "matchweek >= ?", "last5_minutes >= 300"], [matchweek, matchweek - 1]
    if args.get("team"):
        where.append("team = ?")
        params.append(resolve_team(ctx, args["team"]))
    cols, rows = ctx.sql(
        "WITH last AS (SELECT *, row_number() OVER (PARTITION BY player_id "
        "ORDER BY match_date DESC) AS rn FROM player_form WHERE matchweek <= ?) "
        "SELECT player_name, team, matchweek AS last_matchweek, last5_minutes, last5_goals, "
        "last5_assists, last5_npxg_plus_xa_per90, season_npxg_plus_xa_per90, form_vs_season "
        f"FROM last WHERE {' AND '.join(where)} "
        "ORDER BY last5_npxg_plus_xa_per90 DESC LIMIT ?",
        params + [top],
    )
    notes.append(
        f"Up to matchweek {matchweek}; only players with at least 300 minutes in those 5 "
        "matches who played in the last or second-to-last matchweek."
    )
    chart = ctx.chart(
        charts.bar_chart(
            [r[0] for r in rows],
            [float(r[6] or 0) for r in rows],
            f"Best form up to matchweek {matchweek}",
            "non-penalty xG + xA per 90 (last 5 matches)",
            ctx.out_dir,
        )
    )
    return {**_table(cols, rows), "notes": notes, "chart": chart}


SMALL_SAMPLE_MIN = 900  # ~10 full matches


def pair_chemistry(ctx: ToolContext, args: dict) -> dict:
    team = resolve_team(ctx, args.get("team", ""))
    group = POSITION_ALIASES.get(args.get("position") or "", args.get("position") or "center_back")
    min_minutes = int(args.get("min_minutes") or 450)
    pos = positions_in(ctx, group)
    defensive = group in ("center_back", "full_back", "goalkeeper")
    order = "xg_against_per90 ASC" if defensive else "xg_diff_per90 DESC"
    cols, rows = ctx.sql(
        "SELECT player_a_name, player_b_name, matches_together, minutes_together, goals_for, "
        "goals_against, xg_for_per90, xg_against_per90, xg_diff_per90 FROM pair_on_pitch "
        f"WHERE team = ? AND player_a_position IN ({_in_list(len(pos))}) "
        f"AND player_b_position IN ({_in_list(len(pos))}) AND minutes_together >= ? "
        f"ORDER BY {order} LIMIT 10",
        [team, *pos, *pos, min_minutes],
    )
    _, ctx_rows = ctx.sql(
        "SELECT goals_against, xg_against_per_match, xg_for_per_match FROM team_season "
        "WHERE team = ?",
        [team],
    )
    notes = [
        f"{team} {group} pairs with at least {min_minutes} minutes together, sorted by "
        + ("xG against per 90 (lower is better)." if defensive else "xG difference per 90."),
        "Figures are the TEAM's while both players are on the pitch at the same time.",
    ]
    if ctx_rows:
        ga, xga, xgf = ctx_rows[0]
        notes.append(
            f"{team} over the whole season: {ga} goals conceded, {xga} xG against and "
            f"{xgf} xG for per match."
        )
    if not rows:
        notes.append("No pair reaches that minimum of minutes together; try lowering it.")
        return {**_table(cols, rows), "notes": notes}
    best, most_used = rows[0], max(rows, key=lambda r: r[3])
    metric_col = "xg_against_per90" if defensive else "xg_diff_per90"
    mi = cols.index(metric_col)
    # Answer first, then context: flat notes made the model answer the wrong question.
    summary = {
        "best_pair": f"{best[0]} – {best[1]}",
        "best_pair_metric": {metric_col: best[mi]},
        "best_pair_minutes_together": best[3],
        "best_pair_goals_against": best[5],
        "best_pair_small_sample": best[3] < SMALL_SAMPLE_MIN,
        "most_used_pair": f"{most_used[0]} – {most_used[1]}",
        "most_used_pair_minutes_together": most_used[3],
        "most_used_pair_metric": {metric_col: most_used[mi]},
    }
    for r in rows:
        if r[3] < SMALL_SAMPLE_MIN:
            notes.append(
                f"SMALL SAMPLE WARNING: {r[0]} – {r[1]} only {r[3]:.0f} minutes together "
                f"({r[2]} matches)."
            )
    label = (
        "xG against per 90 with both on the pitch (lower is better)"
        if defensive
        else "xG difference per 90 with both on the pitch"
    )
    chart = ctx.chart(
        charts.bar_chart(
            [f"{r[0].split()[-1]} – {r[1].split()[-1]} ({r[3]:.0f} min)" for r in rows],
            [float(r[mi]) for r in rows],
            f"{team}: {group} pairs",
            label,
            ctx.out_dir,
        )
    )
    return {**_table(cols, rows), "summary": summary, "notes": notes, "chart": chart}


def compare_players(ctx: ToolContext, args: dict) -> dict:
    names = args.get("players") or []
    if not 2 <= len(names) <= 4:
        raise ToolError("Pass between 2 and 4 players in 'players'.")
    ids = [resolve_player(ctx, n) for n in names]
    cols, rows = ctx.sql(
        "SELECT player_name, team, main_position AS position, matches_played, minutes, goals, "
        "assists, xg, xa, goals_per90, xg_per90, non_penalty_xg_per90, xa_per90, "
        "npxg_plus_xa_per90, key_passes_per90, pass_completion_pct "
        f"FROM player_season WHERE player_id IN ({_in_list(len(ids))}) ORDER BY minutes DESC",
        ids,
    )
    notes = [
        (
            "Season totals and per-90 metrics, La Liga 2015/16. Be careful comparing players in "
            "different positions or with far fewer minutes."
        )
    ]
    chart = ctx.chart(
        charts.bar_chart(
            [r[0] for r in rows],
            [float(r[13] or 0) for r in rows],
            "Comparison: " + " vs ".join(r[0] for r in rows),
            "non-penalty xG + xA per 90",
            ctx.out_dir,
        )
    )
    labels = {
        "goals_per90": "actual goals per 90",
        "xg_per90": "xG per 90 (penalties included)",
        "non_penalty_xg_per90": "non-penalty xG per 90",
        "xa_per90": "xA per 90",
        "npxg_plus_xa_per90": "non-penalty xG + xA per 90 (expected, NOT actual goals + assists)",
        "key_passes_per90": "passes that lead to a shot, per 90",
    }
    return {**_table(cols, rows), "metric_labels": labels, "notes": notes, "chart": chart}


def player_stats(ctx: ToolContext, args: dict) -> dict:
    pid = resolve_player(ctx, args.get("player", ""))
    cols, rows = ctx.sql(
        "SELECT player_name, team, main_position AS position, matches_played, starts, minutes, "
        "goals, non_penalty_goals, assists, shots, xg, non_penalty_xg, xa, key_passes, "
        "pass_completion_pct, goals_per90, xg_per90, xa_per90, npxg_plus_xa_per90 "
        "FROM player_season WHERE player_id = ?",
        [pid],
    )
    _, ranks = ctx.sql(
        "SELECT team, goals_rank FROM (SELECT player_id, team, rank() OVER (ORDER BY goals DESC) "
        "AS goals_rank FROM player_season) WHERE player_id = ?",
        [pid],
    )
    notes = ["Season totals and per-90 figures, La Liga 2015/16."]
    for team, rank in ranks:
        notes.append(f"Goals rank in the league ({team}): {rank}.")
    if len(rows) > 1:
        notes.append("Played for more than one team this season: one row per team.")
    return {**_table(cols, rows), "notes": notes}


def pass_partners(ctx: ToolContext, args: dict) -> dict:
    pid = resolve_player(ctx, args.get("player", ""))
    _, to_rows = ctx.sql(
        "SELECT recipient_name, passes_completed FROM pass_pairs WHERE passer_id = ? "
        "ORDER BY passes_completed DESC LIMIT 5",
        [pid],
    )
    _, from_rows = ctx.sql(
        "SELECT passer_name, passes_completed FROM pass_pairs WHERE recipient_id = ? "
        "ORDER BY passes_completed DESC LIMIT 5",
        [pid],
    )
    _, both_rows = ctx.sql(
        "SELECT CASE WHEN passer_id = ? THEN recipient_name ELSE passer_name END AS partner, "
        "sum(passes_completed) AS passes FROM pass_pairs WHERE ? IN (passer_id, recipient_id) "
        "GROUP BY ALL ORDER BY passes DESC LIMIT 5",
        [pid, pid],
    )
    name = ctx.lookup("SELECT player_name FROM players WHERE player_id = ?", [pid])[0][0]
    return {
        "player": name,
        "summary": {
            "top_connection": both_rows[0][0] if both_rows else None,
            "top_connection_passes_both_ways": both_rows[0][1] if both_rows else None,
        },
        "connections": [{"player": n, "passes_both_ways": p} for n, p in both_rows],
        "passes_to": [{"player": n, "passes": p} for n, p in to_rows],
        "passes_from": [{"player": n, "passes": p} for n, p in from_rows],
        "notes": [
            (
                f"connections = completed passes in both directions between {name} and each "
                f"teammate (use it for 'connected/combined with'); passes_to = only FROM {name}; "
                f"passes_from = only TO {name}. Whole season."
            )
        ],
    }


def network_rows(ctx: ToolContext, team: str) -> tuple[list[tuple], list[str], list[tuple]]:
    """The 11 players with most minutes (average pass position) and passes between them."""
    _, nodes = ctx.sql(
        "SELECT s.player_id, s.player_name, s.minutes, round(avg(p.x), 1) AS x, "
        "round(avg(p.y), 1) AS y, count(*) AS passes "
        "FROM player_season s JOIN passes p ON p.player_id = s.player_id AND p.team = s.team "
        "WHERE s.team = ? GROUP BY ALL ORDER BY s.minutes DESC LIMIT 11",
        [team],
    )
    ids = [n[0] for n in nodes]
    cols, links = ctx.sql(
        "SELECT least(passer_name, recipient_name) AS player_a, "
        "greatest(passer_name, recipient_name) AS player_b, sum(passes_completed) AS passes "
        f"FROM pass_pairs WHERE team = ? AND passer_id IN ({_in_list(len(ids))}) "
        f"AND recipient_id IN ({_in_list(len(ids))}) GROUP BY ALL ORDER BY passes DESC LIMIT 25",
        [team, *ids, *ids],
    )
    return nodes, cols, links


def pass_network(ctx: ToolContext, args: dict) -> dict:
    team = resolve_team(ctx, args.get("team", ""))
    nodes, cols, links = network_rows(ctx, team)
    chart = ctx.chart(
        charts.pass_network(
            [{"name": n[1], "x": n[3], "y": n[4], "passes": n[5]} for n in nodes],
            [{"a": a, "b": b, "passes": p} for a, b, p in links],
            f"{team} passing network",
            ctx.out_dir,
        )
    )
    top = max(1, min(int(args.get("top") or 10), 25))
    return {
        **_table(cols, links[:top]),
        "players": [{"player": n[1], "minutes": n[2], "passes": n[5]} for n in nodes],
        "notes": [
            (
                f"The 11 {team} players with the most minutes; completed passes between each pair "
                "in both directions, whole season."
            )
        ],
        "chart": chart,
    }


def team_table(ctx: ToolContext, args: dict) -> dict:
    cols, rows = ctx.sql(
        "SELECT position, team, points, wins, draws, losses, goals_for, goals_against, "
        "goal_difference, xg_for, xg_against FROM team_season ORDER BY position"
    )
    return {
        **_table(cols, rows),
        "notes": [
            (
                "Final La Liga 2015/16 table with the official tiebreak (head-to-head between "
                "teams level on points)."
            )
        ],
    }


def best_xi(ctx: ToolContext, args: dict) -> dict:
    try:
        xi = scenarios.best_xi(
            ctx.db,
            args.get("criterion") or "balanced",
            args.get("formation") or "4-3-3",
            int(args.get("min_minutes") or 1500),
        )
    except scenarios.ScenarioError as exc:
        raise ToolError(str(exc)) from exc
    lineup = [
        {
            "role": s["role"],
            "player": s["player"]["player_name"] if s["player"] else None,
            "team": s["player"]["team"] if s["player"] else None,
            "value": s["player"]["value"] if s["player"] else None,
            "metric": s["metric"],
            "alternatives": [a["player_name"] for a in s["alternatives"]],
        }
        for s in xi["slots"]
    ]
    return {"formation": xi["formation"], "lineup": lineup, "notes": xi["notes"]}


def fit_with_player(ctx: ToolContext, args: dict) -> dict:
    pid = resolve_player(ctx, args.get("player", ""))
    positions = positions_in(ctx, args["position"]) if args.get("position") else None
    try:
        fit = scenarios.fit_with(ctx.db, pid, int(args.get("top") or 8), positions)
    except scenarios.ScenarioError as exc:
        raise ToolError(str(exc)) from exc
    keep = ("player_name", "team", "position", "minutes", "fit_per90", "fit_share_pct")
    return {
        "around": fit["player"]["player_name"],
        "candidates_from_other_teams": [{k: r[k] for k in keep} for r in fit["candidates"]],
        "current_teammates_for_reference": [
            {k: r[k] for k in keep} for r in fit["current_teammates"]
        ],
        "notes": fit["notes"],
    }


def describe_tables(ctx: ToolContext, args: dict) -> dict:
    names = args.get("tables") or []
    text = ctx.db.schema_description(only=names)
    if not text:
        raise ToolError("None of those tables exist. See the table list in the prompt.")
    return {"schema": text}


def run_sql(ctx: ToolContext, args: dict) -> dict:
    cols, rows = ctx.sql(args.get("sql", ""))
    out = _table(cols, rows)
    if len(rows) >= ctx.db.max_rows:
        out["notes"] = [f"Result cut to {ctx.db.max_rows} rows: aggregate or filter more."]
    return out


def make_chart(ctx: ToolContext, args: dict) -> dict:
    cols, rows = ctx.sql(args.get("sql", ""))
    x, y = args.get("x"), args.get("y")
    if x not in cols or y not in cols:
        raise ToolError(f"x and y must be columns of the result: {cols}")
    xi, yi = cols.index(x), cols.index(y)
    path = ctx.chart(
        charts.bar_chart(
            [str(r[xi]) for r in rows],
            [float(r[yi] or 0) for r in rows],
            args.get("title") or "Chart",
            y,
            ctx.out_dir,
        )
    )
    return {"chart": path, "bars": min(len(rows), 20)}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


TEAM = {"type": "string", "description": "Team, e.g. 'Atlético Madrid' or 'Barcelona'."}
POSITION = {"type": "string", "enum": POSITION_GROUPS}

TOOLS: list[Tool] = [
    Tool(
        "rank_players",
        "Rank the season's players by a metric (totals or per 90). For 'who scored the most?', "
        "'who generates the most xG per 90?', 'best assisters'... Not for questions about one "
        "specific player (use player_stats) or two players (use compare_players).",
        _obj(
            {
                "metric": {"type": "string", "enum": list(METRICS)},
                "top": {"type": "integer", "description": "How many (default 10)."},
                "min_minutes": {
                    "type": "integer",
                    "description": "Minimum minutes (default 900 for per-90 metrics, 0 for "
                    "totals).",
                },
                "team": TEAM,
                "position": POSITION,
            },
            ["metric"],
        ),
        rank_players,
    ),
    Tool(
        "player_form",
        "Recent form (last 5 matches). With 'player': their match-by-match evolution. Without "
        "'player': who is in the best form. For 'in form', 'streak', 'end of the season'. "
        "Defaults to the end of the season (matchweek 38).",
        _obj(
            {
                "player": {"type": "string"},
                "matchweek": {"type": "integer", "description": "Up to which matchweek (1-38)."},
                "top": {"type": "integer"},
                "team": TEAM,
            }
        ),
        player_form,
    ),
    Tool(
        "pair_chemistry",
        "Which pair of a team's players works best when both are on the pitch (the team's goals "
        "and xG for and against while both play). For 'which centre-back pair works best?', "
        "'chemistry', 'when they play together'.",
        _obj(
            {
                "team": TEAM,
                "position": POSITION,
                "min_minutes": {
                    "type": "integer",
                    "description": "Minimum minutes together (default 450).",
                },
            },
            ["team"],
        ),
        pair_chemistry,
    ),
    Tool(
        "player_stats",
        "Season stats of ONE player: goals, assists, minutes, xG, xA, per-90 figures and goals "
        "rank. For 'how many goals did X score?', 'X's xG', 'how many minutes did X play?'.",
        _obj({"player": {"type": "string"}}, ["player"]),
        player_stats,
    ),
    Tool(
        "pass_partners",
        "One player's passing partners: in both directions ('who did X connect with most?') "
        "and each direction apart ('who did X pass to most?', 'who fed X the ball?').",
        _obj({"player": {"type": "string"}}, ["player"]),
        pass_partners,
    ),
    Tool(
        "compare_players",
        "Compare 2 to 4 players on the same metrics (totals and per 90).",
        _obj({"players": {"type": "array", "items": {"type": "string"}}}, ["players"]),
        compare_players,
    ),
    Tool(
        "pass_network",
        "A team's passing network: who passes most with whom and each player's average "
        "position. For 'which two players of a team passed most between them?'.",
        _obj({"team": TEAM, "top": {"type": "integer"}}, ["team"]),
        pass_network,
    ),
    Tool(
        "team_table",
        "Final La Liga 2015/16 table with goals and xG.",
        _obj({}),
        team_table,
    ),
    Tool(
        "best_xi",
        "What-if: the best XI of the season by one criterion and formation. criterion: balanced "
        "(default: defenders by what the team concedes with them, attackers by npxG + xA), "
        "goals, assists, xg, npxg_plus_xa_per90 or key_passes_per90. Leave criterion out unless "
        "the question names one ('by goals' -> goals).",
        _obj(
            {
                "criterion": {"type": "string", "enum": list(scenarios.CRITERIA)},
                "formation": {"type": "string", "enum": list(scenarios.FORMATIONS)},
                "min_minutes": {"type": "integer"},
            }
        ),
        best_xi,
    ),
    Tool(
        "fit_with_player",
        "What-if: players from OTHER teams whose passing would suit a team built around one "
        "player (they pass where he likes to receive). For 'who would fit next to Messi?'. "
        "An estimate, not a prediction.",
        _obj(
            {"player": {"type": "string"}, "position": POSITION, "top": {"type": "integer"}},
            ["player"],
        ),
        fit_with_player,
    ),
    Tool(
        "describe_tables",
        "Columns, types and descriptions of the given tables. Use it before run_sql.",
        _obj({"tables": {"type": "array", "items": {"type": "string"}}}, ["tables"]),
        describe_tables,
    ),
    Tool(
        "run_sql",
        "PLAN B: one DuckDB SELECT query (max 50 rows), only if no other tool fits.",
        _obj({"sql": {"type": "string"}}, ["sql"]),
        run_sql,
    ),
    Tool(
        "make_chart",
        "Bar chart from a SELECT query (only together with run_sql).",
        _obj(
            {
                "sql": {"type": "string"},
                "x": {"type": "string"},
                "y": {"type": "string"},
                "title": {"type": "string"},
            },
            ["sql", "x", "y", "title"],
        ),
        make_chart,
    ),
]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}


def call_tool(ctx: ToolContext, name: str, args: dict) -> dict:
    """Any failure goes back to the model as {'error': ...}."""
    if "_invalid_json" in args:
        return {"error": "The arguments were not valid JSON. Try again."}
    tool = TOOLS_BY_NAME.get(name)
    if tool is None:
        return {"error": f"Tool '{name}' does not exist. Use one of: {', '.join(TOOLS_BY_NAME)}"}
    try:
        return tool.handler(ctx, args)
    except (ToolError, QueryRejected) as exc:
        return {"error": str(exc)}
    except Exception as exc:  # noqa: BLE001 -- any failure goes back to the model as text
        return {"error": f"{type(exc).__name__}: {exc}"}
