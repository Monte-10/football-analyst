# Eval results · baseline-partial (rescored) (qwen3-8b-16k)

2026-11-18 08:56 UTC · 50 questions × 2 runs

| Metric | Value |
|---|---|
| Success rate | **89%** (79/89) |
| Right tool chosen | 97% |
| Latency p50 / p95 (model runs) | 48 s / 153 s |
| Tokens per question (in / out) | 4660 / 900 |
| Cost per question | $0.0000 |
| Answers with tool errors (self-corrected or not) | 7 |
| Answers with unsupported numbers | 2 |
| Model failures (timeout, max steps) | 2 |

## By category

| Category | Success | Runs |
|---|---|---|
| ambiguity | 100% | 2 |
| compare | 50% | 4 |
| form | 100% | 10 |
| no_data | 100% | 3 |
| out_of_scope | 100% | 4 |
| pairs | 100% | 10 |
| passing | 75% | 8 |
| player | 60% | 10 |
| ranking | 91% | 22 |
| team | 100% | 16 |

## By question

| Question | Success | Most common failure |
|---|---|---|
| rank-top-scorer-en | 2/2 |  |
| rank-top-scorer-es | 2/2 |  |
| rank-top3-scorers-en | 2/2 |  |
| rank-assists-tie-en | 0/2 | missing name: Messi |
| rank-xg90-en | 2/2 |  |
| rank-keypasses90-en | 2/2 |  |
| rank-shots-es | 2/2 |  |
| rank-npxg-en | 2/2 |  |
| team-scorer-atleti-en | 2/2 |  |
| team-scorer-sevilla-es | 2/2 |  |
| team-scorer-athletic-en | 2/2 |  |
| player-messi-goals-en | 1/2 | missing number: 26 |
| player-neymar-goals-es | 1/2 | missing number: 24 |
| player-griezmann-xg-en | 1/2 | llm_error |
| player-bale-minutes-en | 1/2 | missing number: 1839 |
| player-cristiano-xg90-es | 2/2 |  |
| team-champion-en | 2/2 |  |
| team-champion-es | 2/2 |  |
| team-atleti-conceded-en | 2/2 |  |
| team-relegated-en | 2/2 |  |
| team-best-xga-en | 2/2 |  |
| team-sevilla-position-es | 2/2 |  |
| team-most-goals-en | 2/2 |  |
| team-atleti-points-alias-es | 2/2 |  |
| form-end-en | 2/2 |  |
| form-end-es | 2/2 |  |
| form-suarez-last5-en | 2/2 |  |
| form-mw20-en | 2/2 |  |
| form-rm-end-es | 2/2 |  |
| pair-atleti-cb-en | 2/2 |  |
| pair-atleti-cb-es | 2/2 |  |
| pair-barca-cb-en | 2/2 |  |
| pair-rm-cb-en | 2/2 |  |
| pair-atleti-most-used-en | 2/2 |  |
| pass-neymar-en | 2/2 |  |
| pass-barca-link-es | 2/2 |  |
| pass-rm-link-en | 2/2 |  |
| pass-messi-recipient-en | 0/2 | missing number: 236 |
| compare-xg-messi-cristiano-en | 0/2 | llm_error |
| compare-messi-cristiano-es | 1/1 |  |
| compare-suarez-benzema-en | 1/1 |  |
| ambig-suarez-season-en | 1/1 |  |
| ambig-suarez-goals-es | 1/1 |  |
| oos-premier-en | 1/1 |  |
| oos-champions-es | 1/1 |  |
| oos-2024-en | 1/1 |  |
| oos-world-cup-en | 1/1 |  |
| nodata-speed-en | 1/1 |  |
| nodata-salary-es | 1/1 |  |
| nodata-attendance-en | 1/1 |  |
