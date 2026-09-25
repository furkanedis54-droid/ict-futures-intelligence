# EXP-0042 — 100-Symbol Outcome-Blind Feasibility

Status: **BLIND_FEASIBILITY_PASSED**

The frozen mechanism produced 393 full-window executable references at 256
distinct 4H confirmation timestamps. The registered count windows contain 43
development confirmations across 34 symbols and 93 held-out confirmations
across all 20 reserved symbols. Maximum single-symbol shares are 6.98% and
8.60%, so the registered 30/20 count, breadth, and concentration gates pass.

This is supply evidence, not edge evidence. No PnL, return, win rate,
expectancy, profit factor, MFE, MAE, funding, or exit result was read.

## Funnel and attrition

- Daily FVGs: 14,269
- Same-direction causally owned FVGs: 10,018
- First touches: 9,397
- Partial first touches: 6,339
- Closed 4H re-displacements: 439
- Next-H1 executable references: 393
- Full first-touch invalidations: 3,058
- Distal-edge invalidations after partial touch: 2,424
- Expired without 4H re-displacement: 2,665
- Daily-thesis invalidations: 792
- Destination unavailable: 39
- Still pending at the data boundary: 26

The dominant bottleneck is not finding Daily imbalances. It is preserving a
clean partial first rebalance long enough to obtain causal 4H re-displacement.
This is an architectural diagnostic only; the expiry or invalidation rules must
not be loosened in response to these counts.

## Frequency and overlap

- Median system interarrival: 44 hours
- Maximum observed system drought: 488 hours
- Incumbent same-bar sweep/reclaim tags: 48
- EXP-0040 same-bar breakout-confirmation tags: 7

Tags never changed eligibility. Event-level EXP-0038 overlap is explicitly
unavailable: that family has a frozen ten-symbol 1m cohort and its committed
reports retain aggregates rather than comparable event rows. This limitation is
carried forward instead of being estimated or silently treated as zero.

## Causality and data integrity

All 100 hash-pinned H1 datasets were contiguous. Six real prefix comparisons
(BTC, ETH, and XRP at 50% and 75% cutoffs) exactly matched their eligible facts
from the full run. The report therefore passes the registered supply,
concentration, data-contiguity, and future-suffix checks.

The next gate is to preregister the negative controls and cost-aware
chronological OOS protocol. Outcomes, runtime changes, and live orders remain
closed.
