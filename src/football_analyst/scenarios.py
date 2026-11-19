"""What-if scenarios: a best XI by a stated criterion, and who would fit around a player."""

from __future__ import annotations

from .db import ReadOnlyDB

ROLES = {
    "GK": {"Goalkeeper"},
    "CB": {"Center Back", "Left Center Back", "Right Center Back"},
    "RB": {"Right Back", "Right Wing Back"},
    "LB": {"Left Back", "Left Wing Back"},
    "MF": {
        "Center Defensive Midfield", "Left Defensive Midfield", "Right Defensive Midfield",
        "Center Midfield", "Left Center Midfield", "Right Center Midfield",
        "Center Attacking Midfield", "Left Attacking Midfield", "Right Attacking Midfield",
    },
    "RM": {"Right Midfield", "Right Wing"},
    "LM": {"Left Midfield", "Left Wing"},
    "RW": {"Right Wing", "Right Midfield"},
    "LW": {"Left Wing", "Left Midfield"},
    "RWB": {"Right Wing Back", "Right Back", "Right Midfield"},
    "LWB": {"Left Wing Back", "Left Back", "Left Midfield"},
    "CF": {"Center Forward", "Left Center Forward", "Right Center Forward", "Secondary Striker"},
}  # fmt: skip
DEFENSIVE_ROLES = {"GK", "CB", "RB", "LB", "RWB", "LWB"}

# (role, x, y): x across the pitch 0-100 (left to right), y from own goal 0-100.
FORMATIONS = {
    "4-3-3": [
        ("GK", 50, 6), ("RB", 85, 26), ("CB", 62, 22), ("CB", 38, 22), ("LB", 15, 26),
        ("MF", 70, 50), ("MF", 50, 44), ("MF", 30, 50), ("RW", 82, 76), ("CF", 50, 84),
        ("LW", 18, 76),
    ],
    "4-4-2": [
        ("GK", 50, 6), ("RB", 85, 26), ("CB", 62, 22), ("CB", 38, 22), ("LB", 15, 26),
        ("RM", 85, 54), ("MF", 60, 48), ("MF", 40, 48), ("LM", 15, 54), ("CF", 60, 80),
        ("CF", 40, 80),
    ],
    "3-5-2": [
        ("GK", 50, 6), ("CB", 72, 22), ("CB", 50, 20), ("CB", 28, 22), ("RWB", 88, 50),
        ("MF", 68, 50), ("MF", 50, 44), ("MF", 32, 50), ("LWB", 12, 50), ("CF", 60, 80),
        ("CF", 40, 80),
    ],
}  # fmt: skip

CRITERIA = {  # name: (player_season column for outfield players, label)
    "balanced": ("npxg_plus_xa_per90", "balanced"),
    "goals": ("goals", "goals"),
    "assists": ("assists", "assists"),
    "xg": ("xg", "xG"),
    "npxg_plus_xa_per90": ("npxg_plus_xa_per90", "non-penalty xG + xA per 90"),
    "key_passes_per90": ("key_passes_per90", "key passes per 90"),
}
DEFENSIVE_LABEL = "team xG against per 90 with him on the pitch (lower is better)"


class ScenarioError(ValueError):
    pass


