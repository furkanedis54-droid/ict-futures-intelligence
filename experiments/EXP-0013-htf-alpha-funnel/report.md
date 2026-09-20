# EXP-0013 - HTF Alpha Funnel

Status: **DESCRIPTIVE_ONLY**

## Funnel

- 4H liquidity sweeps: 1155
- Daily-trend aligned: 513
- Daily-location aligned: 250
- 4H displacement-confirmed: 17
- Final 1H trade-plan candidates: 2

## Candidates

| Created UTC | Side | Structural RR | Estimated stop cost R | Delivery state | Cost approved |
| --- | --- | ---: | ---: | --- | --- |
| 2025-01-10T19:00:00+00:00 | BUY | 1.50 | 0.0268 | ACTIONABLE | True |
| 2025-07-22T08:00:00+00:00 | BUY | 2.39 | 0.0693 | ACTIONABLE | True |

## Rejection attribution

- `DAILY_TREND_MISMATCH`: 635
- `MSS_BODY_FRACTION_BELOW_MINIMUM`: 15
- `MSS_BREAK_EXTENSION_BELOW_MINIMUM`: 7
- `NO_4H_MSS`: 211
- `NO_DAILY_TREND`: 7
- `NO_DAILY_VALUE_RANGE`: 2
- `OUTSIDE_DAILY_VALUE_ZONE`: 261
- `RR_BELOW_MINIMUM`: 15

## Interpretation

The strict baseline produced 2 candidates from 1155 4H sweeps. This is too sparse for performance inference; it is an explainable starting point for prospective shadow lifecycle observation, not an edge result.

This run intentionally contains no PnL, expectancy or profitability claim.
The existing history is development data; pristine evaluation must be prospective.
