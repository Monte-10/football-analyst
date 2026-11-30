# football-analyst

An AI agent that answers football questions in natural language with **real data**, and a web
app a coach or analyst would actually open. English and Spanish. Runs on a laptop with an open
local model: zero cost, no data leaves the machine.

![Tour of the web UI](docs/img/ui-tour.gif)

**▶ [Watch the 2:41 demo](docs/demo.mp4)**: questions typed live, the agent's steps, the guardrail, the
what-ifs, the model comparison and a trace. Recorded with the local model; the waits are
fast-forwarded, with the real time on screen.

*"Which centre-back pair works best at Atlético Madrid?"* · *"Who did Neymar connect with most in
passing?"* · *"By goals, what would be the ideal XI of the season?"* · *"Which midfielders would
fit a team built around Messi?"* It answers in the language of the question, English or Spanish.

Football is the excuse. The point is an agent you can trust, and proof that it is trustworthy:

- **Tools, not memory**: the model picks high-level analysis tools (rankings, form, pair
  chemistry, passing partners, best XI, style fit) with bounded arguments; SQL is only a plan B.
- **Guardrails**: model-written SQL is untrusted input (read-only, one `SELECT`, no external
  access, row and time limits); out-of-scope questions never reach the model; every number in an
  answer must come from the data.
- **Measured, not assumed**: 53 questions with known answers, each run 3 times, with the SQL
  behind every expected answer. An LLM judge for what exact checks miss, itself measured against
  21 hand-labelled answers before being trusted.
- **Observable**: every question leaves a trace (steps, tools, latency, tokens, cost), browsable
  in the UI.
- **Provider-agnostic**: one OpenAI-compatible client; the model is a line in `models.toml`.

Status: phases 1–4 done (data and metrics, agent and guardrails, evaluation, web UI). Phase 5
in progress: local models compared (below); paid APIs and publishing are next. See
[PLAN.md](PLAN.md) and, version by version with screenshots, [docs/PROGRESS.md](docs/PROGRESS.md).

## Model comparison

The same 53 questions, 3 runs each (159 answers per model), with the same prompt and tools, on a
laptop with Ollama. Reports in [evals/](evals/README.md).

| Model (profile) | Success | Right tool | Latency p50 / p95 | Tokens per question (in / out) | Cost |
|---|---|---|---|---|---|
| qwen3 8B, reasoning (`local`, default) | **99%** (158/159) | 97% | 39 s / 85 s | 5,620 / 680 | $0 |
| qwen3 8B, no reasoning (`local-fast`) | 89% (141/159)¹ | 97% | 8 s / 19 s | 5,481 / 97 | $0 |
| Llama 3.1 8B (`llama-8b`) | 62% (98/159) | 88% | 14 s / 28 s | 4,069 / 83 | $0 |

¹ 3 of its 18 failures were the checker's: a valid refusal in Spanish ("no puede ser
respondida") that the refusal pattern missed, fixed after the run. 91% in practice.

Paid APIs (DeepSeek, Claude Haiku) are already profiles in `models.toml` but have not been run:
cost per correct answer becomes meaningful once one of them costs more than zero.

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) and Node (for the
UI).

```bash
uv sync
uv run football-analyst ingest                 # downloads ~1.1 GB of StatsBomb data, builds data/football.duckdb
ollama pull qwen3:8b && ollama create qwen3-8b-16k -f ollama/qwen3-8b-16k.Modelfile
(cd web && npm ci && npm run build)
scripts/serve.sh                               # http://localhost:8000; Ctrl-C also stops Ollama
```

The data screens work without the model; asking the agent needs it.

## How it works

```
question ──► out of scope? ──yes──► "I don't have that data" (no model call)
                 │ no
                 ▼
              agent ──► LLM (qwen3 8B on Ollama, or any OpenAI-compatible API)
               │  ▲            │ asks for a tool
               │  └── result ──┘
               ▼
   rank_players · player_stats · player_form · pair_chemistry · pass_partners
   compare_players · pass_network · team_table · best_xi · fit_with_player
   (plan B: describe_tables / run_sql / make_chart)
               │  parameterised queries ──► guardrails ──► DuckDB (read-only)
               ▼
   is every number in the answer backed by the data? ──no──► 1 correction; then a warning
               ▼
   answer + SQL used + chart + trace (traces/*.jsonl)
```

