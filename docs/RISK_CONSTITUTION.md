# Risk Constitution

Risk is an independent authority, not a feature of the strategy score.

## Mandate

The strategy proposes a thesis and structural invalidation. Risk decides whether the account may express that thesis and at what maximum size. Portfolio and execution retain separate veto authority.

## Invariants

- No position without a valid, reachable structural invalidation level.
- Volatility/ATR may test stop plausibility; it cannot replace thesis invalidation with an arbitrary multiple.
- Position size derives from allowed account risk, stop distance, fees/slippage/funding assumptions, venue precision, and worst-case policy.
- Model confidence or setup quality cannot scale beyond explicit risk caps.
- Minimum net reward/risk is calculated after expected costs and target feasibility.
- Daily loss, drawdown, gross/net directional exposure, per-asset, correlated cluster, and venue limits are explicit versioned policies.
- Missing/invalid account or market data fails closed.

## Execution-cost feasibility v1

`ExecutionCostFeasibilityGuard` is a pure shared veto used by live and
backtest orchestration after structural-stop validation and before order
creation. It never moves the structural stop or target.

Per-unit round-trip commission and assumed slippage are divided by the
entry-to-structural-stop distance, producing a quantity-independent cost in R.
The versioned v1 safety policy vetoes when either condition holds:

- estimated entry-plus-stop cost is at least `1.0R`
  (`EXECUTION_COST_R_EXCEEDS_LIMIT`), or
- structural target reward after estimated entry-plus-target cost is below
  `1.0R` (`NET_REWARD_R_BELOW_MINIMUM`).

Both limits and all cost assumptions are explicit configuration. They are
safety constraints, not parameters optimized on the final OOS set. A veto is
recorded at stage `EXECUTION_COST_FEASIBILITY` with cost R, net reward R, and
policy version.

## Shadow portfolio/inventory policy v1

The forward collector applies an observation-only aggregate authority after
per-trade risk and before paper execution. Each open approved thesis reserves
`1R`. Limits are `1R` per symbol, `2R` in one direction, `2R` in the static
shared crypto-beta cluster and `3R` total. Same-direction accumulation therefore
cannot silently multiply nominal single-trade risk.

This is a safety policy, not alpha and not a measured correlation model.
Candidates vetoed for `SYMBOL_RISK_LIMIT`, `DIRECTIONAL_RISK_LIMIT`,
`CLUSTER_RISK_LIMIT`, `TOTAL_OPEN_RISK_LIMIT`, or `MISSING_CLUSTER` remain
observable. They cannot enter paper execution and cannot be resurrected by a
later layer. The original frozen prospective branch remains separate for a
fair counterfactual comparison until explicit promotion evidence exists.

## Decision vocabulary

`APPROVE`, `APPROVE_WITH_REDUCED_SIZE`, `WAIT_FOR_DATA`, `VETO`.

Each result includes permitted risk/quantity, binding constraints, reason codes, evidence, policy version, and decision timestamp. A veto is terminal for that decision instance; strategy cannot resubmit unchanged inputs to bypass it.

## Deferred research

Numerical risk limits, sizing curve, correlation model, beta estimation, stress scenarios, trailing/partial policies, and kill-switch recovery procedure require later empirical/operational decisions. They are not selected in Phase 0.
