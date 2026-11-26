from pathlib import Path

import pytest

from football_analyst.db import ReadOnlyDB
from football_analyst.tools import ToolContext, ToolError, call_tool, resolve_player, resolve_team

DB = Path(__file__).resolve().parents[1] / "data" / "football.duckdb"
pytestmark = pytest.mark.skipif(not DB.exists(), reason="data/football.duckdb missing (ingest)")


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    return ToolContext(ReadOnlyDB(DB), tmp_path_factory.mktemp("charts"))


@pytest.mark.parametrize(
    "name,team",
    [
        ("Atlético de Madrid", "Atlético Madrid"),
        ("atleti", "Atlético Madrid"),
        ("Barça", "Barcelona"),
        ("Real Madrid", "Real Madrid"),
        ("Deportivo", "RC Deportivo La Coruña"),
    ],
)
def test_resolve_team(ctx, name, team):
    assert resolve_team(ctx, name) == team


@pytest.mark.parametrize("name", ["Madrid", "Girona"])
def test_resolve_team_ambiguous_or_missing(ctx, name):
    with pytest.raises(ToolError):
        resolve_team(ctx, name)


def test_resolve_player(ctx):
    messi = resolve_player(ctx, "Messi")
    assert resolve_player(ctx, "Lionel Andrés Messi Cuccittini") == messi
    assert resolve_player(ctx, "Cristiano") == resolve_player(ctx, "Cristiano Ronaldo")
    with pytest.raises(ToolError, match="Luis Suárez.*Denis Suárez|Denis Suárez.*Luis Suárez"):
        resolve_player(ctx, "Suárez")  # ambiguous: returns candidates instead of guessing


def test_pair_chemistry_always_returns_context(ctx):
    r = call_tool(ctx, "pair_chemistry", {"team": "Atleti"})
    assert r["rows"][0][:2] == ["Diego Godín", "Stefan Savić"]
    assert "minutes_together" in r["columns"]
    assert "SMALL SAMPLE WARNING" in " ".join(r["notes"])
    s = r["summary"]
    assert s["best_pair"] == "Diego Godín – Stefan Savić"
    assert s["best_pair_goals_against"] == 0 and s["best_pair_small_sample"] is True
    assert s["most_used_pair"] == "Diego Godín – José Giménez"
    assert Path(r["chart"]).exists()


def test_pair_chemistry_accepts_spanish_position_names(ctx):
    r = call_tool(ctx, "pair_chemistry", {"team": "Atleti", "position": "central"})
    assert r["summary"]["best_pair"] == "Diego Godín – Stefan Savić"


def test_player_form_end_of_season(ctx):
    r = call_tool(ctx, "player_form", {})
    assert r["rows"][0][0] == "Luis Suárez" and r["rows"][0][4] == 14  # 14 goals in 5 matches


def test_player_form_single_player_is_in_date_order(ctx):
    r = call_tool(ctx, "player_form", {"player": "Luis Suárez"})
    dates = [row[-1] for row in r["rows"]]
    assert dates == sorted(dates)  # matchweek 16 (postponed) goes where it was played
    assert r["summary"]["last5_goals"] == 14


def test_rank_players_rejects_unknown_metric(ctx):
    error = call_tool(ctx, "rank_players", {"metric": "goals; DROP TABLE x"})["error"]
    assert "Invalid metric" in error


def test_team_table_has_tiebreak(ctx):
    rows = call_tool(ctx, "team_table", {})["rows"]
    assert [r[1] for r in rows[10:12]] == ["Las Palmas", "Valencia"]


def test_pass_network_top_link(ctx):
    r = call_tool(ctx, "pass_network", {"team": "Barcelona", "top": 1})
    assert set(r["rows"][0][:2]) == {"Jordi Alba", "Neymar"}


def test_rank_players_lists_every_tied_player(ctx):
    r = call_tool(ctx, "rank_players", {"metric": "assists", "top": 1})
    assert [row[0] for row in r["rows"]] == ["Luis Suárez", "Lionel Messi"]
    assert any(n.startswith("TIE") for n in r["notes"])


def test_player_stats_for_a_player_outside_the_top_rows(ctx):
    r = call_tool(ctx, "player_stats", {"player": "Neymar"})
    row = dict(zip(r["columns"], r["rows"][0], strict=True))
    assert row["goals"] == 24 and row["minutes"] == 3164


def test_pass_partners_keeps_each_direction_apart(ctx):
    r = call_tool(ctx, "pass_partners", {"player": "Messi"})
    assert r["passes_to"][0] == {"player": "Neymar", "passes": 236}
    assert r["passes_from"][0] == {"player": "Dani Alves", "passes": 367}


def test_pass_partners_counts_both_directions_for_connections(ctx):
    r = call_tool(ctx, "pass_partners", {"player": "Neymar"})
    assert r["summary"]["top_connection"] == "Jordi Alba"
    assert r["summary"]["top_connection_passes_both_ways"] == 828


def test_best_xi_tool_rejects_unknown_criteria(ctx):
    assert "Invalid criterion" in call_tool(ctx, "best_xi", {"criterion": "height"})["error"]


def test_fit_with_player_keeps_teammates_apart(ctx):
    r = call_tool(ctx, "fit_with_player", {"player": "Messi", "top": 3})
    assert all(c["team"] != "Barcelona" for c in r["candidates_from_other_teams"])
    assert r["current_teammates_for_reference"][0]["player_name"] == "Dani Alves"


def test_each_answer_keeps_its_own_chart(ctx):
    first = call_tool(ctx, "rank_players", {"metric": "goals", "top": 3})["chart"]
    second = call_tool(ctx, "rank_players", {"metric": "goals", "top": 3})["chart"]
    assert first != second and Path(first).exists() and Path(second).exists()
