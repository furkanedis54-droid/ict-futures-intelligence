# EXP-0014 - Frozen HTF Multi-Asset Candidate Density

Status: **DENSITY_INSUFFICIENT**

| Symbol | 4H sweeps | Candidates | Cost approved | Candidates/year |
| --- | ---: | ---: | ---: | ---: |
| BTCUSDT | 1155 | 2 | 2 | 1.00 |
| ETHUSDT | 1138 | 1 | 1 | 0.50 |
| BNBUSDT | 1131 | 1 | 1 | 0.50 |
| SOLUSDT | 1117 | 0 | 0 | 0.00 |
| XRPUSDT | 1101 | 1 | 1 | 0.50 |
| DOGEUSDT | 1109 | 1 | 1 | 0.50 |
| ADAUSDT | 1088 | 3 | 3 | 1.50 |

## Aggregate

- Symbols: 7
- 4H sweeps: 7839
- Candidates: 9
- Cost-approved candidates: 9
- Portfolio candidates/year: 4.50
- Median estimated stop cost: 0.0276R
- Maximum estimated stop cost: 0.2245R

## Rejection attribution

- `DAILY_TREND_MISMATCH`: 4317
- `INVALID_PRICE_GEOMETRY`: 2
- `MSS_BODY_FRACTION_BELOW_MINIMUM`: 109
- `MSS_BREAK_EXTENSION_BELOW_MINIMUM`: 22
- `NO_1H_FVG`: 2
- `NO_4H_MSS`: 1344
- `NO_DAILY_TREND`: 83
- `NO_DAILY_VALUE_RANGE`: 11
- `OUTSIDE_DAILY_VALUE_ZONE`: 1821
- `RR_BELOW_MINIMUM`: 119

## Decision

Candidate density remains operationally insufficient. Do not promote or threshold-mine; run a registered one-factor identity ablation next.

This is a candidate-density and cost-feasibility audit, not a PnL, expectancy,
or edge result. The fixed current-major universe also carries survivorship bias
and cannot support a portfolio profitability claim.
