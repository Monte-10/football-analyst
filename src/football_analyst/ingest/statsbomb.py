"""Descarga StatsBomb Open Data y lo carga en DuckDB.

StatsBomb publica sus datos abiertos como ficheros JSON en GitHub:
  data/matches/{competition_id}/{season_id}.json  -> partidos de una temporada
  data/events/{match_id}.json                     -> cada evento (pase, tiro...) de un partido
  data/lineups/{match_id}.json                    -> alineaciones, con minutos en cada posición

Los ficheros crudos se guardan en data/raw/statsbomb/ (fuera de git) y luego se cargan en
DuckDB con SQL (ver sql/statsbomb_model.sql). Licencia: hay que citar a StatsBomb como fuente.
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
    """Descarga url en dest si no existe ya. Devuelve True si ha descargado algo."""
    if dest.exists() and dest.stat().st_size > 0:
        return False
    resp = client.get(url)
    resp.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(resp.content)
    tmp.rename(dest)  # escritura atómica: nunca queda un JSON a medias
    return True


def download(competition_id: int, season_id: int, raw_dir: Path, workers: int = 6) -> list[int]:
    """Descarga partidos, eventos y alineaciones de una temporada. Devuelve los match_id."""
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
    print(f"{len(match_ids)} partidos; {sum(results)} ficheros nuevos de {len(jobs)}")
    return match_ids


def load(db_path: Path, raw_dir: Path, competition_id: int, season_id: int) -> None:
    """(Re)crea las tablas en DuckDB a partir de los JSON crudos."""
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
            print(f"  {table:<22} {n:>9} filas")
