"""Guardarraíl de respaldo: cada cifra de la respuesta tiene que salir de los datos.

Extrae los números de la respuesta del modelo y comprueba que aparecen en algún resultado de las
herramientas (o en la propia pregunta), admitiendo redondeos y el formato español (0,42 y 0.42;
1.930 como mil novecientos treinta). Lo que no aparezca se marca como "no respaldado".

Limitación conocida: una cifra derivada correcta (p. ej. "unos 9 partidos" = 799 min / 90) se
marca como no respaldada. Preferimos un falso aviso a una cifra inventada que pase sin control.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# Números que siempre se permiten: la unidad "por 90" y la temporada.
ALWAYS_OK = {90.0, 2015.0, 2016.0, 15.0, 16.0}

_NUM = re.compile(r"(?<![\w.,])[-+]?\d+(?:[.,]\d+)*(?:\s?[kKmM]\b)?(?![\w])")
_LIST_MARKER = re.compile(r"(?m)^\s*\d+[.)]\s+")


def _interpretations(token: str) -> set[float]:
    """'1.930' puede ser 1930 (miles, estilo español) o 1.93; '0,42' es 0.42; '2k' es 2000."""
    token = token.lstrip("+").strip()
    suffix = re.search(r"\s?([kKmM])$", token)
    if suffix:
        factor = 1e3 if suffix.group(1) in "kK" else 1e6
        return {v * factor for v in _interpretations(token[: suffix.start()])}
    out = set()
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", token):  # 1.930 / 12.345
        out.add(float(token.replace(".", "")))
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+", token):  # 1,930 (estilo inglés)
        out.add(float(token.replace(",", "")))
    try:
        out.add(float(token.replace(",", ".")))
    except ValueError:
        pass
    return out


def _decimals(token: str) -> int:
    m = re.search(r"[.,](\d+)\s?[kKmM]?$", token)
    return len(m.group(1)) if m and len(m.group(1)) != 3 else 0


def _scale(token: str) -> float:
    m = re.search(r"([kKmM])$", token)
    return 1.0 if not m else (1e3 if m.group(1) in "kK" else 1e6)


def numbers_in_text(text: str) -> list[str]:
    text = _LIST_MARKER.sub("", text)  # "1. Cristiano" -> el 1 es un número de lista
    text = re.sub(r"\b\d{4}/\d{2,4}\b", "", text)  # "2015/16"
    return _NUM.findall(text)


def numbers_in_data(obj) -> Iterable[float]:
    """Todos los números de una estructura (resultados de herramientas)."""
    if isinstance(obj, bool):
        return
    if isinstance(obj, int | float):
        yield float(obj)
    elif isinstance(obj, str):
        for tok in _NUM.findall(obj):
            yield from _interpretations(tok)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from numbers_in_data(v)
    elif isinstance(obj, list | tuple):
        for v in obj:
            yield from numbers_in_data(v)


def _supported(token: str, evidence: set[float]) -> bool:
    d = _decimals(token)
    tol = 0.5 * 10 ** (-d) * _scale(token) + 1e-9  # "3,3k" admite ±50
    for value in _interpretations(token):
        if abs(value) in ALWAYS_OK:
            return True
        for ev in evidence:
            if abs(ev - value) <= tol or abs(abs(ev) - abs(value)) <= tol:
                return True
            if 0 < abs(ev) <= 1 and abs(ev * 100 - value) <= max(tol, 0.5):  # 0.42 -> 42 %
                return True
    return False


def unsupported_numbers(answer: str, evidence_sources: list) -> list[str]:
    evidence = set(numbers_in_data(evidence_sources))
    return [tok for tok in numbers_in_text(answer) if not _supported(tok, evidence)]
