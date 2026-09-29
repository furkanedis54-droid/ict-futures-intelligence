# Reliable Altcoin Execution-Quality Contract

Status: **FROZEN BEFORE COLLECTION; OBSERVATION ONLY**

## Purpose

The 14-day liquidity census cannot admit a symbol using volume alone. This
contract supplies the missing prospective quote, L1, visible-depth, spread,
$10,000 book-walk, and H1-continuity evidence without changing Core-100,
strategy decisions, forward gates, alerts, or order state.

## Frozen population and cadence

Collection is bound to provisional plan SHA-256
`634f60d11a13830c263600df20d89a8abd4776ba1be040616a6c77373e2607b6`
and its 135 symbols. A changed plan requires a new contract and cannot inherit
these observations.

Four UTC buckets are expected daily: `00:30`, `06:30`, `12:30`, and `18:30`.
The 14-day window therefore expects 56 attributed rows per symbol. A missed
computer-off bucket stays missing and lowers capture rates; it is never
backfilled. Task-start lateness beyond 15 minutes is recorded but cannot be
relabeled on-time.

## Measurement semantics

- Quote capture is a valid public last-price response.
- L1 capture is a valid, non-crossed bid/ask snapshot; spread is measured
  against the midpoint in basis points.
- Depth capture means a valid 20-level public snapshot was received.
- Full fillability is separate: both BUY and SELL $10,000 visible-book walks
  must reach fill fraction 1.0. Receiving depth does not prove fillability.
- Depth slippage is the worse of the fully fillable BUY/SELL walks. Partial
  walks never enter the slippage percentile and instead fail the separately
  reported full-fill rate.
- Median spread and nearest-rank p90 spread/slippage are computed only from
  causally captured observations. Missing buckets remain in capture/full-fill
  denominators.
- H1 completeness is measured from prospectively stored closed-H1 facts over
  the declared window. Missing hours remain missing; recovered history is not
  relabeled as live.

Admission retains the existing minimum 90% quote/L1/depth capture and now also
requires 90% full $10,000 fillability. This prevents a technically successful
depth response with inadequate executable size from passing as liquid.

## Request and authority boundary

Each symbol uses six documented public-request weight units: last quote (1),
book ticker plus premium/mark context (3), and depth-20 (2). The sampler is
limited to 60 weight/minute, runs serially, and rotates deterministic symbol
order by bucket so persistent position in the plan cannot create time bias.
HTTP retry/circuit behavior must reuse the bounded public-data policy. Account,
private, order, Telegram, strategy, portfolio, and restart authority are false.

## Ordered implementation gate

The pure policy loader and aggregation contract are implemented first. Next,
add an append-only bucket collector, immutable raw files, deterministic H1
window accounting, an atomic latest aggregate, and a limited-user scheduled
task. Run a bounded smoke before enabling the four daily collection triggers.
No symbol can be called reliable or enter Discovery Shadow from this contract
alone; both the 14-day census and isolated soak must independently pass review.
