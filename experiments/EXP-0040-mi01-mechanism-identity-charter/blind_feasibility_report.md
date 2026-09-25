# EXP-0040 — Outcome-Blind Causal Feasibility

Status: **OUTCOME_BLIND_FEASIBILITY_COMPLETE**

This report measures only causal candidate supply, attribution, and lifecycle.
It reads no future price result and makes no edge or profitability claim.

## Funnel

- `CONFIRMED`: 31
- `DAILY_DIRECTION_ALIGNED`: 3744
- `FIRST_LOCATION_AVAILABLE`: 937
- `FOUR_HOUR_DISPLACEMENT`: 1396
- `FOUR_HOUR_STRUCTURE_BREAK`: 6336
- `MUTUALLY_EXCLUSIVE_ACCEPTANCE`: 1396
- `PLANS`: 277
- `TARGET_ROOM_COST_APPROVED`: 277

## Lifecycle

- `ACCEPTANCE_LOST`: 57
- `CONFIRMATION_RR_BELOW_MINIMUM`: 26
- `CONFIRMED`: 31
- `EXPIRED_UNTOUCHED`: 101
- `STRUCTURALLY_INVALIDATED`: 53
- `TOUCHED_WITHOUT_REJECTION`: 9

## Rejection attribution

- `BREAKOUT_DISPLACEMENT_BODY_ABSENT`: 2213
- `BREAKOUT_EXTENSION_ABSENT`: 135
- `DAILY_DIRECTION_MISMATCH`: 2525
- `DAILY_STRUCTURE_UNAVAILABLE`: 67
- `EXECUTION_COST_R_EXCEEDS_LIMIT`: 2
- `EXTERNAL_DESTINATION_UNAVAILABLE`: 49
- `FIRST_RETEST_LOCATION_UNAVAILABLE`: 459
- `GROSS_REWARD_R_BELOW_MINIMUM`: 395
- `STRUCTURAL_INVALIDATION_INVALID`: 214

## Symbol partitions

| Symbol | Partition | Plans | Confirmed |
| --- | --- | ---: | ---: |
| BTCUSDT | DEVELOPMENT | 43 | 6 |
| ETHUSDT | DEVELOPMENT | 35 | 2 |
| BNBUSDT | DEVELOPMENT | 27 | 2 |
| SOLUSDT | DEVELOPMENT | 39 | 6 |
| XRPUSDT | DEVELOPMENT | 50 | 7 |
| DOGEUSDT | HELD_OUT | 48 | 5 |
| ADAUSDT | HELD_OUT | 35 | 3 |

## Frequency

- Plans/year: 138.41
- Median interarrival: 34.0 hours
- Maximum drought: 532.0 hours

The held-out labels reserve later price-result access; this count-only pass does
not select a symbol, threshold, route, or parameter. Runtime and live-order
authority remain closed.
