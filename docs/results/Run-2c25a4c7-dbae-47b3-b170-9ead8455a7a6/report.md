# Run report: 2c25a4c7-dbae-47b3-b170-9ead8455a7a6

## Summary

| Model | Questions | Fully correct | Mean pass rate | Avg runtime (ms) | Final score | Judge win rate |
|---|---|---|---|---|---|---|
| gemma | 15 | 93% | 0.96 | 473 | 0.85 | 67% (8/12) |
| llama | 15 | 80% | 0.89 | 502 | 0.82 | 33% (4/12) |

![Fully correct rate](pass_rate.png)

With a small question set the intervals are wide: treat gaps between models as suggestive, not significant.

## Failures by type

| Model | wrong_answer | runtime_error | timeout | crash | no_code | syntax_error | missing_function | model_error |
|---|---|---|---|---|---|---|---|---|
| gemma | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| llama | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

![Failures by type](failures.png)

## Hardest problems

| Problem | Mean pass rate | Answers |
|---|---|---|
| Number of Islands | 0.33 | 2 |
| Longest Palindrome | 0.75 | 2 |
| Climbing Stairs | 0.75 | 2 |
| Valid Palindrome | 1.00 | 2 |
| Majority Element | 1.00 | 2 |

## Judge win rates

Only pairs where both solutions passed every test are judged; pairs with unusable judge output are excluded.

![Judge win rates](judge_win_rates.png)
