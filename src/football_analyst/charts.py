"""Charts are drawn from database rows, never from model output."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt

SOURCE = "Data: StatsBomb Open Data · La Liga 2015/16"
BLUE, ORANGE, GREY = "#2a78d6", "#eb6834", "#898781"

# Transparent, mid-grey ink: the same PNG reads on the UI's light and dark themes.
plt.rcParams.update(
    {
        "text.color": GREY,
        "axes.labelcolor": GREY,
        "axes.edgecolor": "#c3c2b780",
        "axes.titlecolor": GREY,
        "axes.titleweight": "bold",
        "xtick.color": GREY,
        "ytick.color": GREY,
        "font.size": 9,
        "legend.frameon": False,
    }
)


def _save(fig, out_dir: Path, title: str) -> str:
    fig.text(0.99, 0.01, SOURCE, ha="right", fontsize=7, color=GREY)
    fig.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "chart"
    # Unique per call: a trace must keep pointing at the chart of its own answer.
    path = out_dir / f"{slug}-{uuid.uuid4().hex[:8]}.png"
    fig.savefig(path, dpi=120, transparent=True)
    plt.close(fig)
    return str(path)


def bar_chart(
    labels: list[str], values: list[float], title: str, xlabel: str, out_dir: Path
) -> str:
    labels, values = labels[:20], values[:20]
    fig, ax = plt.subplots(figsize=(8, 1.3 + 0.38 * len(labels)))
    ax.barh(labels[::-1], values[::-1], color=BLUE, height=0.6)
    for i, v in enumerate(values[::-1]):
        ax.text(v, i, f" {v:g}", va="center", fontsize=8)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.xaxis.grid(True, color="#c3c2b740", lw=0.6)
    ax.set_axisbelow(True)
    return _save(fig, out_dir, title)


def form_chart(
    dates: list,
    form: list[float],
    goals: list[int],
    season_avg: float,
    title: str,
    out_dir: Path,
) -> str:
    """X axis is the match date: some matchweeks were postponed. One axis: goals are markers."""
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(dates, form, color=BLUE, lw=2, label="form: non-penalty xG + xA per 90, last 5")
    scored = [(d, f, g) for d, f, g in zip(dates, form, goals, strict=True) if g]
    if scored:
        ax.scatter(
            [d for d, _, _ in scored],
            [f for _, f, _ in scored],
            s=[30 + 30 * g for _, _, g in scored],
            color=ORANGE,
            edgecolor="white",
            linewidth=0.8,
            zorder=3,
            label="match with goals (size = goals)",
        )
    ax.axhline(season_avg, color=GREY, lw=1, label=f"season average {season_avg:.2f}")
    ax.set_ylim(bottom=0)
    ax.set_ylabel("non-penalty xG + xA per 90")
    ax.spines[["top", "right"]].set_visible(False)
    fig.autofmt_xdate()
    ax.set_title(title)
    ax.legend(loc="upper left", fontsize=8)
    return _save(fig, out_dir, title)


def _pitch(ax) -> None:
    lc = "#9aa596"
    ax.plot([0, 120, 120, 0, 0], [0, 0, 80, 80, 0], color=lc)
    ax.plot([60, 60], [0, 80], color=lc)
    ax.add_patch(plt.Circle((60, 40), 10, fill=False, color=lc))
    for x0, x1 in ((0, 18), (120, 102)):
        ax.plot([x0, x1, x1, x0], [18, 18, 62, 62], color=lc)
    ax.set_xlim(-2, 122)
    ax.set_ylim(82, -2)  # StatsBomb's y axis points down
    ax.set_aspect("equal")
    ax.axis("off")


def pass_network(nodes: list[dict], edges: list[dict], title: str, out_dir: Path) -> str:
    """nodes: {name, x, y, passes}; edges: {a, b, passes}."""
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
            color=BLUE,
            edgecolor="white",
            linewidth=2,
            zorder=2,
        )
        label = ax.text(
            n["x"], n["y"] + 5.5, n["name"].split()[-1], ha="center", fontsize=8, zorder=3
        )
        label.set_path_effects([pe.withStroke(linewidth=2.5, foreground="#ffffff99")])
    ax.set_title(
        title + "\n(average position of their passes; line width = passes between them)",
        fontsize=11,
    )
    return _save(fig, out_dir, title)
