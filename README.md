# football-analyst

An agent that answers football questions in natural language with **real data** and a chart:
*"which centre-back pair works best at Atlético Madrid?"*, *"who generates the most xG per 90
minutes?"*.

Football is the excuse. The point is to show how to build an agent you can trust:

- **It uses tools**: the model does not answer from memory; it picks analysis tools (rankings,
  form, pair chemistry, passing networks) or SQL as a plan B.
- **It has guardrails**: the SQL is written by a model, so it is treated as untrusted input.
- **It is evaluated**: questions with known answers, plus an LLM judge that is itself evaluated.
- **It is observable**: every question leaves a trace with steps, latency, tokens and cost.
- **It is provider-agnostic**: the model is switched through configuration. By default, an open
  model running locally with Ollama (zero cost).
- **It has a real UI**: a web app in English and Spanish for a coach or analyst: team and player
  pages, comparisons, what-if scenarios (best XI, who fits around a player), a chat that shows
  each agent step live, and an agent-quality dashboard.

Status: **phases 1–4 done**. A 53-question bank with known answers, run 3 times each: the
local model scores **89%** on the full run, and the fixes it led to took the failing questions to
21/21. An LLM judge checks what exact checks cannot (labels, contradictions) and is itself
measured against hand labels: 75%. The web UI is in phase 4. Next: compare models and publish
(phase 5). See [PLAN.md](PLAN.md) and, with screenshots of each version, [docs/PROGRESS.md](docs/PROGRESS.md).

## How it works

```
question ──► out of scope? ──yes──► "I don't have that data" (no model call)
                 │ no
                 ▼
              agent ──► LLM (qwen3 8B on Ollama, or any OpenAI-compatible API)
               │  ▲            │ asks for a tool
               │  └── result ──┘
               ▼
   rank_players · player_form · pair_chemistry · compare_players
   pass_network · team_table · (plan B: describe_tables / run_sql / make_chart)
               │  parameterised queries ──► guardrails ──► DuckDB (read-only)
               ▼
   is every number in the answer backed by the data? ──no──► 1 correction; then a warning
               ▼
   answer + SQL used + chart + trace (traces/*.jsonl)
```

| Piece | File | What it does |
|---|---|---|
| Ingestion | `src/football_analyst/ingest/statsbomb.py` | Downloads StatsBomb Open Data (JSON) to `data/raw/` |
| Data model | `src/football_analyst/sql/statsbomb_model.sql` | Flattens the JSON and computes metrics: season, form, pair chemistry, teams |
| Data access | `src/football_analyst/db.py` | Read-only SQL with 5 layers of protection |
| Tools | `src/football_analyst/tools.py` | 6 analysis tools + SQL as plan B |
| Charts | `src/football_analyst/charts.py` | Bars, form over time, passing network |
| Guardrails | `src/football_analyst/scope.py`, `grounding.py` | Out of scope; grounded numbers |
| Model layer | `src/football_analyst/llm.py` + `models.toml` | One client for Ollama, DeepSeek or Claude |
| Agent | `src/football_analyst/agent.py` | Model → tool → model loop, with traces |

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

Tests (`uv run pytest`, 153 in ~3 s, no model needed): guardrails, tools, the web API, the agent loop with a
fake scripted model, and the metrics against reality (scores of all 380 matches, the league table
with its tiebreak, top scorers).

## Usage

Requirements: [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```bash
uv sync
ollama pull qwen3:8b
ollama create qwen3-8b-16k -f ollama/qwen3-8b-16k.Modelfile   # 16K context (see the file)
uv run football-analyst ingest          # downloads ~1.1 GB and builds data/football.duckdb (~85 MB)
uv run football-analyst ask "Which centre-back pair works best at Atlético Madrid?"
uv run football-analyst sql "SELECT * FROM player_season ORDER BY goals DESC LIMIT 5"
uv run pytest
scripts/run_eval.sh --repeats 3          # model evals: ~2 h locally; Ollama stops when done
uv run football-analyst report          # summary of every trace
scripts/with_ollama.sh uv run football-analyst judge   # calibrate the LLM judge (~7 min)
(cd web && npm ci && npm run build)      # build the web UI once (needs Node)
scripts/serve.sh                         # web UI at http://localhost:8000; Ctrl-C stops Ollama too
```

The agent answers in the language of the question (English or Spanish).

To compare with a paid model: `export DEEPSEEK_API_KEY=...` and `--profile deepseek`.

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

More detail and screenshots in [docs/PROGRESS.md](docs/PROGRESS.md).

## Data

[StatsBomb Open Data](https://github.com/statsbomb/open-data): the complete La Liga 2015/16
season (380 matches, 1.3 million events). The data is not included in the repository; it is
downloaded with `ingest`. Data courtesy of StatsBomb.