def best_xi(
    db: ReadOnlyDB, criterion: str = "balanced", formation: str = "4-3-3", min_minutes: int = 1500
) -> dict:
    if criterion not in CRITERIA:
        raise ScenarioError(f"Invalid criterion '{criterion}'. Use one of: {', '.join(CRITERIA)}")
    if formation not in FORMATIONS:
        raise ScenarioError(f"Invalid formation '{formation}'. Use one of: {', '.join(FORMATIONS)}")
    column, label = CRITERIA[criterion]
    res = db.query(
        f"SELECT s.player_id, s.player_name, s.team, s.main_position, s.minutes, s.{column} AS value, "
        "o.xg_against_per90 FROM player_season s "
        "JOIN player_on_pitch o USING (player_id, team) WHERE s.minutes >= ?",
        [min_minutes],
        max_rows=5000,
    )
    pool = [dict(zip(res.columns, r, strict=True)) for r in res.rows]
    picked: set[int] = set()
    slots = []
    for role, x, y in FORMATIONS[formation]:
        defensive = role == "GK" or (criterion == "balanced" and role in DEFENSIVE_ROLES)
        candidates = [
            p for p in pool if p["main_position"] in ROLES[role] and p["player_id"] not in picked
        ]
        if defensive:
            candidates.sort(key=lambda p: (p["xg_against_per90"], -p["minutes"]))
        else:
            candidates.sort(key=lambda p: (-(p["value"] or 0), -p["minutes"]))
        ranked = [
            {
                "player_id": p["player_id"],
                "player_name": p["player_name"],
                "team": p["team"],
                "position": p["main_position"],
                "minutes": p["minutes"],
                "value": p["xg_against_per90"] if defensive else p["value"],
            }
            for p in candidates[:3]
        ]
        if ranked:
            picked.add(ranked[0]["player_id"])
        slots.append(
            {
                "role": role,
                "x": x,
                "y": y,
                "metric": DEFENSIVE_LABEL if defensive else label,
                "player": ranked[0] if ranked else None,
                "alternatives": ranked[1:],
            }
        )
    notes = [
        (
            f"Best XI by {label}, {formation}, players with at least {min_minutes} minutes. An opinion "
            "built from one stated formula, not a fact."
        ),
        "Each player is placed by his most common position; nobody is picked twice.",
    ]
    if criterion == "balanced":
        notes.append(
            "Goalkeeper and defenders by team xG against per 90 while on the pitch (it also "
            "reflects their teammates); midfielders and forwards by non-penalty xG + xA per 90."
        )
    else:
        notes.append(f"Goalkeeper by {DEFENSIVE_LABEL}: {label} says nothing about goalkeepers.")
    return {
        "formation": formation,
        "criterion": criterion,
        "min_minutes": min_minutes,
        "slots": slots,
        "notes": notes,
    }


ZONE = 20  # 6 × 4 zones of 20 × 20 on a 120 × 80 pitch


def fit_with(
    db: ReadOnlyDB,
    player_id: int,
    top: int = 10,
    positions: list[str] | None = None,
    min_minutes: int = 900,
) -> dict:
    star = db.query(
        "SELECT player_name, team FROM player_season WHERE player_id = ? ORDER BY minutes DESC",
        [player_id],
    ).rows
    if not star:
        raise ScenarioError(f"Player {player_id} not found")
    name, team = star[0]
    zones = db.query(
        f"SELECT least(floor(end_x / {ZONE}), 5)::INT AS zx, least(floor(end_y / {ZONE}), 3)::INT AS zy, "
        "count(*) AS n FROM passes WHERE recipient_id = ? AND completed GROUP BY ALL",
        [player_id],
        max_rows=100,
    ).rows
    total = sum(n for _, _, n in zones)
    if not total:
        raise ScenarioError(f"{name} received no passes this season")
    share = {(zx, zy): n / total for zx, zy, n in zones}
    weights = " + ".join(
        f"{w:.6f} * count(*) FILTER (least(floor(p.end_x / {ZONE}), 5) = {zx} "
        f"AND least(floor(p.end_y / {ZONE}), 3) = {zy})"
        for (zx, zy), w in share.items()
    )
    allowed = sorted(positions or [])
    where = f"AND s.main_position IN ({', '.join('?' * len(allowed))})" if allowed else ""
    rows = db.query(
        "SELECT s.player_id, s.player_name, s.team, s.main_position AS position, s.minutes, "
        f"round(90.0 * ({weights}) / s.minutes, 2) AS fit_per90, "
        f"round(100.0 * ({weights}) / nullif(count(*), 0), 1) AS fit_share_pct "
        "FROM player_season s JOIN passes p ON p.player_id = s.player_id AND p.team = s.team "
        f"AND p.completed WHERE s.minutes >= ? AND s.player_id <> ? {where} "
        "GROUP BY s.player_id, s.player_name, s.team, s.main_position, s.minutes "
        "ORDER BY fit_per90 DESC",
        [min_minutes, player_id, *allowed],
        max_rows=5000,
    )
    ranked = [dict(zip(rows.columns, r, strict=True)) for r in rows.rows]
    return {
        "player": {"player_id": player_id, "player_name": name, "team": team},
        "zones": [
            {"zx": zx, "zy": zy, "share": round(w, 3)} for (zx, zy), w in sorted(share.items())
        ],
        "candidates": [r for r in ranked if r["team"] != team][:top],
        "current_teammates": [r for r in ranked if r["team"] == team][:5],
        "notes": [
            f"Where {name} received his {total} completed passes: the pitch split in 6 × 4 zones.",
            (
                f"fit_per90 = completed passes per 90 a player sends into those zones, weighted by how "
                f"often {name} receives there. fit_share_pct = share of his passes that go there."
            ),
            (
                "An estimate of style fit from where they pass, not a prediction: it does not know "
                "how they would play together. Volume also depends on how much their team has the ball."
            ),
        ],
    }
