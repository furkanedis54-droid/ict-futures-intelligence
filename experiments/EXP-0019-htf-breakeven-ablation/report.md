# EXP-0019 - HTF Breakeven After 1R Ablation

Status: **REJECTED**

| Variant | Closed | Net expectancy | Profit factor | Max DD | Second-half expectancy |
| --- | ---: | ---: | ---: | ---: | ---: |
| BASELINE | 50 | -0.2052R | 0.753 | 23.10R | -0.3076R |
| BREAKEVEN_AFTER_1R | 50 | -0.2015R | 0.671 | 17.89R | -0.3441R |

## Transition diagnostics

- Baseline losses converted to breakeven: 11
- Baseline target wins converted to breakeven: 4
- Baseline target wins converted to loss: 0

## Decision

Reject BREAKEVEN_AFTER_1R. Keep baseline management and return to 4H reclaim/1H entry-quality research.

The management stop activates only after a closed 1H threshold candle and is
effective from the next candle. This is development evidence, not production
or pristine OOS approval.
