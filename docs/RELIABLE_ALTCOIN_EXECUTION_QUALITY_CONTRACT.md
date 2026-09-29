# Reliable Altcoin Execution-Quality Contract

Status: **IMPLEMENTED; FIRST REGISTERED BUCKET VALIDATED**

The first natural full-cohort bucket (`2026-09-29T12:30Z`) completed at
`12:43:15Z`. All 135 symbols captured quote, L1, and depth; 85 supported a full
two-sided $10,000 visible-book walk and 50 were explicitly shallow. All 540
public requests succeeded with no retry, 418, 429, network, or terminal failure.
The serial span was 793.65 seconds, median/p90 spread was 3.30/6.59 bps, and p90
slippage among fully fillable books was 23.29 bps. Coverage reconciled 1/1 with
zero missing buckets and orders false.

The first aggregate also exposed a preregistration defect: using census calendar
days would include six buckets before sampler activation, capping the best
possible 14-day capture rate at 50/56 = 89.29%, below the frozen 90% gate. This
was repaired without deleting evidence or lowering the threshold. Expected
execution samples are now the first 56 registered buckets beginning at the
frozen collection epoch; pre-epoch absence remains historical context, not an
impossible operational denominator. The aggregate is rebuilt on every normal
dispatcher wake, so a closed missing bucket enters the denominator even when no
new successful sample exists.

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

Windows scheduling uses a 15-minute local dispatcher rather than fixed local
translations of UTC. The runner evaluates the current aware UTC timestamp and
is a no-op outside a registered window. This remains correct across host DST
changes; `StartWhenAvailable` is intentionally disabled so a missed bucket is
not replayed later. The 15-minute lateness ceiling is upper-bound exclusive, so
the next dispatcher tick cannot select the same bucket. An immutable bucket's
path is checked before request configuration or any venue call; an existing
file is an idempotent zero-exit no-op.

Each aggregate also carries a read-only `latest_bucket` health attestation. It
reports collection duration, exact quote/L1/depth and two-sided full-fill
counts, attributed reason counts, and bounded request telemetry. Bucket health
requires the capture floors and zero request failure events; shallow books stay
visible but do not masquerade as transport failure. This attestation changes no
admission, strategy, portfolio, or order decision.

The serial collector has a 1,200-second monotonic runtime deadline. It checks
the deadline before beginning each new symbol and fails visibly before the
Windows task's 25-minute hard stop. Partial buckets are never persisted, so an
outage cannot leave an old success status plus incomplete evidence disguised as
a valid collection.

Every symbol row records its deterministic collection index and aware UTC
capture start/completion timestamps. Validation requires contiguous indexes,
serial non-overlap, and containment within the sample bounds. Latest-bucket
health exposes the complete symbol-capture span and maximum single-symbol
duration, so the 135-symbol serial pass is never described as one simultaneous
snapshot. Per-bucket rotation distributes early and late sampling positions
over the longitudinal window.

Every normal dispatcher wake also atomically refreshes a separate closed-bucket
coverage report. Once a registered 15-minute window closes, an absent immutable
file is listed explicitly as missing; the report never backfills it and never
overwrites the task's last concrete failure detail. This makes computer-off,
scheduler, and silent non-run gaps observable before a later aggregate happens
to be created.

Operational missed-bucket alerting begins at the frozen first eligible epoch,
`2026-09-29T12:30:00Z`. Earlier buckets in the longitudinal census remain
missing and therefore continue to reduce admission metrics, but they predate
sampler activation and are not mislabeled as scheduler incidents.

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
  the exact epoch-bound interval. Expected bars are hourly closes strictly after
  the epoch and no later than the aggregate time; duplicate rows cannot inflate
  completeness. Missing hours remain missing; recovered history is not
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

## Implemented collection boundary

The pure policy loader, aggregation contract, append-only bucket collector,
immutable raw files, deterministic H1 window accounting, atomic latest
aggregate, and limited-user scheduled dispatcher are implemented. A two-symbol
live smoke completed with eight successful public requests and no order
authority. Both symbols returned quote/L1/depth; one fully supported the
two-sided $10,000 walk while the other was correctly marked
`DEPTH_NOT_FULLY_FILLABLE`.

The Windows task wakes every 15 minutes but is a UTC-aware no-op outside the
four registered buckets. It is limited-user, ignores overlapping instances,
does not use `StartWhenAvailable`, and has a 25-minute ceiling. The next gate is
the first complete registered 135-symbol bucket and its atomic aggregate. No
symbol can be called reliable or enter Discovery Shadow from this contract
alone; both the 14-day census and isolated soak must independently pass review.
