"""Guardarraíl de alcance: detectar preguntas sobre datos que no tenemos ANTES de llamar al modelo.

Es determinista (expresiones regulares), cuesta 0 € y 0 segundos, y no depende de que el modelo
obedezca. Solo bloquea casos claros; lo dudoso pasa al agente, que también conoce el alcance.
"""

from __future__ import annotations

import re
import unicodedata

SEASON_YEARS = {2015, 2016}
SEASON_SHORT = {"15/16", "2015/16", "2015/2016", "15-16", "2015-16"}

# Competiciones que NO tenemos (en minúsculas y sin tildes).
OTHER_COMPETITIONS = {
    "premier": "la Premier League",
    "bundesliga": "la Bundesliga",
    "serie a": "la Serie A",
    "ligue 1": "la Ligue 1",
    "champions": "la Champions League",
    "europa league": "la Europa League",
    "copa del rey": "la Copa del Rey",
    "supercopa": "la Supercopa",
    "mundial": "el Mundial",
    "eurocopa": "la Eurocopa",
    "libertadores": "la Copa Libertadores",
    "mls": "la MLS",
    "segunda division": "la Segunda División",
}

AVAILABLE = "Solo tengo datos de La Liga 2015/16 (StatsBomb Open Data)."


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def check_scope(question: str) -> str | None:
    """Devuelve el motivo si la pregunta queda claramente fuera de los datos; si no, None."""
    q = _norm(question)
    for span in re.findall(r"\b(?:19|20)?\d{2}\s*[/-]\s*(?:19|20)?\d{2}\b", q):
        compact = re.sub(r"\s+", "", span)
        is_season = re.fullmatch(r"\d{2}[/-]\d{2}|\d{4}[/-]\d{2,4}", compact)
        if is_season and compact not in SEASON_SHORT:
            return f"Preguntas por la temporada {compact}. {AVAILABLE}"
    for year in re.findall(r"\b(19\d{2}|20\d{2})\b", q):
        if int(year) not in SEASON_YEARS:
            return f"Preguntas por {year}. {AVAILABLE}"
    for key, name in OTHER_COMPETITIONS.items():
        if re.search(rf"\b{re.escape(key)}\b", q):
            return f"Preguntas por {name}. {AVAILABLE}"
    return None
