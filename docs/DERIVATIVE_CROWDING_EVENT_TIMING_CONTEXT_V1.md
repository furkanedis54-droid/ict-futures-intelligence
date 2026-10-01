# Derivative Crowding Event-Timing Context V1

Status: **frozen synthetic contract; not wired to annotation or decisions**

Frozen: **2026-10-01**

## Purpose and boundary

This contract retains two non-redundant ideas from the institutional backlog:
closed-bar sweep travel and funding-settlement timing. Both are descriptive
metadata. They cannot qualify, reject, rank, score, size, promote, route, exit,
or submit a trade. They do not change the frozen derivative-crowding V1
population and cannot read outcomes.

## Closed-bar sweep velocity

- The input liquidity level must already have a stable ID, causal confirmation
  time, reference price, observation start, sweep event, availability time, and
  side (`ABOVE_LEVEL` or `BELOW_LEVEL`). This module does not discover or pick
  the level.
- A sweep is unavailable until its fact is published. Level confirmation must
  precede observation start; the sweep must follow observation start.
- Report elapsed seconds, absolute overshoot in basis points, and overshoot per
  elapsed minute.
- This is coarse closed-bar travel. It is **not** millisecond sweep velocity,
  order-flow absorption, queue position, fill latency, CVD, or proof of a
  reversal. Five-minute inputs cannot support those stronger claims.

## Funding timing

- Current and prior indicative-funding snapshots must share a symbol, be
  available at the decision time, and be exactly five minutes apart.
- Report exact seconds to the exchange-provided next-funding timestamp,
  snapshot age, current/prior indicative rates, and their change per hour.
- No pre-settlement bucket, rate threshold, front-running direction, squeeze
  inference, or expected return is assigned. A passed settlement timestamp,
  late fact, or missing exact predecessor is explicit non-ready metadata.

## Causality and future use

- All timestamps are UTC; event time and availability time remain distinct.
- Decimal arithmetic is used for prices, basis points, and rates.
- Future or late facts cannot improve an earlier observation.
- The implementation is pure and has no exchange, storage, strategy, journal,
  risk, portfolio, execution, alert, or order dependency.
- Only after all natural derivative-data gates close may a separate
  outcome-blind adapter attach these fields. Initial review is limited to
  missingness, distributions, and stability. Any decision use requires a new
  preregistered ablation after adequate base OOS evidence.
