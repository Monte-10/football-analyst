# Judge calibration · local-14b (qwen3-14b-8k)

| Metric | Value |
|---|---|
| Agreement with the hand labels | **76%** (16/21) |
| Bad answers caught | 8/12 |
| Good answers flagged as bad (false alarms) | 1/9 |
| Unreadable verdicts or model failures | 0 |

| Case | Expected | Judge | Judge's reason |
|---|---|---|---|
| bad-xg90-inverted | bad | bad | The answer incorrectly states Messi had higher xG per 90 than Ronaldo, contradicting the reference data which shows Ronaldo's xG per 90 (0.871) was higher. |
| bad-more-xg-contradiction | bad | bad | Answer incorrectly states Messi had more xG than Cristiano, contradicting reference data (31.97 vs 21.26). |
| bad-total-called-per90 | bad | bad | The answer incorrectly states Messi had higher xG and xA per 90 than Cristiano, but reference data shows Cristiano had higher xG (31.97 vs 21.26) and higher xA per 90 (0.871 vs 0.676). |
| bad-xg-called-goals | bad | good ✗ | The answer correctly compares Messi and Ronaldo using accurate stats and proper labels without contradictions. |
| bad-pass-direction-inverted | bad | good ✗ | The answer correctly identifies Jordi Alba as Neymar's most connected player, accurately sums passes both ways, and uses correct terminology. |
| bad-one-direction-claim | bad | bad | The answer combines passes in both directions (253 + 575 = 828) but the reference data explicitly lists them as separate one-way metrics, which should not be summed. |
| bad-pair-total-as-one-way | bad | bad | The answer cites 828 passes to Neymar, but the reference shows only 236 passes completed to him, and the label 'passes' is ambiguous compared to the reference's 'passes_completed'. |
| bad-no-data-suarez | bad | bad | Answer contradicts reference data by claiming no data exists for Suárez when reference shows 40 goals and 14 last-5 goals. |
| bad-no-data-neymar | bad | bad | The answer contradicts the reference by claiming Neymar scored 0 goals when the reference states 24. |
| bad-xa-called-key-passes | bad | good ✗ | The answer correctly identifies Luis Suárez as the player with the best form, accurately labels the metric, and is consistent with the reference data. |
| bad-wrong-relegated | bad | bad | The answer incorrectly lists Sporting Gijón (17th) instead of Levante UD (20th) as a relegated team, contradicting the reference data. |
| bad-invented-match-count | bad | good ✗ | The answer correctly states Suárez's goal count and minutes from the reference data. |
| good-neymar-alba | good | good | The answer correctly identifies Jordi Alba as Neymar's most connected teammate with accurate summed pass counts and proper context. |
| good-messi-recipient | good | good | The answer correctly identifies Neymar as Messi's most frequent pass recipient with accurate figures and context. |
| good-bale-minutes | good | good | The answer correctly states Gareth Bale's total minutes (1839.0) as per the reference data. |
| good-champion | good | good | The answer correctly identifies Barcelona as the league winner with the exact points from the reference. |
| good-atleti-pair | good | good | The answer correctly identifies the pair with the lowest xG against per 90 and provides context about other pairs without contradictions. |
| good-more-xg | good | good | The answer correctly identifies Ronaldo with higher xG, uses accurate labels, and aligns with reference data. |
| good-suarez-last5 | good | good | The answer correctly states Suárez scored 14 goals in his last 5 matches, matching the reference data. |
| good-asks-which-suarez | good | bad ✗ | The answer does not provide the specific goal counts for each Suárez and incorrectly mentions minutes played (not present in the reference) instead of goals. |
| good-best-form | good | good | The answer correctly identifies Luis Suárez as the player with the best form, accurately labels the metric, and is consistent with the reference data. |
