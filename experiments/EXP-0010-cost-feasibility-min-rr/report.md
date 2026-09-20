# EXP-0010 - Cost-Feasibility & Min-RR Entry Thresholds

Status: **DIAGNOSTIC_ONLY**

| Policy | Trades | Vetoes | Gross Exp R | Fee R/trade | Net Exp R | PF | Max DD R | Gate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| CURRENT_BASELINE | 11 | 0 | 0.2933 | 0.4632 | -0.1699 | 0.7232 | 4.7643 | FAIL |
| COST_CAP_0_50R | 8 | 3 | 0.4346 | 0.3698 | 0.0647 | 1.1187 | 2.9715 | PASS |
| COST_CAP_0_35R | 3 | 8 | 1.3909 | 0.2792 | 1.1118 | 1000000000.0000 | 0.0000 | FAIL |
| COST_CAP_0_25R | 1 | 10 | 1.7346 | 0.2452 | 1.4894 | 1000000000.0000 | 0.0000 | FAIL |
| MIN_GROSS_RR_2_0 | 7 | 4 | -0.3571 | 0.5527 | -0.9098 | 0.0565 | 6.3687 | FAIL |
| COST_0_35R_AND_MIN_RR_2_0 | 0 | 11 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | FAIL |

## Decision

Positive-expectancy sealed-forward nominees: COST_CAP_0_50R. This fixed 11-trade development sample cannot establish edge.

## Causality and scope

- The frozen 11-trade development-OOS population uses `STRONG_RECLAIM`, static targets and causal next-bar breakeven after 1R.
- Each veto uses only signal-time entry, structural stop, structural target and declared fee assumptions.
- Every rejection carries stage `RISK_ENTRY_ECONOMICS`, a reason code, observed cost/RR values and thresholds.
- This fixed-candidate ablation does not credit filtered trades with hypothetical capital-release opportunities.
- The sealed-forward suffix was not read into the experiment window.

## Data integrity

- Parent 15m exact reconstruction: 5759/5759
- Development 1m rows: 87822
- Reserved sealed-forward 1m rows: 1457 from 2026-09-17T03:30:00+00:00
- EXP-0009 baseline reproduced: True

No result authorizes production use.
