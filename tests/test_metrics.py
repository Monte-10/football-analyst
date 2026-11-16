"""La capa de métricas contra la realidad (La Liga 2015/16) y contra invariantes.

Necesitan la base de datos real (`football-analyst ingest`); si no existe, se saltan.
"""

from pathlib import Path

import duckdb
import pytest

DB = Path(__file__).resolve().parents[1] / "data" / "football.duckdb"
pytestmark = pytest.mark.skipif(not DB.exists(), reason="falta data/football.duckdb (ingest)")


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(str(DB), read_only=True)
    yield c
    c.close()


def one(con, sql, *params):
    return con.execute(sql, list(params)).fetchall()[0][0]


# ------------------------------------------------------------------ hechos reales
def test_every_match_goals_add_up_to_the_final_score(con):
    # Incluye los goles en propia puerta: sin ellos, este test falla.
    wrong = one(
        con,
        """
        SELECT count(*) FROM matches m
        WHERE home_score <> (SELECT count(*) FROM goals g WHERE g.match_id = m.match_id AND g.team = m.home_team)
           OR away_score <> (SELECT count(*) FROM goals g WHERE g.match_id = m.match_id AND g.team = m.away_team)
    """,
    )
    assert wrong == 0


def test_final_table_top_three(con):
    rows = con.execute(
        "SELECT team, points, goals_for, goals_against FROM team_season ORDER BY position LIMIT 3"
    ).fetchall()
    assert rows == [
        ("Barcelona", 91, 112, 29),
        ("Real Madrid", 90, 110, 34),
        ("Atlético Madrid", 88, 63, 18),
    ]


REAL_TABLE_2015_16 = [
    "Barcelona", "Real Madrid", "Atlético Madrid", "Villarreal", "Athletic Club",
    "Celta Vigo", "Sevilla", "Málaga", "Real Sociedad", "Real Betis",
    "Las Palmas", "Valencia", "Espanyol", "Eibar", "RC Deportivo La Coruña",
    "Granada", "Sporting Gijón", "Rayo Vallecano", "Getafe", "Levante UD",
]  # fmt: skip


def test_full_table_order_uses_la_liga_head_to_head_tiebreak(con):
    # Las Palmas-Valencia (44), Espanyol-Eibar (43) y Granada-Sporting (39) empatan a puntos
    # y se ordenan por el enfrentamiento directo, no por la diferencia de goles general.
    order = [r[0] for r in con.execute("SELECT team FROM team_season ORDER BY position").fetchall()]
    assert order == REAL_TABLE_2015_16


@pytest.mark.parametrize(
    "name,goals", [("Luis Suárez", 40), ("Cristiano Ronaldo", 35), ("Lionel Messi", 26)]
)
def test_top_scorers(con, name, goals):
    assert one(con, "SELECT goals FROM player_season WHERE player_name = ?", name) == goals


# ------------------------------------------------------------------ invariantes
def test_metric_layer_does_not_multiply_rows(con):
    # Si hubiera fan-out, los totales agregados no cuadrarían con las tablas de detalle.
    assert one(con, "SELECT sum(goals) FROM player_season") == one(
        con, "SELECT count(*) FROM shots WHERE is_goal"
    )
    assisted_xg = one(con, "SELECT sum(xg) FROM shots WHERE key_pass_id IS NOT NULL")
    assert one(con, "SELECT sum(xa) FROM passes") == pytest.approx(assisted_xg, abs=1e-6)
    # player_season redondea cada fila a 2 decimales: la suma puede desviarse un poco.
    assert one(con, "SELECT sum(xa) FROM player_season") == pytest.approx(assisted_xg, abs=1.0)


def test_minutes_are_within_match_length(con):
    # Nadie juega más que la duración real del partido (máx. ~100 min con descuentos).
    assert one(con, "SELECT max(minutes) FROM player_appearances") <= 105
    assert one(con, "SELECT min(minutes) FROM player_appearances") >= 0


def test_pair_minutes_never_exceed_either_players_minutes(con):
    bad = one(
        con,
        """
        SELECT count(*) FROM pair_on_pitch p
        JOIN player_season a ON a.player_id = p.player_a_id AND a.team = p.team
        JOIN player_season b ON b.player_id = p.player_b_id AND b.team = p.team
        WHERE p.minutes_together > least(a.minutes, b.minutes) + 1
    """,
    )
    assert bad == 0


def test_team_goals_while_pair_on_pitch_never_exceed_team_total(con):
    bad = one(
        con,
        """
        SELECT count(*) FROM pair_on_pitch p JOIN team_season t USING (team)
        WHERE p.goals_for > t.goals_for OR p.goals_against > t.goals_against
    """,
    )
    assert bad == 0


def test_form_window_is_at_most_five_matches(con):
    assert one(con, "SELECT max(last5_matches) FROM player_form") == 5
    assert one(con, "SELECT count(*) FROM player_form WHERE is_latest") == one(
        con, "SELECT count(DISTINCT player_id) FROM player_match"
    )
