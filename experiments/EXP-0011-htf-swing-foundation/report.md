# EXP-0011 - HTF Swing Foundation Audit

Status: **DATA_NOT_READY**

## Checks

- `VENUE_MATCH`: **PASS** — research=BINANCE_USD_M_FUTURES live=BINANCE_USD_M_FUTURES
- `MINIMUM_1H_COVERAGE`: **PASS** — observed=17543 required=17520
- `MINIMUM_4H_COVERAGE`: **PASS** — observed=4385 required=4380
- `MINIMUM_DAILY_COVERAGE`: **PASS** — observed=730 required=730
- `EXACT_1H_TO_4H_OVERLAP`: **FAIL** — exact=4384 common=4385

## Coverage

- 1H: 17543 rows, 730.96 days
- 4H native: 4385 rows
- 4H reconstructed: 4385 rows
- Daily reconstructed: 730 rows
- Exact common 4H bars: 4384/4385

## Decision

Coverage and venue checks pass, but the independently downloaded native 4H stream contradicts its constituent 1H bars. EXP-0011 remains failed; quarantine native HTF data and validate a separately preregistered canonical-1H policy.

This audit intentionally reports no expectancy or profitability metric.
