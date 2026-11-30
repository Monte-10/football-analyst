"""Turns record.py's frames into the demo video: keeps start → end, fast-forwards each model wait
to a few seconds, and encodes at 30 fps with fades. Usage: edit.py build/demo docs/demo.mp4"""

import itertools
import json
import subprocess
import sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
marks = json.loads((src / "marks.json").read_text())
frames = sorted((src / "frames").glob("*.jpg"))
ts = [float(f.stem.split("_")[1]) for f in frames]

start = next(m["t"] for m in marks if m["kind"] == "start") - 1.2  # the intro card fading in
end = next(m["t"] for m in marks if m["kind"] == "end")
spans = []  # (from, to, speed)
for a, b in itertools.pairwise(marks):
    if a["kind"] == "ff_start" and b["kind"] == "ff_end":
        spans.append((a["t"], b["t"], max(1.0, (b["t"] - a["t"]) / a["target"])))


def warp(t: float) -> float:
    """Output time for a recording time: real speed outside spans, faster inside them."""
    t = min(max(t, start), end)
    out = t - start
    for a, b, speed in spans:
        inside = min(max(t, a), b) - a
        out -= inside * (1 - 1 / speed)
    return out


lines = []
for i, f in enumerate(frames):
    nxt = ts[i + 1] if i + 1 < len(ts) else end
    d = warp(nxt) - warp(ts[i])
    if d > 0:
        lines += [f"file '{f.resolve()}'", f"duration {d:.6f}"]
lines.append(lines[-2])  # the concat demuxer ignores the last duration otherwise
listing = src / "frames.txt"
listing.write_text("\n".join(lines) + "\n")

total = warp(end)
for a, b, speed in spans:
    print(f"fast-forward {b - a:5.1f} s → {(b - a) / speed:4.1f} s (×{speed:.1f})")
print(f"video: {total:.1f} s")

dst.parent.mkdir(parents=True, exist_ok=True)
fade = f"fade=t=in:st=0:d=0.6,fade=t=out:st={total - 0.9:.2f}:d=0.9"
subprocess.run(
    ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
     "-vf", f"fps=30,scale=1920:1080:flags=lanczos,{fade},format=yuv420p",
     "-c:v", "libx264", "-preset", "slow", "-crf", "22",
     "-movflags", "+faststart", "-t", f"{total:.2f}", str(dst)],
    check=True,
)  # fmt: skip
print(dst)
