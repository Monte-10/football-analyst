import json
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from football_analyst.llm import Profile, Reply
from football_analyst.web.app import create_app

DB = Path(__file__).resolve().parents[1] / "data" / "football.duckdb"
needs_db = pytest.mark.skipif(not DB.exists(), reason="data/football.duckdb missing (ingest)")


class FakeLLM:
    def __init__(self, text: str):
        self.text = text
        self.profile = Profile(name="fake", base_url="", model="fake-model")

    def chat(self, messages, tools=None):
        return Reply(content=self.text, tool_calls=[], raw_message={"role": "assistant"})

    def cost_usd(self, i, o):
        return 0.0


def events(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


@pytest.fixture
def tiny_db(tmp_path):
    path = tmp_path / "tiny.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute(
            "CREATE TABLE matches AS SELECT 'La Liga' AS competition, "
            "'2015/2016' AS season, 'Barcelona' AS home_team"
        )
    return path


def test_ask_streams_steps_then_the_answer_and_writes_a_trace(tiny_db, tmp_path):
    app = create_app(tiny_db, trace_dir=tmp_path / "traces", make_llm=lambda p: FakeLLM("Hello."))
    with TestClient(app) as client:
        r = client.post("/api/ask", json={"question": "Who scored the most?"})
    kinds = [e for e, _ in events(r.text)]
    assert kinds[0] == "start" and kinds[-1] == "answer" and "step" in kinds
    answer = events(r.text)[-1][1]
    assert answer["text"] == "Hello."
    trace = json.loads(next((tmp_path / "traces").glob("*.jsonl")).read_text())
    assert trace["trace_id"] == answer["trace_id"]


def test_ask_out_of_scope_answers_without_the_model(tiny_db, tmp_path):
    app = create_app(tiny_db, trace_dir=tmp_path, make_llm=lambda p: FakeLLM("never used"))
    with TestClient(app) as client:
        r = client.post("/api/ask", json={"question": "Who won the Premier League 2023/24?"})
    assert events(r.text)[-1][1]["stopped_reason"] == "out_of_scope"


def test_charts_only_serves_png_names(tiny_db, tmp_path):
    (tmp_path / "a.png").write_bytes(b"png")
    with TestClient(create_app(tiny_db, chart_dir=tmp_path)) as client:
        assert client.get("/api/charts/a.png").status_code == 200
        assert client.get("/api/charts/..%2Ftiny.duckdb").status_code == 404


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(DB)) as c:
        yield c


@needs_db
def test_league_table_has_twenty_teams_with_form(client):
    table = client.get("/api/teams").json()
    assert len(table) == 20 and table[0]["team"] == "Barcelona"
    assert len(table[0]["last5"]) == 5


@needs_db
def test_team_page_data(client):
    t = client.get("/api/teams/Atlético Madrid").json()
    assert t["season"]["points"] == 88
    assert t["centre_back_pairs"][0]["player_a_name"] == "Diego Godín"
    assert len(t["pass_network"]["nodes"]) == 11
    assert client.get("/api/teams/Nowhere FC").status_code == 404


@needs_db
def test_player_page_data(client):
    pid = client.get("/api/players", params={"q": "suarez", "team": "Barcelona"}).json()[0][
        "player_id"
    ]
    p = client.get(f"/api/players/{pid}").json()
    assert p["player"]["goals"] == 40 and p["player"]["position_group"] == "forward"
    goals = next(m for m in p["percentiles"]["metrics"] if m["metric"] == "goals_per90")
    assert goals["percentile"] == 100
    assert sum(s["is_goal"] for s in p["shots"]) == 40  # penalties included
    assert (
        p["partners"][0]["passes"]
        == p["partners"][0]["passes_to"] + p["partners"][0]["passes_from"]
    )


@needs_db
def test_compare_needs_two_to_four_players(client):
    assert client.get("/api/compare", params={"ids": "1"}).status_code == 422


def test_quality_summarises_a_run(tmp_path):
    from football_analyst.web.data import quality

    (tmp_path / "agent").mkdir()
    rows = [
        {"id": "q", "category": "c", "run": 1, "passed": i % 2 == 0, "failures": [], "answer": "",
         "stopped_reason": "answered", "total_ms": 1000 * (i + 1)}
        for i in range(10)
    ]  # fmt: skip
    (tmp_path / "agent" / "20261118-1934-local.json").write_text(json.dumps(rows))
    run = quality(tmp_path, tmp_path / "traces")["agent_runs"][0]
    assert run["passed"] == 5 and run["by_category"]["c"] == {"passed": 5, "total": 10}
    assert run["latency_p50_s"] < run["latency_p95_s"] == 10.0


@needs_db
def test_best_xi_by_goals(client):
    xi = client.get("/api/scenarios/best-xi", params={"criterion": "goals"}).json()
    by_role = {
        s["role"]: s["player"]["player_name"] for s in xi["slots"] if s["role"] in ("CF", "GK")
    }
    assert by_role == {"CF": "Luis Suárez", "GK": "Jan Oblak"}
    names = [s["player"]["player_id"] for s in xi["slots"]]
    assert len(names) == len(set(names)) == 11
    assert client.get("/api/scenarios/best-xi", params={"criterion": "height"}).status_code == 422


@needs_db
def test_fit_around_messi_excludes_his_team(client):
    fit = client.get("/api/scenarios/fit", params={"player_id": 5503, "group": "midfielder"}).json()
    assert fit["candidates"][0]["player_name"] == "Luka Modrić"
    assert all(c["team"] != "Barcelona" for c in fit["candidates"])
    assert abs(sum(z["share"] for z in fit["zones"]) - 1) < 0.01