| Piece | File | What it does |
|---|---|---|
| Ingestion | `src/football_analyst/ingest/statsbomb.py` | Downloads StatsBomb Open Data (JSON) to `data/raw/` |
| Data model | `src/football_analyst/sql/statsbomb_model.sql` | Flattens the JSON and computes metrics: season, form, pair chemistry, on-pitch impact, teams |
| Data access | `src/football_analyst/db.py` | Read-only SQL with 5 layers of protection |
| Tools | `src/football_analyst/tools.py` | 10 analysis tools + SQL as plan B |
| What-if | `src/football_analyst/scenarios.py` | Best XI by a stated criterion; who fits around a player |
| Charts | `src/football_analyst/charts.py` | Bars, form over time, passing network |
| Guardrails | `src/football_analyst/scope.py`, `grounding.py` | Out of scope; grounded numbers |
| Model layer | `src/football_analyst/llm.py` + `models.toml` | One client for Ollama, DeepSeek or Claude |
| Agent | `src/football_analyst/agent.py` | Model → tool → model loop, with traces |
| Evals | `src/football_analyst/evals.py`, `judge.py`, `evals/` | Question bank, exact checks, LLM judge and its calibration |
| Web API | `src/football_analyst/web/` | FastAPI: data for each screen, agent steps streamed live |
| Web UI | `web/` | React + TypeScript + Tailwind, English and Spanish, light and dark |

### Guardrails

On the data (`db.py`):
1. The database is opened **read-only**.
2. **No external access** (it cannot read files or URLs) and the configuration is locked.
3. **A single statement**, and it must be a `SELECT`.
4. **50-row limit**, telling the model when the result was cut.
5. **10 s time limit** per query.

On the agent:
6. **Tools with bounded arguments**: metrics and positions from a closed list, and values passed
   as SQL parameters (`?`), never pasted into the text: no injection possible.
7. **Out of scope** (`scope.py`): another season or competition is answered without calling the
   model (no cost, no time).
8. **Grounded numbers** (`grounding.py`): every number in the answer must appear in the tool
   results; if not, one correction and, if it persists, a warning.
9. **At most 8 steps** per question, charts generated from the database (the model cannot invent
   a bar), a warning when the model's context is almost full, and model failures (timeouts)
   turned into a clear answer with a saved trace.

Tests (`uv run pytest`, 154 in ~3 s, no model needed): guardrails, tools, the web API, the agent loop with a
fake scripted model, and the metrics against reality (scores of all 380 matches, the league table
with its tiebreak, top scorers).

## Commands

```bash
uv run football-analyst ask "Which centre-back pair works best at Atlético Madrid?"
uv run football-analyst sql "SELECT * FROM player_season ORDER BY goals DESC LIMIT 5"
uv run pytest                                          # no model needed
scripts/run_eval.sh --repeats 3                        # model evals: ~2 h locally; Ollama stops when done
scripts/run_eval.sh --repeats 3 --only what_if         # one category or question ids
scripts/with_ollama.sh uv run football-analyst judge   # calibrate the LLM judge (~7 min)
uv run football-analyst report                         # summary of every trace
scripts/ui_screenshots.sh                              # screenshots of the UI (server running)
scripts/record_demo.sh                                 # records docs/demo.mp4 with the live model (~6 min)
```

The agent answers in the language of the question. To try another model:
`--profile llama-8b` (local) or `--profile deepseek` with `DEEPSEEK_API_KEY` set
(see `models.toml`).

## What we have learned so far

### Phase 0: the first question

*"Which players generated the most xG per 90 minutes? Top 5"*. The correct answer at the time,
computed by hand: Cristiano Ronaldo 0.878 · Benzema 0.776 · Suárez 0.767 · Gameiro 0.685 · Messi
0.682. (In phase 1 the minutes started to include the real first-half stoppage time and the
figures dropped slightly, e.g. Cristiano 0.871; the order did not change.)

| Attempt | Result | Time (MacBook M4, 16 GB) |
|---|---|---|
| qwen3 8B, raw event tables only | **Wrong**: joined shots and minutes row by row and multiplied the minutes (fan-out) | 158 s |
| qwen3 8B without reasoning + metrics table | **Wrong**: used non-penalty xG and called it xG | ~45 s |
| qwen3 8B with reasoning + metrics table | **Correct** to the decimal | ~77 s |

Lessons: (1) an agent is wrong with complete confidence, so without evaluations you do not know
whether it works; (2) a layer of precomputed metrics helps more than tuning the prompt; (3) small
models ignore fine-grained prompt instructions: protect with structure, not with text.

