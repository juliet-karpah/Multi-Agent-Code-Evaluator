# Run report: 86f4e8d6-8bd1-4df4-a6c2-3ca7e7df0684

## Summary

| Model | Questions | Fully correct | Mean pass rate | Avg runtime (ms) | Final score | Judge win rate |
|---|---|---|---|---|---|---|
| gemma | 15 | 93% | 0.96 | 476 | 0.85 | 69% (9/13) |
| llama | 15 | 87% | 0.92 | 524 | 0.82 | 31% (4/13) |

![Fully correct rate](pass_rate.png)

With a small question set the intervals are wide: treat gaps between models as suggestive, not significant.

## Failures by type

| Model | wrong_answer | runtime_error | timeout | crash | no_code | syntax_error | missing_function | model_error |
|---|---|---|---|---|---|---|---|---|
| gemma | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| llama | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

![Failures by type](failures.png)

## Hardest problems

| Problem | Mean pass rate | Answers |
|---|---|---|
| Number of Islands | 0.33 | 2 |
| Climbing Stairs | 0.75 | 2 |
| Valid Palindrome | 1.00 | 2 |
| Majority Element | 1.00 | 2 |
| Contains Duplicate | 1.00 | 2 |

## Judge win rates

Only pairs where both solutions passed every test are judged; pairs with unusable judge output are excluded.

![Judge win rates](judge_win_rates.png)
