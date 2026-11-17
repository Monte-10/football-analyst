"""Prototype: a team's most repeated 2-pass chains on the pitch. Run with: uv run --with mplsoccer"""

import sys
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
from mplsoccer import Pitch

TEAM = sys.argv[1] if len(sys.argv) > 1 else "Barcelona"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/img/prototype-pass-sequences.png")
TOP = 3
COLORS = ["#e4572e", "#2e86ab", "#f3a712"]

SQL = """
WITH p AS (
    SELECT p.*, e.possession, e.event_index
    FROM passes p JOIN events e USING (match_id, event_id)
    WHERE p.team = ? AND p.pass_type IS NULL
), chain AS (
    SELECT *,
           lead(player_id) OVER w AS next_passer, lead(recipient_id) OVER w AS c_id,
           lead(completed) OVER w AS next_completed, lead(pass_type) OVER w AS next_type,
           lead(end_x) OVER w AS c_x, lead(end_y) OVER w AS c_y
    FROM p WINDOW w AS (PARTITION BY match_id, possession ORDER BY event_index)
)
SELECT player_id AS a_id, recipient_id AS b_id, c_id, x AS a_x, y AS a_y, end_x AS b_x,
       end_y AS b_y, c_x, c_y
FROM chain
WHERE completed AND next_completed AND next_passer = recipient_id AND next_type IS NULL
"""

con = duckdb.connect("data/football.duckdb", read_only=True)
rows = con.execute(SQL, [TEAM]).df()
names = dict(con.execute("SELECT player_id, player_name FROM players").fetchall())
top = rows.groupby(["a_id", "b_id", "c_id"]).size().sort_values(ascending=False).head(TOP)

pitch = Pitch(pitch_type="statsbomb", pitch_color="#1f2a24", line_color="#c7d1cc", linewidth=1)
fig, axs = pitch.draw(nrows=1, ncols=TOP, figsize=(18, 5.6))
fig.patch.set_facecolor("#141c18")

for ax, ((a, b, c), n), color in zip(axs, top.items(), COLORS, strict=False):
    seq = rows[(rows.a_id == a) & (rows.b_id == b) & (rows.c_id == c)]
    pitch.kdeplot(
        seq.b_x, seq.b_y, ax=ax, fill=True, levels=8, thresh=0.2, cmap="Greens", alpha=0.55
    )
    pitch.lines(seq.a_x, seq.a_y, seq.b_x, seq.b_y, ax=ax, color=color, alpha=0.25, lw=0.8)
    pitch.lines(seq.b_x, seq.b_y, seq.c_x, seq.c_y, ax=ax, color="white", alpha=0.15, lw=0.8)
    # Averaging directions cancels them out; show the real occurrence closest to the median.
    cols = ["a_x", "a_y", "b_x", "b_y", "c_x", "c_y"]
    ex = seq.loc[((seq[cols] - seq[cols].median()) ** 2).sum(axis=1).idxmin()]
    pitch.arrows(ex.a_x, ex.a_y, ex.b_x, ex.b_y, ax=ax, color=color, width=4, headwidth=4, zorder=3)
    pitch.arrows(
        ex.b_x, ex.b_y, ex.c_x, ex.c_y, ax=ax, color="white", width=4, headwidth=4, zorder=3
    )
    for (x, y), label, (dx, dy) in (
        ((ex.a_x, ex.a_y), f"1 {names[a].split()[-1]}", (-12, 12)),
        ((ex.b_x, ex.b_y), f"2 {names[b].split()[-1]}", (8, -12)),
        ((ex.c_x, ex.c_y), f"3 {names[c].split()[-1]}", (8, 12)),
    ):
        pitch.scatter(x, y, ax=ax, s=160, color="#141c18", edgecolors="white", lw=1.5, zorder=4)
        ax.annotate(
            label,
            (x, y),
            xytext=(dx, dy),
            textcoords="offset points",
            color="white",
            fontsize=11,
            fontweight="bold",
            zorder=5,
            ha="center",
        )
    ax.set_title(
        f"{names[a].split()[-1]} → {names[b].split()[-1]} → {names[c].split()[-1]}   ·   {n} times",
        color="white",
        fontsize=13,
        pad=8,
    )
    xs = seq[["a_x", "b_x", "c_x"]].stack()
    ys = seq[["a_y", "b_y", "c_y"]].stack()
    x0, x1 = xs.quantile(0.05) - 6, xs.quantile(0.95) + 6
    y0, y1 = ys.quantile(0.05) - 6, ys.quantile(0.95) + 6
    pad_x, pad_y = max(0, 50 - (x1 - x0)) / 2, max(0, 34 - (y1 - y0)) / 2
    x0, x1 = max(-2, x0 - pad_x), min(122, x1 + pad_x)
    y0, y1 = max(-2, y0 - pad_y), min(82, y1 + pad_y)
    ax.set_xlim(x0, x1)
    ax.set_ylim((y1, y0) if ax.get_ylim()[0] > ax.get_ylim()[1] else (y0, y1))

fig.suptitle(
    f"{TEAM}: most repeated passing chains, La Liga 2015/16 (open play)",
    color="white",
    fontsize=17,
    y=1.0,
)
fig.text(
    0.5,
    0.02,
    "Green area: where the middle player receives · Thin lines: every occurrence · "
    "Bold arrows: the most typical real example · Zoomed on the zone, attacking left to right · Data: StatsBomb Open Data",
    ha="center",
    color="#9fb0a6",
    fontsize=10,
)
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=130, bbox_inches="tight", facecolor=fig.get_facecolor())
print(OUT)
