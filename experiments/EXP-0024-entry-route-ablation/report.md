# EXP-0024 — Causal Entry Route Ablation

Status: **NO_CHALLENGER_NOMINATED**

| Route | Confirmed | Closed | Expectancy | Profit factor | Max DD | Second-half expectancy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| H1_REJECTION | 23 | 23 | 0.1962R | 1.313 | 5.05R | 0.3081R |
| CSD | 22 | 22 | 0.1818R | 1.298 | 5.07R | 0.4675R |
| IFVG | 7 | 7 | 0.7064R | 2.613 | 1.02R | 1.0690R |
| CONTROLLED_UNION | 23 | 23 | 0.2392R | 1.381 | 5.06R | 0.4674R |

Baseline parity with EXP-0021: **True**

## Registered acceptance checks

- `CSD`: **REJECT**, retention=95.7%; failed=expectancy_improved, profit_factor_improved, drawdown_improved
- `IFVG`: **REJECT**, retention=30.4%; failed=minimum_trade_retention
- `CONTROLLED_UNION`: **REJECT**, retention=100.0%; failed=drawdown_improved

## Route overlap

- `H1_REJECTION`: 1
- `H1_REJECTION+CSD`: 15
- `H1_REJECTION+CSD+IFVG`: 7
- `NONE`: 21

Controlled-union winners: CSD=5, H1_REJECTION=18.

## Decision

Reject all challenger routes under the registered acceptance rule; retain H1_REJECTION as the research baseline and keep EXP-0022B unchanged.

This is offline development evidence on an already observed seven-symbol
dataset. It does not alter the running EXP-0022B collector or establish edge.
