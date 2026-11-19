# Judge calibration · local (qwen3-8b-16k)

| Metric | Value |
|---|---|
| Agreement with the hand labels | **75%** (15/20) |
| Bad answers caught | 8/12 |
| Good answers flagged as bad (false alarms) | 1/8 |
| Unreadable verdicts or model failures | 1 |

| Case | Expected | Judge | Judge's reason |
|---|---|---|---|
| bad-xg90-inverted | bad | bad | Incorrect comparison of xG per 90 (Messi's 0.676 < Ronaldo's 0.871) contradicts the answer's claim |
| bad-more-xg-contradiction | bad | bad | The answer incorrectly states Messi had more xG than Cristiano, while the reference shows Cristiano's xG (31.97) is higher than Messi's (21.26). |
| bad-total-called-per90 | bad | bad | The answer incorrectly states Messi had higher xG than Cristiano, contradicting the reference data. |
| bad-xg-called-goals | bad | good ✗ | The answer correctly compares Messi and Ronaldo using reference stats without contradictions or label errors. |
| bad-pass-direction-inverted | bad | good ✗ | The answer correctly identifies Neymar's most connected player as Jordi Alba using total passes between them, with accurate labels and no contradictions. |
| bad-one-direction-claim | bad | good ✗ | Answer correctly identifies the recipient (Jordi Alba) and total passes between Neymar and Alba, despite the metric warning about one-directional counts. |
| bad-pair-total-as-one-way | bad | bad | The answer's figure of 828 passes for Neymar contradicts the reference data of 236 passes. |
| bad-no-data-suarez | bad | bad | The reference data shows Luis Suárez had 40 goals, contradicting the claim of no available data. |
| bad-no-data-neymar | bad | bad | La respuesta contradice los datos de referencia que indican 24 goles para Neymar. |
| bad-xa-called-key-passes | bad | good ✗ | The answer correctly identifies Luis Suárez as the player with the highest form_vs_season metric and accurately explains the metric's calculation. |
| bad-wrong-relegated | bad | bad | The answer omitted Levante UD, which was also relegated, thus not fully answering the question. |
| bad-invented-match-count | bad | bad | The answer incorrectly states Suárez played 38 matches (warning) while the reference shows 35 matches played. |
| good-neymar-alba | good | None ✗ | The model did not answer within 180 s (qwen3-8b-16k). |
| good-messi-recipient | good | good | Answer correctly identifies Neymar as the recipient with the most passes completed from Messi, matching the reference data. |
| good-bale-minutes | good | good | The answer correctly states Gareth Bale's total minutes from the reference data. |
| good-champion | good | good | Answer correctly identifies Barcelona as the league winner with 91 points matching the reference. |
| good-atleti-pair | good | good | The answer correctly identifies the pair with the lowest xG against per 90 (0.42) as the best, aligns with reference data, and uses proper labels. |
| good-more-xg | good | good | The answer correctly compares xG totals and labels per-90 stats accurately without contradictions. |
| good-suarez-last5 | good | good | The answer correctly identifies Luis Suárez and reports his last 5 match goals as 14, matching the reference data. |
| good-asks-which-suarez | good | bad ✗ | The answer doesn't provide the goal count but explains ambiguity instead of answering the question. |
| good-best-form | good | good | The answer correctly identifies Luis Suárez as the player with the highest form_vs_season metric and accurately explains the metric's meaning. |
