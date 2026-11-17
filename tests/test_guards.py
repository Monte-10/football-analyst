"""Deterministic guardrails: question scope and number grounding (English and Spanish)."""

import pytest

from football_analyst.grounding import unsupported_numbers
from football_analyst.scope import check_scope


@pytest.mark.parametrize(
    "question",
    [
        "Who scored the most in 2024?",
        "Who is in form in 24/25?",
        "And in the Champions League?",
        "Who was the best player at the World Cup?",
        "What about the Premier League?",
        "Who won the King's Cup?",
        "¿Quién marcó más en 2024?",
        "¿Quién fue el mejor del Mundial?",
        "¿Quién ganó la Copa del Rey?",
    ],
)
def test_out_of_scope(question):
    assert check_scope(question) is not None


@pytest.mark.parametrize(
    "question",
    [
        "Which centre-back pair works best at Atlético?",
        "Who scored the most in 2015/16?",
        "Who finished 2016 in the best form?",
        "Top 5 in xG per 90",
        "Who was in the best form by matchweek 20?",
        "¿Qué pareja de centrales funciona mejor en el Atlético?",
    ],
)
def test_in_scope(question):
    assert check_scope(question) is None


DATA = [
    {
        "rows": [["Diego Godín", "Stefan Savić", 11, 799.0, 10, 0, 1.2, 0.42, 0.78]],
        "notes": ["Most used pair: Diego Godín – José Giménez (1930 minutes together)."],
    }
]


@pytest.mark.parametrize(
    "answer",
    [
        "Godín and Savić: 0.42 xG against per 90 in 799 minutes (11 matches), 0 goals.",
        "The most used pair played 1,930 minutes together.",  # English thousands separator
        "La pareja más usada jugó 1.930 minutos juntos.",  # Spanish thousands separator
        "Godín y Savić: 0,42 xG en contra por 90.",  # Spanish decimal comma
        "1. Godín – Savić: 0.42",  # that 1. is a list marker
        "They conceded 42% less.",  # 0.42 written as a percentage
        "In La Liga 2015/16, per 90 minutes.",
    ],
)
def test_supported_numbers(answer):
    assert unsupported_numbers(answer, DATA) == []


def test_invented_numbers_are_caught():
    assert unsupported_numbers("They conceded 0.35 xG per 90 in 850 minutes.", DATA) == [
        "0.35",
        "850",
    ]


def test_derived_numbers_are_flagged_known_limitation():
    # 799 / 90 ≈ 9 is correct, but it is not in the data: we prefer the false alarm.
    assert unsupported_numbers("About 9 full matches.", DATA) == ["9"]


def test_numbers_with_k_suffix():
    data = [{"rows": [[3302.0]]}]
    assert unsupported_numbers("He played 3.3k minutes.", data) == []  # 3302 ≈ 3.3k
    assert unsupported_numbers("Only players with at least 2k mins.", data) == ["2k"]  # invented
