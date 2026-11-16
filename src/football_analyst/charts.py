"""Gráficos. Siempre se dibujan con datos que salen de la base de datos, nunca del modelo."""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # sin ventana: solo guarda PNG
import matplotlib.pyplot as plt

SOURCE = "Datos: StatsBomb Open Data · La Liga 2015/16"
BLUE, GREY, GREEN = "#3b6ea8", "#9aa5b1", "#2f9e6e"


def _save(fig, out_dir: Path, title: str) -> str:
    fig.text(0.99, 0.01, SOURCE, ha="right", fontsize=7, color="gray")
    fig.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "grafico"
    path = out_dir / f"{slug}.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def bar_chart(
    labels: list[str], values: list[float], title: str, xlabel: str, out_dir: Path
) -> str:
    labels, values = labels[:20], values[:20]
    fig, ax = plt.subplots(figsize=(8, max(3, 0.45 * len(labels))))
    ax.barh(labels[::-1], values[::-1], color=BLUE)
    for i, v in enumerate(values[::-1]):
        ax.text(v, i, f" {v:g}", va="center", fontsize=8)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.spines[["top", "right"]].set_visible(False)
    return _save(fig, out_dir, title)


def form_chart(
    dates: list,
    form: list[float],
    goals: list[int],
    season_avg: float,
    title: str,
    out_dir: Path,
) -> str:
    """Línea de forma (xG sin penaltis + xA por 90, últimos 5 partidos) y goles por partido.

    Eje X = FECHA, no jornada: hay jornadas aplazadas que se jugaron meses después, y la forma
    se calcula en orden de fecha."""
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar(dates, goals, width=3, color=GREEN, alpha=0.35, label="goles en el partido")
    ax2 = ax.twinx()
    ax2.plot(dates, form, color=BLUE, marker="o", ms=3, label="forma (últimos 5)")
    ax2.axhline(season_avg, color=GREY, ls="--", lw=1, label="media de la temporada")
    ax.set_xlabel("fecha del partido")
    fig.autofmt_xdate()
    ax.set_ylabel("goles")
    ax2.set_ylabel("xG sin penaltis + xA por 90")
    ax.set_title(title)
    lines = ax.get_legend_handles_labels()[0] + ax2.get_legend_handles_labels()[0]
    names = ax.get_legend_handles_labels()[1] + ax2.get_legend_handles_labels()[1]
    ax.legend(lines, names, loc="upper left", fontsize=8)
    return _save(fig, out_dir, title)


def _pitch(ax) -> None:
    """Campo de 120x80 (coordenadas StatsBomb), atacando hacia la derecha."""
    ax.set_facecolor("#f4f7f2")
    lc = "#b9c4b4"
    ax.plot([0, 120, 120, 0, 0], [0, 0, 80, 80, 0], color=lc)
    ax.plot([60, 60], [0, 80], color=lc)
    ax.add_patch(plt.Circle((60, 40), 10, fill=False, color=lc))
    for x0, x1 in ((0, 18), (120, 102)):
        ax.plot([x0, x1, x1, x0], [18, 18, 62, 62], color=lc)
    ax.set_xlim(-2, 122)
    ax.set_ylim(82, -2)  # y de StatsBomb crece hacia abajo
    ax.set_aspect("equal")
    ax.axis("off")


def pass_network(nodes: list[dict], edges: list[dict], title: str, out_dir: Path) -> str:
    """nodes: {name, x, y, passes}; edges: {a, b, passes} (a y b son nombres de nodos)."""
    fig, ax = plt.subplots(figsize=(10, 7))
    _pitch(ax)
    pos = {n["name"]: (n["x"], n["y"]) for n in nodes}
    top = max((e["passes"] for e in edges), default=1)
    for e in edges:
        (x1, y1), (x2, y2) = pos[e["a"]], pos[e["b"]]
        ax.plot(
            [x1, x2],
            [y1, y2],
            color=BLUE,
            lw=0.5 + 7 * e["passes"] / top,
            alpha=0.25 + 0.6 * e["passes"] / top,
            zorder=1,
        )
    most = max((n["passes"] for n in nodes), default=1)
    for n in nodes:
        ax.scatter(
            n["x"],
            n["y"],
            s=150 + 900 * n["passes"] / most,
            color="white",
            edgecolor=BLUE,
            linewidth=2,
            zorder=2,
        )
        ax.text(n["x"], n["y"] + 5.5, n["name"].split()[-1], ha="center", fontsize=8, zorder=3)
    ax.set_title(title + "\n(posición media de sus pases; grosor = pases entre ellos)", fontsize=11)
    return _save(fig, out_dir, title)
