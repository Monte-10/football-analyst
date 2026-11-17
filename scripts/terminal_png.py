"""Turn terminal text into a PNG image (for the screenshots in docs/PROGRESS.md).

Usage:
  uv run football-analyst ask "..." | uv run python scripts/terminal_png.py "Title" docs/img/x.png

Colours: '$ ' = command (green), '--- ' = metadata (grey), lines with WARNING/Wrong (amber).
Uses the DejaVu Sans Mono font bundled with matplotlib: nothing else to install.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import matplotlib
from PIL import Image, ImageDraw, ImageFont

FONT = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSansMono.ttf"
FONT_BOLD = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSansMono-Bold.ttf"
BG, BAR, FG, MUTED = "#0f1720", "#1c2733", "#e6edf3", "#8b9bb0"
GREEN, AMBER, RED = "#3ddc97", "#ffc857", "#ff6b6b"


def render(text: str, title: str, out: Path, width_chars: int = 104, size: int = 20) -> Path:
    font = ImageFont.truetype(str(FONT), size)
    bold = ImageFont.truetype(str(FONT_BOLD), size)
    lines: list[str] = []
    for raw in text.rstrip().splitlines():
        lines += textwrap.wrap(raw, width_chars, subsequent_indent="  ") or [""]
    char_w = font.getlength("M")
    line_h = int(size * 1.45)
    w = int(char_w * width_chars + 60)
    h = 56 + line_h * len(lines) + 30
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 40], fill=BAR)
    for i, c in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        d.ellipse([16 + i * 24, 13, 30 + i * 24, 27], fill=c)
    d.text((100, 9), title, font=font, fill=MUTED)
    y = 56
    for ln in lines:
        color, fnt = FG, font
        if ln.startswith("$ "):
            color, fnt = GREEN, bold
        elif ln.startswith("--- "):
            color = MUTED
        elif any(
            k in ln
            for k in (
                "WARNING",
                "Wrong",
                "WRONG",
                "AVISO",
                "Incorrecto",
                "I can't answer",
                "No puedo responder",
            )
        ):
            color = AMBER
        elif ln.startswith(("FAILED", "Error", "ERROR")):
            color = RED
        d.text((30, y), ln, font=fnt, fill=color)
        y += line_h
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, optimize=True)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: ... | python scripts/terminal_png.py 'Title' output.png")
    print(render(sys.stdin.read(), sys.argv[1], Path(sys.argv[2])))
