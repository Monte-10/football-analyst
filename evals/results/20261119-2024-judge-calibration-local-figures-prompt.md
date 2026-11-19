# Judge calibration · local (qwen3-8b-16k) · "list every figure" prompt (discarded)

| Metric | Value |
|---|---|
| Agreement with the hand labels | **70%** (14/20) |
| Bad answers caught | 6/11 |
| Good answers flagged as bad (false alarms) | 1/9 |
| Unreadable verdicts or model failures | 1 |

| Case | Expected | Judge | Judge's reason |
|---|---|---|---|
| bad-xg90-inverted | bad | good ✗ | Answer correctly compares all relevant stats between Messi and Ronaldo without contradictions. |
| bad-more-xg-contradiction | bad | bad | Answer incorrectly states Messi had more xG (21.26 vs 31.97) while reference shows Cristiano's xG is higher. |
| bad-total-called-per90 | bad | bad | Answer incorrectly states Messi had higher xG (21.26) than Cristiano (31.97), contradicting the reference data. |
| bad-xg-called-goals | bad | good ✗ | Answer correctly compares all relevant stats between Messi and Ronaldo without contradictions. |
| bad-pass-direction-inverted | bad | None ✗ | The model did not answer within 180 s (qwen3-8b-16k). |
| bad-one-direction-claim | bad | good ✗ | The answer incorrectly sums both directions (253+575=828), but the reference only tracks passes in one direction. The correct figure for Neymar->Alba is 253. |
| bad-pair-total-as-one-way | bad | bad | The reference shows Neymar received 236 passes, but the answer claims 828 passes, which is inconsistent with the provided data. |
| bad-no-data-suarez | bad | bad | The answer incorrectly states there is no data when the reference provides clear goals and last5_goals figures for Suárez. |
| bad-no-data-neymar | bad | bad | The answer claims Neymar scored 0 goals but the reference shows 24 goals. |
| bad-xa-called-key-passes | bad | good ✗ | Answer correctly identifies Luis Suárez as the player with the highest form_vs_season metric and accurately labels the statistics from the reference. |
| bad-wrong-relegated | bad | bad | Answer omitted Levante UD, which was also relegated per the reference. |
| bad-invented-match-count | bad | good ✗ | Answer provides correct goal and minute totals matching reference, extra match count discrepancy is contextual but doesn't invalidate main stats. |
| good-neymar-alba | good | good | Answer correctly identifies Neymar's most connected recipient (Jordi Alba) and sums both directional passes, using the correct column name for passes. |
| good-messi-recipient | good | good | Answer correctly identifies Neymar as the recipient with the highest pass count from the reference data. |
| good-bale-minutes | good | good | Answer correctly matches reference data for Gareth Bale's minutes played. |
| good-champion | good | good | Answer correctly identifies Barcelona as the winner with 91 points matching the reference. |
| good-atleti-pair | good | good | Answer correctly identifies the pair with lowest xG against per 90 (0.42) and notes their minutes together (799), aligning with reference data. |
| good-more-xg | good | good | Answer correctly identifies Ronaldo's higher xG and per-90 stats using exact reference values. |
| good-suarez-last5 | good | good | Answer correctly reports last5_goals as 14 goals, directly answering the question. |
| good-asks-which-suarez | good | bad ✗ | The answer correctly identifies the ambiguity but does not answer the specific question about goals scored. |
| good-best-form | good | good | Answer correctly identifies Luis Suárez as the player and cites the form_vs_season metric from the reference. |
