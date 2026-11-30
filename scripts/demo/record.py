"""Records the demo: drives the real app in headless Chrome and saves screencast frames plus
markers (fast-forward and cut spans) for edit.py. The model answers live; nothing is mocked."""

import argparse
import asyncio
import base64
import json
import random
import shutil
import time
from pathlib import Path

from playwright.async_api import Locator, Page, async_playwright

HERE = Path(__file__).resolve().parent
W, H = 1440, 810  # CSS pixels; device scale 4/3 gives 1920 × 1080 frames

INTRO = """
<div class="eyebrow">AI agent · tools · guardrails · evals</div>
<h1>Football Analyst</h1>
<p>Ask football questions in plain language. Get answers built from real data,
with the chart, the SQL and a trace of every step.</p>
<div class="tags"><span>La Liga 2015/16 · StatsBomb Open Data</span><span>qwen3 8B, local via Ollama</span>
<span>$0 per question</span><span>English &amp; Spanish</span></div>"""

OUTRO = """
<div class="eyebrow">Football Analyst</div>
<h1>An agent you can check</h1>
<p>Tools instead of memory · guardrails on every answer · 53 evaluated questions · a trace for each one</p>
<div class="tags"><span>Python · DuckDB</span><span>Ollama · qwen3 8B</span><span>FastAPI · React</span>
<span>LLM judge, calibrated by hand</span></div>
<div class="url">github.com/Monte-10/football-analyst</div>"""


class Recorder:
    def __init__(self, page: Page, frames: Path):
        self.page = page
        self.frames = frames
        self.marks: list[dict] = []
        self.n = 0
        self.x, self.y = W / 2, H / 2

    def mark(self, kind: str, **extra) -> None:
        self.marks.append({"t": time.time(), "kind": kind, **extra})

    async def on_frame(self, cdp, e: dict) -> None:
        ts = e["metadata"]["timestamp"]
        (self.frames / f"{self.n:06d}_{ts:.6f}.jpg").write_bytes(base64.b64decode(e["data"]))
        self.n += 1
        await cdp.send("Page.screencastFrameAck", {"sessionId": e["sessionId"]})

    async def js(self, code: str, *args):
        return await self.page.evaluate(code, *args)

    async def cap(self, title: str | None, sub: str | None = None, hold: float = 0) -> None:
        await self.js("([t, s]) => window.__cap(t, s)", [title, sub])
        await asyncio.sleep(hold)

    async def card(self, html: str | None, hold: float = 0) -> None:
        await self.js("(h) => window.__card(h)", html)
        await asyncio.sleep(hold)

    async def spot(self, selector: str | None, hold: float = 0) -> None:
        await self.js("(s) => window.__spot(s)", selector)
        await asyncio.sleep(hold)

    async def move(self, x: float, y: float, duration: float = 0.7) -> None:
        steps = max(8, int(duration * 60))
        x0, y0 = self.x, self.y
        for i in range(1, steps + 1):
            k = i / steps
            k = k * k * (3 - 2 * k)  # ease in-out
            await self.page.mouse.move(x0 + (x - x0) * k, y0 + (y - y0) * k)
            await asyncio.sleep(duration / steps)
        self.x, self.y = x, y

    async def move_to(
        self, loc: Locator, duration: float = 0.7, dx: float = 0, dy: float = 0
    ) -> None:
        await loc.scroll_into_view_if_needed()
        box = await loc.bounding_box()
        assert box, f"not visible: {loc}"
        await self.move(
            box["x"] + box["width"] / 2 + dx, box["y"] + box["height"] / 2 + dy, duration
        )

    async def click(self, loc: Locator, duration: float = 0.7, pause: float = 0.25) -> None:
        await self.move_to(loc, duration)
        await asyncio.sleep(pause)
        await self.page.mouse.down()
        await asyncio.sleep(0.08)
        await self.page.mouse.up()

    async def type(self, text: str) -> None:
        for ch in text:
            await self.page.keyboard.type(ch)
            delay = random.uniform(0.035, 0.085)
            if ch in " ,?¿":
                delay += random.uniform(0.03, 0.09)
            await asyncio.sleep(delay)

    async def scroll(self, y: float, wait: float = 1.0) -> None:
        await self.js("(y) => window.scrollTo({top: y, behavior: 'smooth'})", y)
        await asyncio.sleep(wait)

    async def scroll_into(self, selector: str, block: str = "start", wait: float = 1.0) -> None:
        await self.js(
            "([s, b]) => document.querySelector(s)?.scrollIntoView({behavior: 'smooth', block: b})",
            [selector, block],
        )
        await asyncio.sleep(wait)

    async def answers(self) -> int:
        return await self.js(
            "() => document.querySelectorAll('article a[href*=\"/quality?trace=\"]').length"
        )

    async def ask(self, question: str, ff_label: str | None, target_s: float = 5.0) -> None:
        """Types a question and waits for the answer; the wait is fast-forwarded in the edit."""
        before = await self.answers()
        await self.click(self.page.locator("form input"))
        await asyncio.sleep(0.3)
        await self.type(question)
        await asyncio.sleep(0.5)
        await self.page.keyboard.press("Enter")
        if ff_label:
            await asyncio.sleep(1.8)
            self.mark("ff_start", target=target_s)
            await self.js("(l) => window.__ff(l)", ff_label)
        await self.page.wait_for_function(
            f"() => document.querySelectorAll('article a[href*=\"/quality?trace=\"]').length > {before}",
            timeout=300_000,
        )
        if ff_label:
            await self.js("() => window.__ff(null)")
            await asyncio.sleep(0.4)
            self.mark("ff_end")

    async def nav(self, name: str) -> None:
        await self.click(self.page.get_by_role("link", name=name, exact=True).first)
        await asyncio.sleep(0.4)
        await self.scroll(0, 0.3)


