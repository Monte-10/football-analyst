"""Scope guardrail: detect questions about data we do not have BEFORE calling the model.

It is deterministic (regular expressions), costs nothing and takes no time, and does not depend
on the model behaving. It only blocks clear cases; anything doubtful goes to the agent, which also
knows the scope. It understands English and Spanish questions.
"""

from __future__ import annotations

import re
import unicodedata

SEASON_YEARS = {2015, 2016}
SEASON_SHORT = {"15/16", "2015/16", "2015/2016", "15-16", "2015-16"}

# Competitions we do NOT have (lowercase, no accents), in English and Spanish.
OTHER_COMPETITIONS = {
    "premier": "the Premier League",
    "bundesliga": "the Bundesliga",
    "serie a": "Serie A",
    "ligue 1": "Ligue 1",
    "champions": "the Champions League",
    "europa league": "the Europa League",
    "copa del rey": "the Copa del Rey",
    "kings cup": "the Copa del Rey",
    "supercopa": "the Supercopa",
    "world cup": "the World Cup",
    "mundial": "the World Cup",
    "eurocopa": "the European Championship",
    "copa america": "the Copa América",
    "libertadores": "the Copa Libertadores",
    "mls": "MLS",
    "segunda division": "Segunda División",
}

AVAILABLE = "I only have data for La Liga 2015/16 (StatsBomb Open Data)."


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def check_scope(question: str) -> str | None:
    """Return the reason if the question is clearly outside the data; otherwise None."""
    q = _norm(question).replace("'", "")
    for span in re.findall(r"\b(?:19|20)?\d{2}\s*[/-]\s*(?:19|20)?\d{2}\b", q):
        compact = re.sub(r"\s+", "", span)
        is_season = re.fullmatch(r"\d{2}[/-]\d{2}|\d{4}[/-]\d{2,4}", compact)
        if is_season and compact not in SEASON_SHORT:
            return f"The question is about the {compact} season. {AVAILABLE}"
    for year in re.findall(r"\b(19\d{2}|20\d{2})\b", q):
        if int(year) not in SEASON_YEARS:
            return f"The question is about {year}. {AVAILABLE}"
    for key, name in OTHER_COMPETITIONS.items():
        if re.search(rf"\b{re.escape(key)}\b", q):
            return f"The question is about {name}. {AVAILABLE}"
    return None
