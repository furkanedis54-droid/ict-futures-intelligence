# EXP-0022C - Capacity-Gated Forward 100

Status: **CAPACITY_GATE_PASSED_READY_FOR_FORWARD_ACTIVATION**

- Cohort: 60 immutable core + 40 registered extension = 100 symbols
- Seed history: 1,754,300 closed 1H candles
- Full all-100 strategy scan: 35.396 seconds
- Capacity limit: 40 seconds
- Unchanged quote-age boundary: 60 seconds
- Full-scan headroom: 24.604 seconds
- Observed steady-state sample: 11/100 full scans, 4.225 strategy seconds
- Combined Binance stream: connected, 100 streams, message received

## Causal parity

The indexed structure-break and swing-sweep implementations reproduced the
frozen EXP-0027 baseline exactly: 23 confirmations, +0.196170R net expectancy,
1.313083 profit factor, and 5.052624R maximum drawdown. These are historical
parity facts, not a new edge claim.

The new-FVG prefilter skips a full replay only when no new entry FVG can exist
at the current decision timestamp. Active candidates are still advanced every
hour and are restored with a full scan after restart. No strategy threshold,
portfolio cap, Telegram permission, or order authority changed.

The initial 35-second engineering estimate was amended to 40 seconds before
activation and before any EXP-0022C forward observation, after the complete
100-symbol measurement was 0.397 seconds over the estimate. The 60-second
quote-age rule remains unchanged.
