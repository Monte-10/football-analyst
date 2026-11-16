"""Herramientas del agente.

Dos niveles:
- ALTO NIVEL (rank_players, player_form, pair_chemistry, compare_players, pass_network,
  team_table): argumentos acotados (listas cerradas de métricas y posiciones), consultas escritas
  y probadas por nosotros, y SIEMPRE devuelven el contexto necesario (minutos, avisos de muestra
  pequeña) y un gráfico. El modelo solo elige la herramienta y los argumentos.
- BAJO NIVEL (run_sql, make_chart): plan B para preguntas que no encajan en ninguna.

Lección de la fase 1: un modelo pequeño no menciona un dato que no ha pedido. Si la herramienta
lo devuelve siempre, no puede olvidarlo.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import charts
from .db import QueryRejected, ReadOnlyDB


class ToolError(Exception):
    """Error que se devuelve al modelo como texto para que corrija la llamada."""


@dataclass
class ToolContext:
    db: ReadOnlyDB
    out_dir: Path
    queries: list[dict] = field(default_factory=list)
    charts: list[str] = field(default_factory=list)
    _teams: list[str] | None = None

    def sql(self, sql: str, params: list | None = None) -> tuple[list[str], list[tuple]]:
        """Consulta cuyo resultado ve el modelo (límite de filas normal) y queda registrada."""
        res = self.db.query(sql, params)
        self.queries.append({"sql": res.sql, "params": params or [], **res.as_dict()})
        return res.columns, res.rows

    def lookup(self, sql: str, params: list | None = None) -> list[tuple]:
        """Búsqueda interna (resolver nombres): sin el límite de 50 filas; no la ve el modelo."""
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


# ------------------------------------------------------------------ resolver nombres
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


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().strip()


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", _norm(text)) if t not in STOPWORDS}


def resolve_team(ctx: ToolContext, name: str) -> str:
    teams = ctx.teams()
    key = _norm(name)
    if key in TEAM_ALIASES:
        return TEAM_ALIASES[key]
    for t in teams:
        if _norm(t) == key:
            return t
    wanted = _tokens(name)
    matches = [t for t in teams if wanted and wanted <= _tokens(t)]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ToolError(
            f"Equipo '{name}' no encontrado en La Liga 2015/16. Equipos: {', '.join(teams)}"
        )
    raise ToolError(f"'{name}' es ambiguo: {', '.join(matches)}. Repite con el nombre exacto.")


def resolve_player(ctx: ToolContext, name: str) -> int:
    rows = ctx.lookup(
        "SELECT p.player_id, p.player_name, p.full_name, "
        "string_agg(s.team, ' / ') AS teams, sum(s.minutes) AS minutes "
        "FROM players p JOIN player_season s USING (player_id) "
        "GROUP BY ALL ORDER BY minutes DESC"
    )
    key = _norm(PLAYER_ALIASES.get(_norm(name), name))
    wanted = _tokens(key)
    exact = [r for r in rows if key in (_norm(r[1]), _norm(r[2]))]
    if len(exact) == 1:
        return exact[0][0]
    # Primero el nombre corto (Luis Suárez); el completo solo si no hay nada (Isco es
    # "Francisco Román Alarcón Suárez" y no queremos que salga al buscar "Suárez").
    found = [r for r in rows if wanted and wanted <= _tokens(r[1])]
    if not found:
        found = [r for r in rows if wanted and wanted <= _tokens(r[2])]
    if len(found) == 1:
        return found[0][0]
    if not found:
        raise ToolError(f"Jugador '{name}' no encontrado en La Liga 2015/16.")
    options = "; ".join(f"{r[1]} ({r[3]}, {r[4]:.0f} min)" for r in found[:8])
    raise ToolError(f"'{name}' es ambiguo. Candidatos: {options}. Repite con el nombre completo.")


# ------------------------------------------------------------------ posiciones
POSITION_GROUPS = ["central", "lateral", "centrocampista", "delantero", "portero"]


def position_group(position: str | None) -> str | None:
    p = position or ""
    if p == "Goalkeeper":
        return "portero"
    if "Center Back" in p:
        return "central"
    if p.endswith("Back"):  # Left/Right Back y Wing Backs
        return "lateral"
    if "Midfield" in p:
        return "centrocampista"
    if "Forward" in p or "Wing" in p or "Striker" in p:
        return "delantero"
    return None


def positions_in(ctx: ToolContext, group: str) -> list[str]:
    if group not in POSITION_GROUPS:
        raise ToolError(f"Posición '{group}' no válida. Usa una de: {', '.join(POSITION_GROUPS)}")
    rows = ctx.lookup("SELECT DISTINCT main_position FROM player_season")
    return [r[0] for r in rows if position_group(r[0]) == group]


POSITION_ES = {
    "Goalkeeper": "portero", "Center Back": "central", "Left Center Back": "central izquierdo",
    "Right Center Back": "central derecho", "Left Back": "lateral izquierdo",
    "Right Back": "lateral derecho", "Left Wing Back": "carrilero izquierdo",
    "Right Wing Back": "carrilero derecho", "Center Defensive Midfield": "mediocentro defensivo",
    "Left Defensive Midfield": "mediocentro defensivo",
    "Right Defensive Midfield": "mediocentro defensivo", "Center Midfield": "centrocampista",
    "Left Center Midfield": "interior izquierdo", "Right Center Midfield": "interior derecho",
    "Left Midfield": "centrocampista izquierdo", "Right Midfield": "centrocampista derecho",
    "Center Attacking Midfield": "mediapunta", "Left Attacking Midfield": "mediapunta",
    "Right Attacking Midfield": "mediapunta", "Left Wing": "extremo izquierdo",
    "Right Wing": "extremo derecho", "Center Forward": "delantero centro",
    "Left Center Forward": "delantero", "Right Center Forward": "delantero",
    "Secondary Striker": "segundo delantero",
}  # fmt: skip


def _es(position: str | None) -> str | None:
    """Las posiciones viajan en español: el modelo traducía 'Left Wing' como 'lateral'."""
    return POSITION_ES.get(position or "", position)


def _in_list(n: int) -> str:
    return ", ".join("?" * n)


def _table(columns: list[str], rows: list[tuple]) -> dict:
    return {"columns": columns, "rows": [list(r) for r in rows]}


# ------------------------------------------------------------------ rank_players
METRICS = {
    # métrica: (columna en player_season, etiqueta, ¿es por 90 o porcentaje?)
    "goals": ("goals", "goles", False),
    "assists": ("assists", "asistencias", False),
    "xg": ("xg", "xG", False),
    "non_penalty_xg": ("non_penalty_xg", "xG sin penaltis", False),
    "xa": ("xa", "xA", False),
    "shots": ("shots", "tiros", False),
    "key_passes": ("key_passes", "pases clave", False),
    "minutes": ("minutes", "minutos", False),
    "goals_per90": ("goals_per90", "goles por 90", True),
    "xg_per90": ("xg_per90", "xG por 90", True),
    "non_penalty_xg_per90": ("non_penalty_xg_per90", "xG sin penaltis por 90", True),
    "xa_per90": ("xa_per90", "xA por 90", True),
    "npxg_plus_xa_per90": ("npxg_plus_xa_per90", "xG sin penaltis + xA por 90", True),
    "goal_contributions_per90": ("goal_contributions_per90", "goles + asistencias por 90", True),
    "key_passes_per90": ("key_passes_per90", "pases clave por 90", True),
    "pass_completion_pct": ("pass_completion_pct", "% de pases completados", True),
}


def rank_players(ctx: ToolContext, args: dict) -> dict:
    metric = args.get("metric")
    if metric not in METRICS:
        raise ToolError(f"Métrica '{metric}' no válida. Usa una de: {', '.join(METRICS)}")
    column, label, rate = METRICS[metric]  # column sale de la lista cerrada: seguro en el SQL
    top = max(1, min(int(args.get("top") or 10), 20))
    min_minutes = args.get("min_minutes")
    min_minutes = int(min_minutes) if min_minutes is not None else (900 if rate else 0)
    where, params = ["minutes >= ?"], [min_minutes]
    notes = [f"Métrica: {label} (columna {column}). Temporada La Liga 2015/16."]
    if min_minutes:
        notes.append(f"Solo jugadores con al menos {min_minutes} minutos.")
    if args.get("team"):
        team = resolve_team(ctx, args["team"])
        where.append("team = ?")
        params.append(team)
        notes.append(f"Equipo: {team}.")
    if args.get("position"):
        pos = positions_in(ctx, args["position"])
        where.append(f"main_position IN ({_in_list(len(pos))})")
        params += pos
        notes.append(f"Posición: {args['position']}.")
    cols, rows = ctx.sql(
        f"SELECT player_name, team, main_position AS position, minutes, {column} AS {column} "
        f"FROM player_season WHERE {' AND '.join(where)} "
        f"ORDER BY {column} DESC NULLS LAST, minutes DESC LIMIT ?",
        params + [top],
    )
    chart = ctx.chart(
        charts.bar_chart(
            [r[0] for r in rows],
            [float(r[4] or 0) for r in rows],
            f"Top {len(rows)}: {label}",
            label,
            ctx.out_dir,
        )
    )
    rows = [(r[0], r[1], _es(r[2]), *r[3:]) for r in rows]
    return {**_table(cols, rows), "metric_label": label, "notes": notes, "chart": chart}


# ------------------------------------------------------------------ player_form
def player_form(ctx: ToolContext, args: dict) -> dict:
    matchweek = int(args.get("matchweek") or 38)
    notes = [
        (
            "Forma = xG sin penaltis + xA por 90 en los últimos 5 partidos JUGADOS por el "
            "jugador (last5_npxg_plus_xa_per90); form_vs_season > 0 = por encima de su media de "
            "la temporada."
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
            raise ToolError("Ese jugador no tiene partidos en la temporada.")
        upto = [r for r in rows if r[2] <= matchweek] or rows  # filas en orden de fecha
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
            notes.append(f"No jugó en las jornadas {missing}.")
        if last[6] < 5:
            notes.append(f"Ventana de solo {last[6]} partidos (inicio de temporada): poco fiable.")
        chart = ctx.chart(
            charts.form_chart(
                [r[12] for r in rows],
                [float(r[9] or 0) for r in rows],
                [r[4] for r in rows],
                float(rows[0][10] or 0),
                f"Forma de {last[0]} a lo largo de la temporada",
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
        f"Hasta la jornada {matchweek}; solo jugadores con al menos 300 minutos en "
        "esos 5 partidos que jugaron en la última o penúltima jornada."
    )
    chart = ctx.chart(
        charts.bar_chart(
            [r[0] for r in rows],
            [float(r[6] or 0) for r in rows],
            f"Mejor forma hasta la jornada {matchweek}",
            "xG sin penaltis + xA por 90 (últimos 5)",
            ctx.out_dir,
        )
    )
    return {**_table(cols, rows), "notes": notes, "chart": chart}


# ------------------------------------------------------------------ pair_chemistry
SMALL_SAMPLE_MIN = 900  # menos de ~10 partidos juntos


def pair_chemistry(ctx: ToolContext, args: dict) -> dict:
    team = resolve_team(ctx, args.get("team", ""))
    group = args.get("position") or "central"
    min_minutes = int(args.get("min_minutes") or 450)
    pos = positions_in(ctx, group)
    defensive = group in ("central", "lateral", "portero")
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
        f"Parejas de {group} del {team} con al menos {min_minutes} minutos juntos, ordenadas por "
        + (
            "xG en contra por 90 (menos es mejor)."
            if defensive
            else "diferencia de xG por 90 (más es mejor)."
        ),
        "Las cifras son del EQUIPO mientras los dos están a la vez en el campo.",
    ]
    if ctx_rows:
        ga, xga, xgf = ctx_rows[0]
        notes.append(
            f"Referencia del {team} en toda la temporada: {ga} goles en contra, "
            f"{xga} xG en contra y {xgf} xG a favor por partido."
        )
    if not rows:
        notes.append("Ninguna pareja llega a ese mínimo de minutos juntos; prueba a bajarlo.")
        return {**_table(cols, rows), "notes": notes}
    best, most_used = rows[0], max(rows, key=lambda r: r[3])
    metric_col = "xg_against_per90" if defensive else "xg_diff_per90"
    mi = cols.index(metric_col)
    # El resumen jerarquiza: primero la respuesta a la pregunta, luego el contexto.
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
                f"AVISO muestra pequeña: {r[0]} – {r[1]} solo {r[3]:.0f} minutos juntos "
                f"({r[2]} partidos)."
            )
    metric, label = (
        ("xg_against_per90", "xG en contra por 90 con los dos en el campo (menos es mejor)")
        if defensive
        else ("xg_diff_per90", "diferencia de xG por 90 con los dos en el campo")
    )
    idx = cols.index(metric)
    chart = ctx.chart(
        charts.bar_chart(
            [f"{r[0].split()[-1]} – {r[1].split()[-1]} ({r[3]:.0f} min)" for r in rows],
            [float(r[idx]) for r in rows],
            f"Parejas de {group} del {team}",
            label,
            ctx.out_dir,
        )
    )
    return {**_table(cols, rows), "summary": summary, "notes": notes, "chart": chart}


# ------------------------------------------------------------------ compare_players
def compare_players(ctx: ToolContext, args: dict) -> dict:
    names = args.get("players") or []
    if not 2 <= len(names) <= 4:
        raise ToolError("Pasa entre 2 y 4 jugadores en 'players'.")
    ids = [resolve_player(ctx, n) for n in names]
    cols, rows = ctx.sql(
        "SELECT player_name, team, main_position AS position, matches_played, minutes, goals, "
        "assists, xg, "
        "xa, goals_per90, xg_per90, non_penalty_xg_per90, xa_per90, npxg_plus_xa_per90, "
        "key_passes_per90, pass_completion_pct "
        f"FROM player_season WHERE player_id IN ({_in_list(len(ids))}) ORDER BY minutes DESC",
        ids,
    )
    notes = [
        (
            "Totales y métricas por 90 de La Liga 2015/16. Compara con cuidado jugadores de "
            "posiciones distintas o con muchos menos minutos."
        )
    ]
    chart = ctx.chart(
        charts.bar_chart(
            [r[0] for r in rows],
            [float(r[13] or 0) for r in rows],
            "Comparativa: " + " vs ".join(r[0] for r in rows),
            "xG sin penaltis + xA por 90",
            ctx.out_dir,
        )
    )
    rows = [(r[0], r[1], _es(r[2]), *r[3:]) for r in rows]
    labels = {
        "goals_per90": "goles reales por 90",
        "xg_per90": "xG por 90 (con penaltis)",
        "non_penalty_xg_per90": "xG sin penaltis por 90",
        "xa_per90": "xA por 90",
        "npxg_plus_xa_per90": "xG sin penaltis + xA por 90 (esperado, NO goles + asistencias)",
        "key_passes_per90": "pases que acaban en tiro, por 90",
    }
    return {**_table(cols, rows), "metric_labels": labels, "notes": notes, "chart": chart}


# ------------------------------------------------------------------ pass_network
def pass_network(ctx: ToolContext, args: dict) -> dict:
    team = resolve_team(ctx, args.get("team", ""))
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
    chart = ctx.chart(
        charts.pass_network(
            [{"name": n[1], "x": n[3], "y": n[4], "passes": n[5]} for n in nodes],
            [{"a": a, "b": b, "passes": p} for a, b, p in links],
            f"Red de pases del {team}",
            ctx.out_dir,
        )
    )
    top = max(1, min(int(args.get("top") or 10), 25))
    return {
        **_table(cols, links[:top]),
        "players": [{"player": n[1], "minutes": n[2], "passes": n[5]} for n in nodes],
        "notes": [
            (
                f"Los 11 jugadores con más minutos del {team}; pases completados entre cada "
                "pareja en los dos sentidos, toda la temporada."
            )
        ],
        "chart": chart,
    }


# ------------------------------------------------------------------ team_table
def team_table(ctx: ToolContext, args: dict) -> dict:
    cols, rows = ctx.sql(
        "SELECT position, team, points, wins, draws, losses, goals_for, goals_against, "
        "goal_difference, xg_for, xg_against FROM team_season ORDER BY position"
    )
    return {
        **_table(cols, rows),
        "notes": [
            (
                "Clasificación final de La Liga 2015/16 con el desempate oficial "
                "(enfrentamiento directo entre empatados a puntos)."
            )
        ],
    }


# ------------------------------------------------------------------ bajo nivel
def run_sql(ctx: ToolContext, args: dict) -> dict:
    cols, rows = ctx.sql(args.get("sql", ""))
    out = _table(cols, rows)
    if len(rows) >= ctx.db.max_rows:
        out["notes"] = [f"Resultado recortado a {ctx.db.max_rows} filas: agrega o filtra más."]
    return out


def make_chart(ctx: ToolContext, args: dict) -> dict:
    cols, rows = ctx.sql(args.get("sql", ""))
    x, y = args.get("x"), args.get("y")
    if x not in cols or y not in cols:
        raise ToolError(f"Las columnas x/y deben estar en el resultado: {cols}")
    xi, yi = cols.index(x), cols.index(y)
    path = ctx.chart(
        charts.bar_chart(
            [str(r[xi]) for r in rows],
            [float(r[yi] or 0) for r in rows],
            args.get("title") or "Gráfico",
            y,
            ctx.out_dir,
        )
    )
    return {"chart": path, "bars": min(len(rows), 20)}


def describe_tables(ctx: ToolContext, args: dict) -> dict:
    names = args.get("tables") or []
    text = ctx.db.schema_description(only=names)
    if not text:
        raise ToolError("Ninguna de esas tablas existe. Mira la lista de tablas del prompt.")
    return {"schema": text}


# ------------------------------------------------------------------ registro
def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


TEAM = {"type": "string", "description": "Equipo, p. ej. 'Atlético Madrid' o 'Barcelona'."}
POSITION = {"type": "string", "enum": POSITION_GROUPS}

TOOLS: list[Tool] = [
    Tool(
        "rank_players",
        "Ranking de jugadores de la temporada por una métrica (totales o por 90). Para "
        "'¿quién marcó más?', '¿quién genera más xG por 90?', 'mejores asistentes'...",
        _obj(
            {
                "metric": {"type": "string", "enum": list(METRICS)},
                "top": {"type": "integer", "description": "Cuántos (por defecto 10)."},
                "min_minutes": {
                    "type": "integer",
                    "description": "Mínimo de minutos (por defecto 900 en métricas "
                    "por 90, 0 en totales).",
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
        "Forma reciente (últimos 5 partidos). Con 'player': su evolución jornada a jornada. "
        "Sin 'player': quién está en mejor forma. Para 'en forma', 'racha', 'al final de la "
        "temporada'. Por defecto, al final de la temporada (jornada 38).",
        _obj(
            {
                "player": {"type": "string"},
                "matchweek": {"type": "integer", "description": "Hasta qué jornada (1-38)."},
                "top": {"type": "integer"},
                "team": TEAM,
            }
        ),
        player_form,
    ),
    Tool(
        "pair_chemistry",
        "Qué pareja de jugadores de un equipo funciona mejor cuando coinciden en el campo "
        "(goles y xG del equipo a favor y en contra mientras los dos juegan). Para "
        "'¿qué pareja de centrales funciona mejor?', 'química', 'cuando juegan juntos'.",
        _obj(
            {
                "team": TEAM,
                "position": POSITION,
                "min_minutes": {
                    "type": "integer",
                    "description": "Mínimo de minutos juntos (por defecto 450).",
                },
            },
            ["team"],
        ),
        pair_chemistry,
    ),
    Tool(
        "compare_players",
        "Compara de 2 a 4 jugadores con las mismas métricas (totales y por 90).",
        _obj({"players": {"type": "array", "items": {"type": "string"}}}, ["players"]),
        compare_players,
    ),
    Tool(
        "pass_network",
        "Red de pases de un equipo: quién se pasa más el balón con quién y la posición media "
        "de cada jugador. Para 'química en el pase', '¿con quién conecta X?'.",
        _obj({"team": TEAM, "top": {"type": "integer"}}, ["team"]),
        pass_network,
    ),
    Tool(
        "team_table", "Clasificación final de La Liga 2015/16 con goles y xG.", _obj({}), team_table
    ),
    Tool(
        "describe_tables",
        "Columnas, tipos y descripción de las tablas indicadas. Úsala antes de run_sql.",
        _obj({"tables": {"type": "array", "items": {"type": "string"}}}, ["tables"]),
        describe_tables,
    ),
    Tool(
        "run_sql",
        "PLAN B: una consulta SELECT de DuckDB (máx. 50 filas) solo si ninguna otra herramienta "
        "sirve.",
        _obj({"sql": {"type": "string"}}, ["sql"]),
        run_sql,
    ),
    Tool(
        "make_chart",
        "Gráfico de barras a partir de una consulta SELECT (solo junto a run_sql).",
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
    """Ejecuta una herramienta. Cualquier fallo vuelve al modelo como {'error': ...}."""
    if "_invalid_json" in args:
        return {"error": "Los argumentos no eran JSON válido. Vuelve a intentarlo."}
    tool = TOOLS_BY_NAME.get(name)
    if tool is None:
        return {"error": f"La herramienta '{name}' no existe. Usa: {', '.join(TOOLS_BY_NAME)}"}
    try:
        return tool.handler(ctx, args)
    except (ToolError, QueryRejected) as exc:
        return {"error": str(exc)}
    except Exception as exc:  # noqa: BLE001 -- cualquier fallo vuelve al modelo como texto
        return {"error": f"{type(exc).__name__}: {exc}"}
