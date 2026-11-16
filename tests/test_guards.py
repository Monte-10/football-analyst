"""Guardarraíles deterministas: alcance de la pregunta y respaldo de cifras."""

import pytest

from football_analyst.grounding import unsupported_numbers
from football_analyst.scope import check_scope


@pytest.mark.parametrize(
    "question",
    [
        "¿Quién marcó más en 2024?",
        "¿Quién está en forma en la 24/25?",
        "¿Y en la Champions?",
        "¿Quién fue el mejor del Mundial?",
        "¿Qué tal la Premier?",
        "¿Quién ganó la Copa del Rey?",
    ],
)
def test_out_of_scope(question):
    assert check_scope(question) is not None


@pytest.mark.parametrize(
    "question",
    [
        "¿Qué pareja de centrales funciona mejor en el Atlético?",
        "¿Quién marcó más en la 2015/16?",
        "¿Quién llegó en mejor forma en 2016?",
        "Top 5 en xG por 90",
        "¿Quién llegó en mejor forma a la jornada 20?",
    ],
)
def test_in_scope(question):
    assert check_scope(question) is None


DATA = [
    {
        "rows": [["Diego Godín", "Stefan Savić", 11, 799.0, 10, 0, 1.2, 0.42, 0.78]],
        "notes": ["Pareja más utilizada: Diego Godín – José Giménez (1930 minutos juntos)."],
    }
]


@pytest.mark.parametrize(
    "answer",
    [
        "Godín y Savić: 0,42 xG en contra por 90 en 799 minutos (11 partidos), 0 goles.",
        "La pareja más usada jugó 1.930 minutos juntos.",  # punto de miles español
        "1. Godín – Savić: 0.42",  # el 1. es un número de lista
        "Concedieron un 42 % menos.",  # 0.42 expresado como porcentaje
        "En La Liga 2015/16, por 90 minutos.",
    ],
)
def test_supported_numbers(answer):
    assert unsupported_numbers(answer, DATA) == []


def test_invented_numbers_are_caught():
    assert unsupported_numbers("Concedieron 0,35 xG por 90 en 850 minutos.", DATA) == [
        "0,35",
        "850",
    ]


def test_derived_numbers_are_flagged_known_limitation():
    # 799 / 90 ≈ 9 es correcto, pero no aparece en los datos: preferimos el falso aviso.
    assert unsupported_numbers("Unos 9 partidos completos.", DATA) == ["9"]


def test_numbers_with_k_suffix():
    data = [{"rows": [[3302.0]]}]
    assert unsupported_numbers("Jugó 3,3k minutos.", data) == []  # 3302 ≈ 3,3k
    assert unsupported_numbers("Solo jugadores con mín. 2k mins.", data) == ["2k"]  # inventado
