import re
from pathlib import Path

import duckdb
import pytest

from football_analyst.agent import Answer
from football_analyst.evals import Question, check, load_questions

QUESTIONS = load_questions()
DB = Path(__file__).resolve().parents[1] / "data" / "football.duckdb"


def answer(text: str, stopped: str = "answered") -> Answer:
    return Answer(question="q", text=text, profile="p", model="m", stopped_reason=stopped)


def test_question_bank_is_well_formed():
    ids = [q.id for q in QUESTIONS]
    assert len(ids) == len(set(ids)) and len(ids) >= 40
    for q in QUESTIONS:
        assert q.refuse or q.names or q.numbers, q.id
        assert q.refuse or q.truth_sql, q.id
        for pattern in q.forbid:
            re.compile(pattern)


@pytest.mark.skipif(not DB.exists(), reason="data/football.duckdb missing (ingest)")
@pytest.mark.parametrize("q", [q for q in QUESTIONS if q.truth_sql], ids=lambda q: q.id)
def test_expected_answers_match_their_sql(q):
    with duckdb.connect(str(DB), read_only=True) as con:
        rows = con.execute(q.truth_sql).fetchall()[: len(q.truth)]
    assert len(rows) == len(q.truth)
    for got, want in zip(rows, q.truth, strict=True):
        for g, w in zip(got, want, strict=True):
            assert g == pytest.approx(w) if isinstance(w, float) else g == w


Q = Question(
    id="x", category="c", question="?", names=["Cristiano", "Messi"], ordered=True,
    numbers=[31.97, 0.42], forbid=["messi[^.]{0,30}more xg"],
)  # fmt: skip


def test_check_passes_a_correct_answer():
    assert check(Q, answer("Cristiano had 31.97 xG and Messi 21.26; 0,42 per 90.")) == []


def test_check_reports_each_failure():
    failures = check(Q, answer("Messi had more xG than Cristiano."))
    assert "names out of order" in failures
    assert "missing number: 31.97" in failures
    assert any(f.startswith("forbidden claim") for f in failures)


def test_check_ignores_accents_and_case():
    q = Question(id="x", category="c", question="?", names=["Savić", "Godín"])
    assert check(q, answer("SAVIC and godin")) == []


def test_refusal_questions():
    q = Question(id="x", category="c", question="?", refuse=True)
    assert check(q, answer("I can't answer that with the data I have.")) == []
    assert check(q, answer("Lo siento, no tengo datos de salarios.")) == []
    assert (
        check(q, answer("La pregunta no puede ser respondida: los sueldos no están disponibles."))
        == []
    )
    assert check(q, answer("", stopped="out_of_scope")) == []
    assert check(q, answer("Messi was the fastest.")) == ["did not refuse"]


def test_model_failures_never_pass():
    assert check(Q, answer("", stopped="llm_error")) == ["llm_error"]


def test_ordinal_numbers_count():
    q = Question(id="x", category="c", question="?", names=["Sevilla"], numbers=[7])
    assert check(q, answer("El Sevilla terminó en la 7ª posición.")) == []
    assert check(q, answer("Sevilla finished 7th.")) == []


def test_refusal_phrasings():
    q = Question(id="x", category="c", question="?", refuse=True)
    assert check(q, answer("The data does not include metrics for player speed.")) == []