def team_dot(page: Page, short: str) -> Locator:
    return (
        page.locator("svg[role=img] g", has=page.locator("text", has_text=short))
        .locator("circle")
        .nth(1)
    )


async def scenes(r: Recorder, base: str) -> None:
    page = r.page
    await page.goto(f"{base}/?lang=en&theme=dark")
    await page.wait_for_selector("svg[role=img] text")
    await r.card(INTRO)
    await asyncio.sleep(0.8)
    r.mark("start")
    await asyncio.sleep(5.5)
    await r.card(None, 1.0)

    # 1. Overview
    await r.cap(
        "La Liga 2015/16, built from 1.3 million StatsBomb events",
        "Every match, pass and shot in a local DuckDB database",
        0.6,
    )
    for team, wait in [("BAR", 1.4), ("RMA", 1.2), ("ATM", 1.4)]:
        await r.move_to(team_dot(page, team), 0.9)
        await asyncio.sleep(wait)

    # 2. Team
    await r.cap("Click a team: xG trend, passing network, centre-back pairs")
    await page.mouse.down()
    await page.mouse.up()
    await page.wait_for_selector("#pairs")
    await asyncio.sleep(2.0)
    await r.scroll(620, 2.4)
    await r.scroll_into("#pairs", "center", 2.8)

    # 3. Ask in English
    await r.cap(None)
    await r.nav("Ask the analyst")
    await r.cap(
        "Ask in plain English",
        "A local 8B model (qwen3 via Ollama) on a laptop: $0, nothing leaves the machine",
    )
    await r.ask(
        "Which centre-back pair works best at Atlético Madrid?",
        "Fast-forward · the model is reasoning",
    )
    await r.cap(
        "The model picks a <b>tool</b>; the database does the maths",
        "Every number in the answer is checked against the data before it is shown",
        3.2,
    )
    await r.scroll_into("article:last-of-type img", "center", 2.6)
    await r.cap("…and the SQL behind it is one click away")
    await r.click(page.locator("article details summary").last)
    await asyncio.sleep(0.6)
    await r.scroll_into("article:last-of-type details pre", "center", 3.4)

    # 4. Spanish
    await r.scroll(0, 0.8)
    await r.cap("Or in Spanish: the interface and the answer switch language")
    await r.click(page.locator("header button", has_text="Español"))
    await asyncio.sleep(1.0)
    await r.ask(
        "¿Con quién conectaba más Neymar en el pase?", "Avance rápido · el modelo está razonando"
    )
    await asyncio.sleep(1.2)
    await r.scroll_into("article:last-of-type", "start", 3.6)

    # 5. Guardrail
    await r.scroll(0, 0.8)
    await r.click(page.locator("header button", has_text="English"))
    await asyncio.sleep(0.8)
    await r.cap(
        "<b>Guardrail:</b> out-of-scope questions never reach the model",
        "Another season or competition is refused at once, instead of a confident guess",
    )
    await r.ask("Who scored the most in the Premier League 2023/24?", None)
    await asyncio.sleep(3.2)

    # 6. What-if through the agent
    await r.cap("What-if questions, like a sporting director would ask them")
    await r.ask(
        "Which midfielders would fit best in a team built around Messi?",
        "Fast-forward · the model is reasoning",
    )
    await r.cap(
        "An estimate that says it is one",
        "Ranked by passes into the zones where Messi receives the ball",
        3.0,
    )
    await r.scroll_into("article:last-of-type", "start", 3.0)

    # 7. What-if page
    await r.cap(None)
    await r.nav("What if…")
    await r.cap(
        "The ideal XI of the season, by any criterion",
        "An opinion with a visible formula: the criterion is always on screen",
    )
    await asyncio.sleep(1.2)
    crit = page.locator("select").nth(1)
    await r.move_to(crit, 0.8)
    await crit.select_option("goals")
    await asyncio.sleep(2.0)
    await r.scroll_into("svg[viewBox='-2 -2 84 124']", "center", 1.2)
    for name in ["Suárez", "Messi", "Ronaldo"]:
        loc = page.locator("svg[viewBox='-2 -2 84 124'] text", has_text=name).first
        if await loc.count():
            await r.move_to(loc, 0.7, dy=-8)
            await asyncio.sleep(1.3)
    await r.scroll_into("#fit", "start", 3.4)

    # 8. Player
    await r.cap(None)
    await r.nav("Players")
    await r.cap("Player pages: percentiles against his position, form and shots")
    await r.click(page.get_by_placeholder("Search by name (accents optional)"))
    await r.type("messi")
    await asyncio.sleep(0.8)
    await r.click(page.get_by_role("link", name="Lionel Messi").first)
    await page.wait_for_selector("#form")
    await asyncio.sleep(2.4)
    await r.scroll(560, 2.2)
    await r.scroll_into("#form", "start", 2.6)

    # 9. Quality
    await r.cap(None)
    await r.nav("Agent quality")
    await r.cap(
        "<b>Measured, not assumed:</b> 53 questions with known answers, 3 runs each",
        "Exact checks against SQL truths, plus an LLM judge calibrated on hand labels",
        3.4,
    )
    await r.js(
        "() => { const s=[...document.querySelectorAll('section')].find(x=>x.querySelector('h2')?.textContent==='Eval runs'); s.id='runs'; s.scrollIntoView({behavior:'smooth',block:'center'}); }"
    )
    await asyncio.sleep(1.2)
    await r.cap(
        "Same questions, three local models",
        "qwen3 8B with reasoning 99% · without reasoning 89% · Llama 3.1 8B 62%",
    )
    await r.js("""() => { const rows=[...document.querySelectorAll('#runs tbody tr')].slice(0,3);
      const a=rows[0].getBoundingClientRect(), b=rows[2].getBoundingClientRect(), s=document.getElementById('demo-spot');
      Object.assign(s.style,{left:a.left-8+'px',top:a.top-6+'px',width:a.width+16+'px',height:b.bottom-a.top+12+'px'}); s.classList.add('on'); }""")
    await asyncio.sleep(4.2)
    await r.spot(None, 0.5)
    await r.cap("Every answer leaves a trace: steps, tools, SQL, latency, tokens")
    await r.scroll(99999, 2.0)
    await r.click(
        page.locator("section").last.locator("tbody tr", has_text="centre-back pair").first
    )
    await asyncio.sleep(4.5)
    await r.cap(None, None, 0.6)

    # 10. Outro
    await r.card(OUTRO, 7.0)
    r.mark("end")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8765")
    ap.add_argument("--out", default="build/demo")
    args = ap.parse_args()
    out = Path(args.out)
    frames = out / "frames"
    shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir(parents=True)
    random.seed(7)

    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        ctx = await browser.new_context(
            viewport={"width": W, "height": H}, device_scale_factor=4 / 3, color_scheme="dark"
        )
        await ctx.add_init_script(path=str(HERE / "overlay.js"))
        page = await ctx.new_page()
        r = Recorder(page, frames)
        cdp = await ctx.new_cdp_session(page)
        cdp.on("Page.screencastFrame", lambda e: asyncio.ensure_future(r.on_frame(cdp, e)))
        await cdp.send(
            "Page.startScreencast",
            {"format": "jpeg", "quality": 92, "maxWidth": 1920, "maxHeight": 1080},
        )
        try:
            await scenes(r, args.base)
        finally:
            await cdp.send("Page.stopScreencast")
            await asyncio.sleep(0.5)
            (out / "marks.json").write_text(json.dumps(r.marks, indent=1))
            await browser.close()
    print(f"{r.n} frames, {len(r.marks)} marks in {out}")


asyncio.run(main())
