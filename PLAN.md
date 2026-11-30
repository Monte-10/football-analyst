# Plan

Phases of roughly one weekend each. Rule: small and finished beats ambitious and half-done.
Every phase ends with something that can be shown.

Constraints: near-zero cost (local model with Ollama on a Mac, no paid server); paid APIs only to
compare on the evaluations, with about $5 of prepaid credit and no auto-recharge; only free,
public data.

---

## Phase 1: data and metrics

Goal: typical questions should be answered with a simple query over reliable metric tables, not
with complicated SQL over raw events.

Done:
- [x] Ingestion of StatsBomb Open Data (La Liga 2015/16) into DuckDB.
- [x] Flat tables: `matches`, `players`, `player_appearances`, `player_stints`, `events`,
      `shots`, `passes`, with descriptions (`COMMENT ON`) that the agent reads as its schema.
- [x] `player_season`: totals and per-90 figures (goals, xG, non-penalty xG, assists, key
      passes, pass completion).
- [x] Checks against known facts: top scorers (Suárez 40, Cristiano 35, Messi 26) and the table
      (Barça 91, Madrid 90, Atlético 88).
- [x] **Real clock** (elapsed time): StatsBomb's clock goes back to 45:00 in the second half even
      if the first half lasted until 47:xx, so it cannot tell who was on the pitch at each moment.
- [x] `goals` including own goals; `team_matches` and `team_season` (table, xG for and against),
      with the **La Liga tiebreak** (head-to-head between teams level on points).
- [x] **xA** (expected assists): xG of the shot each pass leads to (`key_pass_id`).
- [x] **Form** (`player_form`): last 5 matches played, non-penalty xG + xA per 90, compared with
      the season average.
