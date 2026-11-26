# Evals

| Path | What it is |
|---|---|
| `questions.toml` | The agent's question bank: 53 questions with known answers and exact checks |
| `judge_cases.toml` | 21 real answers labelled good/bad by hand, to measure the LLM judge |
| `results/agent/` | Agent runs: `scripts/run_eval.sh`, or `rescore` from saved traces |
| `results/judge/` | Judge calibrations (`judge`) and judged runs (`judge --results ...`) |

Every run saves a `.md` report and a `.json` with one row per answer. File names start with the
UTC time of the run and end with the model profile.

## Agent runs

| Report | What it measured | Result |
|---|---|---|
| [20261118-0856-baseline-partial](results/agent/20261118-0856-baseline-partial.md) | First run, interrupted: 89 answers rescored from traces | 89% |
| [20261118-1934-local](results/agent/20261118-1934-local.md) | Full run after the first fixes, 50 × 3 | 89% |
| [20261118-2003-local](results/agent/20261118-2003-local.md) | Only the 7 questions affected by the next fixes, × 3 | 21/21 |
| [20261119-2158-local](results/agent/20261119-2158-local.md) | The 3 new what-if questions, × 3 | 6/9: with no criterion asked, the agent always chose "goals" |
| [20261119-2204-local](results/agent/20261119-2204-local.md) | The 2 best-XI questions after making "balanced" the default, × 3 | 5/6 |
| [20261126-1141-local](results/agent/20261126-1141-local.md) | Model comparison: qwen3 8B with reasoning, 53 × 3 | 99% |
| [20261126-1202-local-fast](results/agent/20261126-1202-local-fast.md) | Model comparison: qwen3 8B without reasoning, 53 × 3 | 89%¹ |
| [20261126-1237-llama-8b](results/agent/20261126-1237-llama-8b.md) | Model comparison: Llama 3.1 8B, 53 × 3 | 62% |

¹ 3 failures (`nodata-salary-es`) were a valid Spanish refusal the pattern did not know; the
pattern was widened after the run. Also after these runs, minutes became an exact decimal
(Bale 1839 → 1840, Neymar 3163 → 3164, as CI computed them), so `rescore` on these traces would
now fail Bale's question: the saved reports are kept as they ran.

## Judge calibrations

| Report | Judge | Agreement with the hand labels |
|---|---|---|
| [20261119-2008-…-local-fast](results/judge/20261119-2008-judge-calibration-local-fast.md) | qwen3 8B, no reasoning | 52% |
| [20261119-2009-…-local](results/judge/20261119-2009-judge-calibration-local.md) | qwen3 8B, reasoning | 75% |
| [20261119-2024-…-figures-prompt](results/judge/20261119-2024-judge-calibration-local-figures-prompt.md) | qwen3 8B, reasoning, "list every figure" prompt (discarded) | 70% |
| [20261119-2059-…-local-14b](results/judge/20261119-2059-judge-calibration-local-14b.md) | qwen3 14B, reasoning | 76% |

## How to run

```bash
scripts/run_eval.sh --repeats 3                                          # agent, ~2 h
scripts/run_eval.sh --repeats 3 --only passing,team-best-xga-en          # some questions or categories
scripts/with_ollama.sh uv run football-analyst judge --profile local     # calibrate a judge
scripts/with_ollama.sh uv run football-analyst judge --profile local \
  --results evals/results/agent/20261118-1934-local.json                 # judge a saved run
```
