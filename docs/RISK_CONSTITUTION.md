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

## Decision vocabulary

`APPROVE`, `APPROVE_WITH_REDUCED_SIZE`, `WAIT_FOR_DATA`, `VETO`.

Each result includes permitted risk/quantity, binding constraints, reason codes, evidence, policy version, and decision timestamp. A veto is terminal for that decision instance; strategy cannot resubmit unchanged inputs to bypass it.

## Deferred research

Numerical risk limits, sizing curve, correlation model, beta estimation, stress scenarios, trailing/partial policies, and kill-switch recovery procedure require later empirical/operational decisions. They are not selected in Phase 0.
