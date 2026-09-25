# EXP-0041 — EXP-0040 Development Post-mortem

Status: **COMPLETE_DIAGNOSTIC_ONLY**

- Trades: **68**
- Effective N: **61.98**
- Mean net R (1x/2x/3x): **-0.1498 / -0.2305 / -0.3112**
- 2x profit factor: **0.7433**
- 2x max drawdown: **19.98R**
- Stop share: **77.94%**
- Held-out accessed: **False**

## Fixed diagnostic checks

- `minimum_trade_count_passed`: YES
- `minimum_effective_n_passed`: YES
- `minimum_symbol_breadth_passed`: YES
- `concentration_gate_passed`: YES
- `weakness_present_at_base_1x_cost`: YES
- `cost_stress_monotonically_worsens_mean`: YES
- `two_x_lower_bound_not_positive`: YES
- `profit_factor_below_one`: YES
- `drawdown_gate_failed`: YES
- `three_x_mean_not_positive`: YES
- `stop_dominated`: YES

## Diagnosis

- `SAMPLE_AND_BREADTH_GATES_PASSED_SO_INSUFFICIENT_N_IS_NOT_THE_PRIMARY_FAILURE`
- `NEGATIVE_AT_BASE_COST_SO_STRESS_COST_IS_AN_AGGRAVATOR_NOT_THE_SOLE_CAUSE`
- `STOP_DOMINANCE_AND_DRAWDOWN_ARE_MATERIAL_BUT_AGGREGATES_CANNOT_IDENTIFY_THE_CAUSAL_REPAIR`
- `EDGE_PROFIT_FACTOR_DRAWDOWN_AND_3X_STRESS_GATES_FAILED_TOGETHER`
- `HELD_OUT_REMAINS_UNOPENED_AND_CANNOT_BE_USED_FOR_RESCUE`

## Architectural oversight

- Any trade-level, symbol, side, or regime drill-down now would be outcome-informed subgroup mining.
- Changing the stop or entry after observing 53 stops would create design bias, not validation.
- The current 100-symbol cohort retains survivorship and single-venue limitations.
- Aggregate means cannot isolate commission, slippage, and funding contributions exactly.
- A new playbook would add interaction and portfolio-correlation risk before it proves standalone edge.

Terminal decision: **CLOSE_EXP0040_SPECIFICATION_NO_RESCUE**.

This diagnostic reads only the immutable aggregate development report. It does
not rerun prices, open held-out evidence, inspect subgroups, or test a rescue.
The stop count is evidence of a symptom, not proof of which rule caused it.
