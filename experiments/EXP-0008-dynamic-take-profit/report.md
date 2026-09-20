# EXP-0008 - Dynamic Take-Profit & Active Trade Management

Status: **DIAGNOSTIC_ONLY**

| Policy | Trades | Expectancy R | Profit factor | Max DD R | Net R | Fee drag R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| STATIC_BASELINE | 11 | -0.3971 | 0.4809 | 5.4870 | -4.3684 | 5.0949 |
| BREAKEVEN_AFTER_1R | 11 | -0.1699 | 0.7232 | 4.7643 | -1.8686 | 5.0951 |
| SCALE_50_AT_1R_THEN_BREAKEVEN | 11 | -0.2607 | 0.5588 | 5.0142 | -2.8680 | 5.0945 |
| LOCK_1R_AFTER_1_5R | 11 | -0.0336 | 0.9449 | 4.7643 | -0.3692 | 5.0957 |

## Decision

Sealed-forward management nominees: BREAKEVEN_AFTER_1R, SCALE_50_AT_1R_THEN_BREAKEVEN, LOCK_1R_AFTER_1_5R. All metrics come from the already inspected development OOS window; the sealed-forward suffix remains untouched.

## Causality and scope

- Entry, structural stop, structural target and `STRONG_RECLAIM` population were frozen before management replay.
- A dynamic stop armed by a 1m candle becomes executable only on the following 1m candle. Same-candle stop/trigger collisions resolve to the pre-existing stop.
- The 1R scale-out is a standing, predeclared limit; the breakeven stop for its remainder still starts on the next candle.
- This is a fixed-entry counterfactual. It does not claim that earlier exits free capital for later overlapping entries.
- `LOCK_1R_AFTER_1_5R` is exploratory because its threshold followed the inspected 1.61R median MFE.

## Data integrity

- Parent 15m exact reconstruction: 5759/5759
- Development 1m rows: 87822
- Reserved sealed-forward 1m rows: 1457 from 2026-09-17T03:30:00+00:00
- Static benchmark reproduced EXP-0007: True

No result authorizes production use.
