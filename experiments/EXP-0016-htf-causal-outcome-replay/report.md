# EXP-0016 - HTF Causal Outcome Replay

Status: **RESEARCH_GATE_FAILED**

## Overall realized outcomes

- Cost-approved candidates: 60
- Filled orders: 50
- Closed trades: 50
- Net expectancy: -0.2052R
- Profit factor: 0.753
- Net R: -10.26R
- Fee drag: 2.80R
- Max signal-level drawdown: 23.10R
- Maximum concurrent filled trades: 3

## Outcome attribution

- `ENTRY_BAR_STOP_AMBIGUITY`: 2
- `EXPIRED_UNFILLED`: 10
- `STOP_LOSS`: 37
- `TAKE_PROFIT`: 11

## Per symbol

| Symbol | Closed | Expectancy | Profit factor | Max DD |
| --- | ---: | ---: | ---: | ---: |
| ADAUSDT | 7 | 0.0134R | 1.015 | 6.28R |
| BNBUSDT | 6 | 0.8297R | 2.528 | 2.24R |
| BTCUSDT | 7 | -1.1133R | 0.000 | 7.79R |
| DOGEUSDT | 8 | -0.4878R | 0.467 | 6.30R |
| ETHUSDT | 5 | 0.2642R | 1.433 | 3.05R |
| SOLUSDT | 9 | 0.0586R | 1.080 | 5.55R |
| XRPUSDT | 8 | -0.6854R | 0.241 | 6.19R |

## Decision

Research acceptance gate failed. Keep production unchanged and use the attributed segments to register one-factor improvements; do not tune multiple thresholds on this history.

This is development evidence, not pristine OOS or production approval. See the
manifest for intrabar, portfolio, universe, and selection-bias limitations.
