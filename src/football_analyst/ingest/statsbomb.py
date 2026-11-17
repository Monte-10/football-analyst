"""Download StatsBomb Open Data and load it into DuckDB.

StatsBomb publishes its open data as JSON files on GitHub:
  data/matches/{competition_id}/{season_id}.json  -> a season's matches
  data/events/{match_id}.json                     -> every event (pass, shot...) of a match
  data/lineups/{match_id}.json                    -> lineups, with minutes in each position

The raw files are stored in data/raw/statsbomb/ (outside git) and then loaded into DuckDB with
SQL (see sql/statsbomb_model.sql). License: StatsBomb must be credited as the data source.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import httpx

BASE_URL = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
SQL_MODEL = Path(__file__).resolve().parents[1] / "sql" / "statsbomb_model.sql"


def _download(client: httpx.Client, url: str, dest: Path) -> bool:
    """Download url into dest unless it already exists. Return True if something was downloaded."""
    if dest.exists() and dest.stat().st_size > 0:
        return False
    resp = client.get(url)
    resp.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(resp.content)
    tmp.rename(dest)  # atomic write: never a half-written JSON
    return True


def download(competition_id: int, season_id: int, raw_dir: Path, workers: int = 6) -> list[int]:
    """Download a season's matches, events and lineups. Return the match ids."""
    raw_dir = raw_dir / "statsbomb"
    matches_file = raw_dir / "matches" / f"{competition_id}_{season_id}.json"
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        _download(client, f"{BASE_URL}/matches/{competition_id}/{season_id}.json", matches_file)
        match_ids = [m["match_id"] for m in json.loads(matches_file.read_text())]

        jobs = []
        for mid in match_ids:
            for kind in ("events", "lineups"):
                jobs.append((f"{BASE_URL}/{kind}/{mid}.json", raw_dir / kind / f"{mid}.json"))

        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(lambda job: _download(client, *job), jobs))
    print(f"{len(match_ids)} matches; {sum(results)} new files out of {len(jobs)}")
    return match_ids


def load(db_path: Path, raw_dir: Path, competition_id: int, season_id: int) -> None:
    """(Re)create the DuckDB tables from the raw JSON files."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    sb = raw_dir / "statsbomb"
    params = {
        "matches_glob": str(sb / "matches" / f"{competition_id}_{season_id}.json"),
        "events_glob": str(sb / "events" / "*.json"),
        "lineups_glob": str(sb / "lineups" / "*.json"),
    }
    sql = SQL_MODEL.read_text()
    for key, value in params.items():
        sql = sql.replace("{" + key + "}", value.replace("'", "''"))
    with duckdb.connect(str(db_path)) as con:
        con.execute(sql)
        for (table,) in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main' "
            "ORDER BY table_name"
        ).fetchall():
            n = con.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
            print(f"  {table:<22} {n:>9} rows")
