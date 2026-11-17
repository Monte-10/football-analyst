# Progress

How the agent grew, version by version, with **real** screenshots: the answers come from the
traces the agent itself writes (`traces/*.jsonl`) and the charts are produced by its tools. Each
version is a git tag (`git checkout v0.1` to see it exactly as it was).

> The first sessions were run in Spanish, so the agent's answers in the v0.1 and v0.2 screenshots
> are in Spanish: they are kept as they were, not re-created. From v0.3 the project is in English
> and the agent answers in the language of the question.

| Version | What it adds | Headline question | Result |
|---|---|---|---|
| [v0.1](#v01--the-first-question-end-to-end) | Data in DuckDB, read-only SQL, local agent | Top 5 by xG per 90 | Correct at the third attempt |
| [v0.2](#v02--phase-1-form-and-chemistry-metrics) | Form, xA and player chemistry metrics | Best centre-back pair at Atlético | Right figure, incomplete answer |
| [v0.3](#v03--phase-2-tools-and-guardrails) | High-level tools, charts, guardrails | Best centre-back pair at Atlético | A complete analyst's answer |

All runs: open qwen3 8B model running locally (Ollama) on a 16 GB MacBook M4, at zero cost.

---

## v0.1 · The first question, end to end

**What it does:** downloads La Liga 2015/16 from StatsBomb Open Data (380 matches, 1.1 GB of
JSON) and loads it into DuckDB (85 MB, 1.5 s). The agent gets a question, writes SQL, runs it
through a read-only tool (5 layers of protection) and answers with the figure and a chart.

**The question:** *"Which players generated the most xG per 90 minutes? Top 5 with a chart."*

**Attempt 1: wrong.** The agent worked (SQL, chart, trace), but it joined shots and minutes row
by row: if a player shot 4 times in a match, his 90 minutes counted 4 times. It answered, with
complete confidence, that Manucho and Munir were the best. It took 158 s.

![v0.1 attempt 1](img/v0.1-attempt1-wrong.png)

**Attempt 2: wrong, in a different way.** With a table of precomputed metrics (`player_season`)
and without the model's "thinking" mode, it picked *non-penalty* xG and called it xG.

![v0.1 attempt 2](img/v0.1-attempt2-wrong.png)

**Attempt 3: correct to the decimal**, with "thinking" mode on (77 s).

![v0.1 attempt 3](img/v0.1-attempt3-correct.png)

![v0.1 chart](img/v0.1-chart-xg-per-90.png)

**Lessons:** an agent is wrong with complete confidence, so without evaluations you do not know
whether it works; a metrics layer helps more than tuning the prompt; and small models ignore
fine-grained instructions.

---

## v0.2 · Phase 1: form and chemistry metrics

**What it adds:**
- **Real clock.** StatsBomb's clock goes back to 45:00 in the second half even if the first half
  lasted until the 50th minute because of stoppage time, so it cannot tell who was on the pitch
  at each moment. Everything is now measured in elapsed time.
- **Own goals** (29), **xA** (the xG of the shot each pass leads to), **form** (last 5 matches
  against the season average) and **chemistry**: passes between each pair, and the team's goals
  and xG while two players are on the pitch together.
- **League table with the La Liga tiebreak** (head-to-head). Spotted by the project's owner
  while exploring the data: the first version broke ties on goal difference, the Premier League
  rule.
- **Tests against reality**: the score of all 380 matches adds up goal by goal, and the table is
  identical to the real one in all 20 positions.

![v0.2 league table](img/v0.2-table.png)

The headline fact: with Godín and Savić together, Atlético **did not concede a single goal in
799 minutes**.

![v0.2 chemistry](img/v0.2-pair-on-pitch.png)

Suárez's late-season streak: 14 goals in his last 5 matches.

![v0.2 form](img/v0.2-form-suarez.png)

**The agent, still with free-form SQL**, gets the pair right but does not warn that the sample is
small. The reason is in its SQL: it filtered on `minutes_together` but **did not select that
column**, so it never saw the 799 minutes. A model can only report what it queried.

![v0.2 agent](img/v0.2-agent-centre-backs.png)

---

## v0.3 · Phase 2: tools and guardrails

**What it adds:**
- **6 high-level tools** (`rank_players`, `player_form`, `pair_chemistry`, `compare_players`,
  `pass_network`, `team_table`), with SQL as plan B. Arguments come from closed lists and travel
  as SQL parameters, so no injection is possible. They understand everyday names ("Atleti",
  "Barça") and ask when a name is ambiguous ("Suárez": Luis, Damián or Denis).
- **They always return the context** (minutes, small-sample warnings) and a chart.
- **Out of scope**: another season or competition is answered without calling the model.
- **Grounded numbers**: every number in the answer has to come from the data.
- **Controlled model failures** (timeout or server down): a clear answer and a saved trace.
- **16K context** in Ollama, which by default uses 4K and silently cuts the rest.
- **Schema on demand** (`describe_tables`): the prompt only carries the table list. The
  centre-back question went from 60 s to **32 s** and from 7,472 to 4,947 input tokens.
- **Temperature per profile**: with `temperature = 0`, qwen3 in reasoning mode got stuck on one
  question copying the schema in a loop until the 180 s timeout. With 0.6 (Qwen's
  recommendation) it answered in 35 s. The price is that answers vary between runs, so phase 3
  will measure success rates by repeating each question.
- **Everything in English**; the agent answers in the language of the question.

**Before and after.** The first version of the tools returned "Most used pair" among the notes,
and the model answered that (the pair that played the most) instead of the pair that works best:

![v0.3 before](img/v0.3-agent-centre-backs-before.png)

With a `summary` that separates the answer (`best_pair`) from the context (`most_used_pair`), the
answer is an analyst's: the best pair, its figure, the small-sample warning and how much they
played.

![v0.3 after](img/v0.3-agent-centre-backs.png)

The charts are produced by the tool, from database data (the model cannot invent a bar):

![v0.3 pairs](img/v0.3-chart-pairs.png)

Form is plotted by **date**, not by matchweek: Barcelona's matchweek 16 was postponed and played
months later. The first version of the chart made the line jump backwards.

![v0.3 form](img/v0.3-chart-form-suarez.png)

Barcelona's passing network: the strongest link is Jordi Alba with Neymar (828 passes).

![v0.3 passing network](img/v0.3-chart-passing-network.png)

![v0.3 passing network agent](img/v0.3-agent-passing-network.png)

A question about data we do not have is answered instantly, without spending a model call:

![v0.3 out of scope](img/v0.3-out-of-scope.png)

**What still fails (and why phase 3 exists).** Here every figure is real, so the grounding check
lets it through, but the conclusion is wrong: "Messi had more xG (21.26 vs 31.97)" contradicts
its own numbers. In the same run, *"How did Suárez finish the season?"* went to free-form SQL
instead of `player_form`, searched the literal name, got 0 rows and answered that there was no
data for Suárez. The grounding check measures numbers, not meanings: only evaluations with known
answers will catch these, and each failure becomes one of their questions.

![v0.3 semantic failure](img/v0.3-agent-messi-cristiano.png)

![v0.3 tests](img/v0.3-tests.png)

---

## How to add a new version

1. Tag the commit: `git tag -a v0.4 -m "v0.4 - ..."`.
2. Make the screenshots from real output:
   `uv run football-analyst ask "..." | uv run python scripts/terminal_png.py "v0.4 · ..." docs/img/v0.4-x.png`
3. Add its section here and a row to the table at the top.