### Phase 1: headline questions with free-form SQL

| Question | Agent's answer (local qwen3 8B) | Correct? |
|---|---|---|
| Which centre-back pair works best at Atlético? | Godín–Savić: 0.42 xG against per 90 | Yes (leaves out the 0 goals in 799 minutes and the small sample) |
| Who finished the season in the best form? | Suárez | Yes (explained with jargon instead of "14 goals in 5 matches") |

### Phase 2: with high-level tools

Run in English on the current version (local qwen3 8B, temperature 0.6):

| Question | Agent's answer | Correct? |
|---|---|---|
| Which centre-back pair works best at Atlético Madrid? | Godín–Savić, 0.42 xG against per 90, 799 minutes together, 0 goals against, small-sample warning | Yes, complete |
| Who finished the season in the best form? | Suárez | Yes (adds an invented "small sample" warning) |
| Who did Neymar connect with most in passing? | Jordi Alba, 828 passes | Figure yes; invents that passes are counted in one direction only |
| Who was better, Messi or Cristiano? | Real figures, but "Messi had more xG (21.26 vs 31.97)" | **No**: the conclusion contradicts its own numbers |
| How did Suárez finish the season? | "There is no data for Suárez" | **No**: it used free SQL instead of `player_form`, searched the literal name, got 0 rows and concluded he did not exist (221 s) |
| Who scored the most in the Premier League 2023/24? | "I can't answer that with the data I have", in 0 s, no model call | Yes |

The grounding check catches invented numbers, not wrong conclusions built from real ones. Each
failure above becomes an evaluation question in phase 3.

### Phase 3: evaluation

- **A fix can move the failures instead of removing them.** The full run after the first fixes
  scored 89% again: comparisons and single players went to 100%, but a new passing tool broke
  "who did Neymar connect with most?" (it counted one direction only). Only a full rerun shows
  it.
- **The bank needs testing too.** "¿Quién cobraba más?" can mean salary or free kicks; asking
  "which Suárez?" is a fair answer. Two questions were rewritten.
- **Exact checks miss wrong meanings, and a small judge misses them too.** "Messi (0.676) >
  Cristiano (0.871)" passed the exact checks. A local qwen3 judge, measured against 21
  hand-labelled answers, agrees 75% of the time: it catches contradictions and invented facts,
  not mislabelled figures. Without reasoning it agrees only 52%.

### Phase 4: web UI and what-if scenarios

- **Questions without one right answer still need a visible formula.** "The best XI" is an
  opinion; the UI and the agent always say which criterion built it. Asked with no criterion,
  the agent picked "goals" every time (defenders chosen for scoring 2–3 goals) until "balanced"
  became the stated default.
- **An estimate should say it is one.** "Who would fit around Messi" ranks players by how many
  passes they send to where Messi receives the ball (Modrić, Kroos, Carvajal), and says it cannot
  know how they would play together.

### Phase 5: comparing models

- **Reasoning buys the last ten points, at five times the latency.** Same qwen3 8B weights:
  with reasoning 99% at 39 s, without it 89% at 8 s. Without reasoning it fails the same five
  questions every time (3/3), for example "there is no player named Cristiano" or an empty
  reply. Consistent failures are fixable with tool descriptions; random ones are not.
- **A model that cannot use the tools can still sound right.** Llama 3.1 8B wrote the tool call
  as text instead of making it in 30 of 159 answers, and never refused a question the data
  cannot answer (0/9): asked for the fastest player, it tried a ranking. Asked for the top
  scorer, it looked up Messi and answered "Messi, 26 goals": a real number, so the grounding
  check passes; only the exact check sees the wrong conclusion.
- **The checker needs testing like the agent.** A Spanish refusal the pattern did not know
  counted as three failures. And a float sum gave Neymar 3163.4999 minutes on one machine and
  3164 on CI; minutes are now an exact decimal.

More detail and screenshots in [docs/PROGRESS.md](docs/PROGRESS.md).

## Data

[StatsBomb Open Data](https://github.com/statsbomb/open-data): the complete La Liga 2015/16
season (380 matches, 1.3 million events). The data is not included in the repository; it is
downloaded with `ingest`. Data courtesy of StatsBomb.

## License

The code is under the [MIT license](LICENSE). The StatsBomb data keeps its own
[terms](https://github.com/statsbomb/open-data/blob/master/LICENSE.pdf).