- [x] **Chemistry**: `pass_pairs` (who passes to whom) and `pair_on_pitch` (minutes together and
      the team's goals and xG for and against while both play).
- [x] Metric tests: the score of all 380 matches adds up goal by goal, the table matches reality
      in all 20 positions, and invariants hold (no row multiplication, pair minutes ≤ each
      player's minutes...).
- [x] The agent answers the headline questions with the right figure: *"which centre-back pair
      works best at Atlético?"* → Godín–Savić (0.42 xG against per 90, 0 goals in 799 minutes
      together) and *"who finished the season in the best form?"* → Suárez (14 goals in his last 5
      matches). But it leaves out requested context (minutes together, small-sample warning,
      chart).

Dropped:
- **Understat** (xG for the current season): it publishes no terms of use or license, it can
  only be obtained by scraping, and since 1–3 November 2026 every page shows "We will come back
  soon" with no return date. Reconsider only if it comes back and publishes terms.

## Phase 2: agent with tools and guardrails

Done:
- [x] Thin model layer (`models.toml`): Ollama, DeepSeek and Claude through the
      OpenAI-compatible protocol; the profile is picked with `--profile`.
- [x] Agent loop with a maximum number of steps.
- [x] `run_sql`: read-only, no external access, a single `SELECT` statement, 50 rows at most and
      a 10 s time limit. With tests.
- [x] `make_chart`: bar chart from SQL (the numbers come from the database, not the model).
- [x] Tool errors are sent back to the model so it can fix its call.
- [x] High-level tools: `rank_players`, `player_form`, `pair_chemistry`, `compare_players`,
      `pass_network`, `team_table`; `run_sql` stays as plan B. Bounded arguments (closed lists),
      SQL parameters (`?`) and tolerant names ("Atleti", "Barça") that ask when ambiguous
      ("Suárez" → Luis, Damián or Denis).
- [x] They always return the context (minutes, small-sample warnings) and a `summary` that
      separates the answer (e.g. the best pair) from the context (the most used pair).
- [x] Automatic charts: bars, form over time (by date: some matchweeks were postponed) and a
      passing network on the pitch.
- [x] Out of scope (`scope.py`): another season or competition → "I don't have that data"
      without calling the model. Understands English and Spanish questions.
- [x] Grounded numbers (`grounding.py`): every number in the answer must be in the results; one
      correction and, if it persists, a warning. Known limitation: correct derived figures ("about
      9 matches") are flagged.
- [x] 16K context in Ollama (`ollama/qwen3-8b-16k.Modelfile`) and a warning when it fills up.
- [x] Model failures (timeout, server down) as a controlled outcome, with a trace.
- [x] Schema on demand (`describe_tables`): from 7.5K to 4.9K input tokens and half the latency.
- [x] Temperature per profile (qwen3 in reasoning mode needs 0.6: with 0 it got stuck in a loop).
- [x] Tests of the loop with a fake scripted model (no Ollama): retry, step limit, out of scope,
      tool errors, model failures.
- [x] Everything in English (code, prompts, docs); the agent answers in the question's language.

Known limitation (for phase 3): the number check looks at NUMBERS, not MEANINGS. In the phase 2
battery the model quoted 0.868 and 0.834 correctly but called them "goals + assists per 90" (they
were xG + xA), and it said "4 goals" for a 14-goal streak because 4 (his assists) was in the
data. Metric labels in the tool results mitigate it, but only evaluations with known answers
will really measure it.

Postponed:
- [x] Web UI: became a full phase of its own (phase 4), with FastAPI + React instead of a
      Streamlit demo.

## Phase 3: evaluation and observability

Done:
- [x] 50 questions in `evals/questions.toml` (English and Spanish): rankings, single players,
      teams, form, pairs, passing, comparisons, ambiguous names, out of scope and "not in the
      data". Each has checks (names, ordered names, numbers with tolerance, forbidden claims or
      "must refuse") and the hand-written SQL behind its expected answer; a test checks that
      every expected answer still matches its SQL.
- [x] `football-analyst eval --repeats N`: success rate by question and category, right tool
      chosen, latency p50/p95, tokens, cost, tool errors and unsupported numbers.
- [x] `football-analyst rescore`: score saved answers again without calling the model (to
      recover an interrupted run, or to compare runs after improving the checker).
- [x] `football-analyst report`: summary of every trace.
- [x] `scripts/run_eval.sh`: keeps Ollama alive only for the run and stops it afterwards.
- [x] CI on GitHub Actions: lint and the deterministic tests on every push. Model evals run
      locally (about 2 hours on a MacBook M4) and their reports are committed.
- [x] Baseline (qwen3 8B, 89 answers recovered from an interrupted run): **89%**. Strong on
      pairs, form, teams, ambiguity and refusals (100%); weak on comparisons (50%), single
      players (60%) and passing (75%). Report: `evals/results/agent/20261118-0856-baseline-partial.md`.
- [x] Fixes driven by those failures: ties listed in rankings, `player_stats` and
      `pass_partners` tools, no invented warnings. The first version of the checker also had
      blind spots (ordinals like "7ª", refusals like "does not include"), fixed and rescored.

- [x] Full run after the fixes (150 runs): **89%** again, but a different 89%. Comparisons
      50% → 100%, single players 60% → 100%, latency p95 153 s → 90 s. Passing fell to 50%: the
      new `pass_partners` split passes by direction, so "who did Neymar connect with most?" got
      Messi (267 one way) instead of Jordi Alba (828 both ways); and with no tool matching "which
      two players passed most between them?" the model replied with nothing, which the agent took
      as an answer. Two bank questions were also badly worded ("¿quién cobraba más?" also means
      "who took the most free kicks?"; asking which Suárez is a fair answer). Report:
      `evals/results/agent/20261118-1934-local.md`.
- [x] Fixes: `pass_partners` reports both directions first, tool descriptions that match those
      questions, an empty reply gets one nudge and then counts as a failure, two questions
      reworded. Re-run of the affected questions: 21/21
      (`evals/results/agent/20261118-2003-local.md`).

Lesson: a fix can move the failures instead of removing them; only a full rerun shows it.

- [x] LLM judge (`football-analyst judge`) for what the exact checks cannot see: does it answer
      the question, is every figure correctly labelled, is it consistent. It grades saved
      answers, without running the agent again.
- [x] The judge is evaluated before it is trusted: 21 real answers labelled by hand in
      `evals/judge_cases.toml` (12 bad, 9 good), each figure checked against the database.
      Three of the bad ones had passed the exact checks ("Messi (0.676) > Cristiano (0.871)",
      pass directions swapped).

| Judge (qwen3 8B, local) | Agreement | Bad answers caught | False alarms |
|---|---|---|---|
| Without reasoning | 52% | 3/12 | 1/9 |
| With reasoning | **75%** | **8/12** | 1/8 (+1 timeout) |
| With reasoning, "list every figure first" prompt | 70% | 6/11 | 1/9 (+1 timeout) |

What it says: a small local judge catches contradictions and invented facts, but not wrong
labels (xG called goals, xA called key passes, swapped pass directions: 0 of 4). The second
prompt did not help, and the same case flipped between runs, so the difference between prompts
is within the noise; the simpler prompt stays. A local 8B judge is not reliable enough to grade
the full run: that waits for a stronger judge, calibrated on the same cases (phase 5).

Moved to "after the plan": exporting traces to OpenTelemetry/Langfuse (optional; the JSONL traces
and `report` cover what the project needs).

## Phase 4: analyst web UI

Goal: what a coach or analyst would open, not a chat box on top of a CLI.

Done:
- [x] FastAPI API (`football-analyst serve`): JSON for every screen, and the agent's answer
      streamed step by step (server-sent events) so the UI shows each tool call live. One
      question at a time (one local model); each UI question leaves a trace.
- [x] React + TypeScript + Tailwind frontend (`web/`), light and dark themes, **English and
      Spanish** with a language switch.
- [x] Screens: season overview; league table; team (passing network on the pitch, xG trend,
      centre-back pairs, players in form, squad); player (percentiles against the same position,
      shot map, form, passing partners sent/received); comparison of 2–4 players; ask the
      analyst (live steps, SQL behind the answer, number check, trace link); agent quality
      (eval runs, per-question results, judge calibration, traces).
- [x] What-if scenarios (screen, API and agent tools `best_xi` and `fit_with_player`):
      - best XI by a stated criterion and formation, with the next two options per position;
        goalkeepers (and defenders in "balanced") by the team's xG against with them on the
        pitch, a new `player_on_pitch` table;
      - "build around a player": where he receives the ball (6 × 4 zones) and who in other teams
        passes most into those zones per 90. For Messi: Modrić, Kroos and Carvajal, while his
        own Dani Alves still beats them all. Labelled as an estimate, not a prediction.
- [x] Three what-if questions in the eval bank, the "fit" answer recomputed by an independent
      SQL query. First run 6/9: asked for "the best XI" with no criterion, the agent always chose
      "goals" (defenders picked for scoring 2–3 goals). With "balanced" as the stated default:
      5/6, the one failure an incomplete list.
- [x] `scripts/serve.sh` keeps Ollama alive only while the server runs; the data screens work
      without the model.

Pending:
- [x] Screenshots and a short screen recording for the README.
- [x] Translate positions and team names in the Spanish UI (they come from the data in English).

## Phase 5: compare models and publish

- [x] Run the evals with the local models, 53 questions × 3: qwen3 8B with reasoning **99%**
      (p50 39 s), without reasoning **89%** (8 s; 91% once a refusal the checker missed is
      counted), Llama 3.1 8B **62%** (14 s: tool calls written as text, never refuses).
- [ ] The same with 1–2 paid APIs (DeepSeek, Claude Haiku), when there is credit for it.
- [x] Table in the README: success rate, right tool, latency, tokens and cost. Cost per correct
      answer waits for a paid model.
- [x] A larger free judge: qwen3 14B, local (`local-14b`), on the same 21 cases: **76%**, the
      same as 8B (75%). It still misses the mislabelled figures, and in one case it reached the
      right verdict for a wrong reason ("both directions should not be summed"). Model size in
      this range is not what the judge lacks; agreement alone also hides wrong reasons.
- [ ] A hosted judge (free tier or a few dollars of credit): calibrate it on
      `evals/judge_cases.toml`; if it beats the local one clearly, grade the full run with it.
- [x] Data tests in CI: it builds the full database from the StatsBomb files, cached between runs
      (~1 GB, they never change), instead of a smaller sample.
- [x] Recorded demo (`docs/demo.mp4`, 2:42): questions typed live in English and Spanish, the
      steps, the SQL, a guardrail, what-ifs, the model comparison and a trace. Reproducible with
      `scripts/record_demo.sh` (Playwright drives the app; `scripts/demo/edit.py` fast-forwards
      the model's waits).
- [ ] Make the GitHub repository public. Before that: check the commit email and that nothing
      from `data/`, `traces/` or any key is pushed.

## Phase 6 (possible): coach mode

Goal: ask like a coach, a sporting director or a president, and get the answer drawn on a pitch
or in small, professional charts that can be shown to players or to a board. Start only after
phase 3: polished charts on top of unmeasured answers would just make mistakes more convincing.

Data checked in the current database: every pass has start/end coordinates and the foot used;
plays are grouped into possessions; each match has the starting formation and positions; there
are pressures (114k), duels (tackles won/lost, aerials), interceptions, recoveries, clearances,
blocks, fouls and "dribbled past" events.

- [ ] **Pitch visual layer**: one consistent, professional style (e.g. `mplsoccer`, open source)
      for every pitch chart, exportable as PNG/PDF one-pagers.
- [ ] **Passing sequences on the pitch**: a team's most repeated chains (A → B → C) over the
      season, drawn with arrows at their real locations, and stepped through move by move.
- [ ] **Lineups on the pitch**: the real starting XI and formation of any match; "best XI of
      matchweek N" (the season version exists since phase 4) with a per-position rating whose
      formula is always shown (it is an opinion).
- [ ] **Player style profiles**: dominant foot (share of passes by foot), ball-playing (pass
      completion, progressive passes, passes under pressure, long balls) and defending
      (pressures, tackles won %, aerials won %, interceptions, recoveries, dribbled past per
      90, fouls), as percentile charts against players in the same position.
- [ ] **Pair compatibility**: combine `pair_on_pitch` results with both players' styles (left/
      right foot balance, two ball-players vs one aggressive and one covering) and compare pairs
      across teams. A pair that never played together can only be *estimated*, and the agent
      must say so.
- [ ] **Recruitment view**: "which centre-back would fit Barcelona's style?" as a similarity
      shortlist over style profiles, labelled as a shortlist, not a verdict.
- [ ] Every new capability gets its own evaluation questions (phase 3 machinery).

Limit: there is no 360/tracking data for this season, so only what happens around the ball is
known: no off-ball runs, no defensive line height without the ball, no cover positions. Approach:
build first with what the event data allows, then add context and other data sources over time.

Prototype (not wired into the agent yet): [`prototypes/pass_sequences.py`](prototypes/pass_sequences.py)
draws a team's most repeated passing chains on the pitch. To do when it is integrated: labels that
never overlap, a mini full-pitch locator, and a step-by-step animated version.

![Prototype: Barcelona's most repeated passing chains](docs/img/prototype-pass-sequences.png)

---

## After the plan (ideas, not committed)

- More StatsBomb Open competitions: **Euro 2024** (51 matches, with 360 data) and the **2022
  World Cup** (64 matches). Good for tournament questions and to show the agent works on data it
  has not seen; not for form or pairs (few matches per team). Needs an ingestion that accepts
  several competitions at once.
- StatsBomb Open has no recent complete men's league (the newest: 2024 tournaments, and the
  2023/24 Bundesliga with Leverkusen's matches only).
- A Spanish translation of the docs.
- Export traces to a local OpenTelemetry/Langfuse.

## First results

See "What we have learned so far" in the [README](README.md) and, with screenshots of each
version, [docs/PROGRESS.md](docs/PROGRESS.md).
