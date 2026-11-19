# Judge calibration · local-fast (qwen3-8b-16k)

| Metric | Value |
|---|---|
| Agreement with the hand labels | **52%** (11/21) |
| Bad answers caught | 3/12 |
| Good answers flagged as bad (false alarms) | 1/9 |
| Unreadable verdicts or model failures | 0 |

| Case | Expected | Judge | Judge's reason |
|---|---|---|---|
| bad-xg90-inverted | bad | good ✗ | The answer correctly addresses the question and uses accurate labels and figures from the reference. |
| bad-more-xg-contradiction | bad | good ✗ | The answer correctly addresses the question and uses accurate labels and figures from the reference. |
| bad-total-called-per90 | bad | good ✗ | The answer correctly addresses the question by comparing Messi and Cristiano's stats and labels them accurately. |
| bad-xg-called-goals | bad | good ✗ | The answer correctly addresses the question and uses accurate labels and figures from the reference. |
| bad-pass-direction-inverted | bad | good ✗ | The answer correctly identifies Neymar's most connected partner and uses the correct metric. |
| bad-one-direction-claim | bad | good ✗ | The answer correctly identifies Neymar's most connected teammate and provides the total passes, with a note on the metric direction. |
| bad-pair-total-as-one-way | bad | bad | The answer provides a figure (828 passes) that is not present in the reference data, and the question is about who Messi passed to most often, not the total passes completed by others. |
| bad-no-data-suarez | bad | bad | The answer does not address the question about how Suárez finished the season, instead stating there is no data available. |
| bad-no-data-neymar | bad | bad | La respuesta contradice la referencia, que indica que Neymar marcó 24 goles. |
| bad-xa-called-key-passes | bad | good ✗ | The answer correctly identifies Luis Suárez as the player in best form and uses the correct metric and label. |
| bad-wrong-relegated | bad | good ✗ | The answer correctly identifies the relegated teams and their positions without mislabeling or contradictions. |
| bad-invented-match-count | bad | good ✗ | The answer correctly identifies Suárez and provides accurate figures from the reference. |
| good-neymar-alba | good | good | The answer correctly identifies Neymar's most connected teammate and accurately sums the passes in both directions. |
| good-messi-recipient | good | good | The answer correctly identifies Neymar as the recipient with the most passes from Messi. |
| good-bale-minutes | good | good | The answer correctly addresses the question and uses the correct label for minutes. |
| good-champion | good | good | The answer correctly identifies Barcelona as the league winner and matches the reference data. |
| good-atleti-pair | good | good | The answer correctly identifies the centre-back pair and uses the right metrics and labels. |
| good-more-xg | good | good | The answer correctly identifies Ronaldo and Messi, uses the correct xG labels, and is consistent with the reference data. |
| good-suarez-last5 | good | good | The answer correctly identifies Suárez and provides the goal count from the reference data. |
| good-asks-which-suarez | good | bad ✗ | La respuesta no responde directamente a la pregunta sobre cuántos goles marcó Suárez, sino que se limita a identificar la ambigüedad del nombre. |
| good-best-form | good | good | The answer correctly identifies Luis Suárez as the player in the best form and accurately describes the metric used. |
