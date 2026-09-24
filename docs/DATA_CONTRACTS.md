# Data and Domain Contracts

This document defines the initial language and invariants. It is a design contract, not yet a frozen Python API. Phase 1 will implement only market-data and quality/replay subsets.

## Common value objects

All persisted contracts include `schema_version`. IDs are stable strings/UUIDs; enums are closed and versioned. Prices, quantities, fees, and tick/step comparisons use explicit precision rules.

| Type | Required fields | Core invariants |
| --- | --- | --- |
| `InstrumentId` | venue, market_type, base, quote, venue_symbol | Canonical identity is not inferred from display symbol |
| `Timeframe` | duration, alignment policy | Fixed and validated; no ambiguous `1M` |
| `Price` / `Quantity` | decimal value, unit/instrument | Finite, non-negative where applicable |
| `DataLineage` | source, dataset_version, schema_version, collected_at, transform_version | Every derived record traces to inputs |
| `EvidenceRef` | fact_type, fact_id, observed_at, available_at | `available_at <= decision_time` |

## Phase 1 market-data contracts

### `Candle`

Fields: `instrument`, `timeframe`, `open_time`, `close_time`, `available_at`, `open`, `high`, `low`, `close`, `base_volume`, optional `quote_volume`, `trade_count`, `is_closed`, `lineage`.

Invariants: UTC; `open_time < close_time <= available_at`; OHLC consistency (`low <= open/close <= high`); non-negative volume; unique `(instrument, timeframe, open_time, dataset_version)`; closed-only consumers reject forming candles.

### `TradeTick`

Fields: `instrument`, venue trade ID, `event_time`, `available_at`, `price`, `quantity`, aggressor classification plus provenance, `lineage`.

Invariants: stable deduplication key; positive price/quantity; aggressor may be `UNKNOWN` rather than guessed.

### `MarketDataBatch`

Fields: instrument/timeframe/interval, ordered records, dataset manifest reference, quality report reference.

Invariants: ordering is explicit; interval bounds and inclusion semantics are declared; duplicates and gaps are reported, not silently repaired.

### `DataQualityReport`

Fields: scope, checked_at, status (`VALID`, `DEGRADED`, `INVALID`), issue list, counts, interval coverage, max staleness, policy version.

Each issue has code, severity, affected interval/records, evidence, and remediation status. `INVALID` blocks trading. Missing optional contextual data may produce `DEGRADED` plus explicit availability flags rather than fabricated values.

### `DatasetManifest`

Fields: immutable `dataset_version`, source/venue, instruments, data types, interval, schema/transform versions, availability policy, partitions with checksums/row counts, created_at, parent version if any.

## Future domain contracts (not implemented in Phase 1)

| Contract | Purpose | Essential fields |
| --- | --- | --- |
| `MarketSnapshot` | Decision-time, point-in-time view | `as_of`, latest closed data refs, quality, feature-set version |
| `SwingPoint` | Causally confirmed structural pivot | price/time, high/low, confirmation time, strength/method |
| `MarketStructure` | HH/HL/LH/LL and internal/external state | as-of, swings, trend/state, evidence |
| `LiquidityLevel` | BSL/SSL/EQH/EQL/session/HTF level | side, price/zone, origin, freshness, status, evidence |
| `LiquidityEvent` | Sweep/grab/reclaim observation | level ref, penetration, wick/close, reclaim window, timestamps |
| `POI` | FVG/OB/breaker/mitigation zone | bounds, direction, origin, touches, freshness, status |
| `ICTContext` | Structured ICT facts at an instant | structure, liquidity, location, displacement, targets, warnings |
| `SetupCandidate` | Playbook-specific developing opportunity | ID, playbook/version, direction, lifecycle state, hard/supportive evidence, expiry |
| `TradePlan` | Proposed, not authorized trade | entry policy, structural invalidation, targets, expected R/costs, provenance |
| `RiskDecision` | Independent account/thesis verdict | decision, allowed risk/size, veto/warnings, reason codes |
| `PortfolioDecision` | Aggregate exposure verdict | decision/cap, exposure snapshot, reason codes |
| `ExecutionDecision` | Venue feasibility verdict | decision, order policy, estimated costs/slippage, reason codes |
| `PositionState` | Point-in-time position truth | fills, quantity, average price, risk, realized/unrealized PnL |
| `TradeResult` | Closed outcome and path metrics | realized R/PnL, fees/funding, MFE/MAE, exit reasons |

## Shadow exit-target research contracts

`TargetLevel` and `ExitPlan` are implemented as immutable point-in-time
research values. Their presence does not authorize an order or modify the
production `TradeSignal` target.

- `TargetLevel` records price, semantic target type, timeframe, allocation,
  expected R, source reference, and the source fact's UTC `available_at`.
- `ExitPlan` records the signal identity fields, entry and structural stop,
  ordered targets, policy and policy version, creation time, and `shadow` flag.
- Every source fact must be available no later than plan creation. Allocations
  sum to one, targets are strictly ordered in trade direction, and expected R
  must be derivable from the frozen entry and stop.
- `COUNTER_FVG` identifies an imbalance objective and is never classified as
  external liquidity. `EXTERNAL_LIQUIDITY` is sourced from an active EQH/EQL
  pool; `HTF_LIQUIDITY` is sourced from a causally confirmed higher-timeframe
  swing.
- Selector thresholds are part of the policy identity. Custom thresholds must
  use a distinct `policy_version`; persisted duplicates are idempotent only
  when their payloads are byte-for-byte equivalent.

The SQLite journal stores these plans in `shadow_exit_plans`. This table is
append-only in behavior: an identity collision with different content fails
instead of overwriting or silently ignoring the conflict. Shadow failures are
observable at stage `TARGET_RESEARCH` and cannot veto, resize, notify, or
otherwise alter the production signal.

## L1 execution telemetry contract

`L1ExecutionSnapshot` is an immutable, observation-only snapshot captured at
an HTF market-confirmation delivery attempt. It records Binance USD-M best
bid/ask and quantities, exchange event timestamps, midpoint and spread,
mark/index prices, the latest funding rate, and next funding timestamp.

- Prices and quantities retain their venue units; `spread_bps` is relative to
  the contemporaneous midpoint and funding is a decimal rate.
- The book and premium-index responses retain separate exchange timestamps;
  their local capture time does not pretend that the two REST calls were an
  atomic exchange snapshot.
- Missing telemetry is explicit and increments a failure counter. It cannot
  veto or rewrite the quote assessment, strategy decision, Telegram, or any
  order because this phase has observation authority only.
- Snapshot identity is tied to confirmation signal, delivery policy and schema
  version. Conflicting re-use fails instead of overwriting research history.

`DepthExecutionSnapshot` extends this observation with a bounded 5, 10, or
20-level visible book. Bids must be strictly descending, asks strictly
ascending, and crossed books fail validation. Exchange event/transaction time,
local capture time and update ID remain distinct.

`BookWalkEstimate` deterministically walks asks for a hypothetical buy and bids
for a hypothetical sell. It records registered quote notional, target and
filled base quantity, visible fill fraction, average/worst/top price, nonnegative
slippage in bps, top-level size ratio, consumed levels and total visible quote
notional. A partial visible fill is preserved as `fill_fraction < 1`; missing
depth is never interpreted as a full fill. Current reference notionals are
research scenarios rather than account sizing or order authorization.

`CostStressResult` preserves the same plan, terminal bar and gross R while
scaling only execution costs by the registered 1x/2x/3x multiplier. Commission,
full round-trip spread, two-sided visible-book slippage and funding are separate
R components. Funding uses the absolute entry-time rate as an explicitly
conservative constant-rate assumption over registered eight-hour boundaries;
it is not claimed to predict later venue rates. When either book side has
insufficient visible quantity, status is `PARTIAL_VISIBLE_FILL` and both
slippage R and net R remain absent.

## Paper execution lifecycle

`PaperOrderEvent` is an immutable fact in an explicitly validated transition
history. Market-confirmation research currently uses a paper `MARKET_IOC`
policy: every reference-notional order begins at `NEW`; sufficient post-order
visible depth moves it to `FILLED`, insufficient depth produces
`PARTIALLY_FILLED -> CANCELED`, and unavailable depth produces `REJECTED`.
`EXPIRED` is reserved for later time-in-force policies and is not manufactured
for immediate-or-cancel orders.

The requested base quantity is frozen from the shadow plan entry before walking
the book. Every fill links the exact depth update ID and capture time used, and
depth captured before order creation is rejected as non-causal. These paper
events do not alter the parallel prospective-plan outcome, authorize a venue
request, or claim queue/hidden-liquidity knowledge.

## Venue order reconciliation

`VenueOrderUpdate` and `VenueOrderState` define the shared status vocabulary for
a future demo/live adapter without embedding exchange I/O in domain logic.
Updates carry stable client and venue identities, an authoritative venue
sequence, cumulative filled quantity, average fill, venue-event time, receive
time, source (`STREAM` or `SNAPSHOT`) and explicit status. Cumulative fill may
not decrease, sequence gaps require a venue query, duplicate event IDs are
idempotently suppressed, conflicting identities fail closed, and terminal
orders cannot reopen.

An acknowledgement timeout produces `UNKNOWN` plus `QUERY_REQUIRED`; it never
means rejected and never authorizes blind resubmission. A reconnect snapshot
may bridge a missing sequence only as an attributable
`SNAPSHOT_GAP_RECOVERED` decision. These contracts contain no API credentials,
network calls, exchange adapter, or order-submission authority.

## Shadow portfolio/inventory authority

`PortfolioRiskDecision` evaluates an actionable shadow plan after single-trade
risk approval and before paper execution. Exposure is normalized to structural
risk units: one approved open thesis reserves `1R` independently of the three
execution-notional scenarios. The decision records total, same-direction,
cluster and same-symbol risk before the candidate, every applicable limit,
verdict, reason code, decision time and policy version.

The initial `CRYPTO_USDM_MAJOR_BETA` grouping is deliberately conservative and
static; it is not presented as an empirically estimated correlation matrix.
Missing symbol mapping fails closed. Concurrent confirmations are serialized
through the read-decision-write boundary so they cannot each observe an empty
portfolio. An approved thesis counts as exposure only after at least one paper
scenario records executable quantity, and it leaves open exposure after its
prospective trade has a terminal observation. Portfolio vetoes suppress only
the paper branch; the frozen prospective alpha population remains available
for unbiased comparison.

## Large-order scheduling suitability

`ExecutionSchedulingDecision` is an observation-only execution decision for
one plan side and one registered reference notional. It records visible fill
fraction, order/top-level ratio, consumed levels, estimated direct slippage,
thresholds, verdict, reason, decision time and policy version.

- Partial visible fill produces `VETO_INSUFFICIENT_DEPTH`; TWAP cannot be used
  as an excuse to invent liquidity outside the captured book.
- A fully visible order becomes `TWAP_CANDIDATE` when direct slippage exceeds
  2 bps, top-level consumption exceeds 25%, or more than two levels are needed.
- Only a fully visible, low-impact order is labeled `DIRECT_MARKET`.

These thresholds are registered operational hypotheses, not optimized alpha
parameters. The decision does not yet choose duration, slices, participation
rate, or submit an order. Existing direct-market paper events remain a parallel
counterfactual until enough forward observations justify a TWAP implementation.

## Entry-path audit contract

`EntryPathAudit` is an immutable diagnostic value for causal lower-timeframe
replay. It records signal/decision identity, first valid entry and exit times,
decision-to-entry and entry-to-exit duration, MFE/MAE in structural-risk units,
pre-exit MFE, prior 1m noise context, path classification, and whether the
target traded before the eventual retracement entry.

The contract does not authorize an order or change the structural stop. A
same-1m entry/stop collision remains explicitly unresolved. Pre-entry target
observation is provenance rather than automatic invalidation because a
retracement plan may place its target at the decision-time market. Pending
order expiry must be represented by a separately versioned causal policy.

`PendingOrderLifecyclePolicy` and `PendingOrderExpiry` implement the research
TTL contract. The policy is immutable, expressed in source bars plus their
duration, and supports an explicit unlimited baseline. Every expiry records
order/signal identity, decision time, expiry boundary, evaluation time, policy
version, execution stage, and reason code. It cannot move an entry or stop.

`StructuralFreshnessPolicy` emits immutable `PendingOrderInvalidation` facts
for `OPPOSING_MSS_CONFIRMED` and `NEWER_SAME_SIDE_SIGNAL`. Each fact records
the causal evidence reference and uses stage
`EXECUTION_PENDING_ORDER_LIFECYCLE`. A future POI/dealing-range invalidation
requires source identity on `TradeSignal`; it must not be inferred from final
price history.

`TradeSignal.entry_policy` is a typed immutable field. The implemented values
are `PROXIMAL_EDGE` and `CONSEQUENT_ENCROACHMENT`; both retain the originating
ICT POI and structural invalidation, while changing only the proposed entry.
HTF key-zone evidence is derived from closed higher-timeframe FVG/OB facts and
is unavailable until the source HTF bar closes.

`AlphaQualityPolicy` is an immutable strategy research policy for liquidity
raid reclaim and MSS displacement. `AlphaQualityRejection` attributes every
failed fact to stage `STRATEGY_ALPHA_QUALITY`, a typed reason, causal decision
time, observed normalized value, threshold, policy version, and evidence
reference. It does not resize risk or alter an accepted signal's stop/target.

## Playbook-classification contract

`PlaybookClassification` is an immutable, outcome-independent label produced
from a `TradeSignal` and its matching `HTFSignalProvenance`. It records the
signal and candidate identities, playbook family, attributable reason, signal
side, causally available Daily direction and break type at sweep confirmation,
and classifier policy version.

The families are `TREND_CONTINUATION`, `HTF_LIQUIDITY_REVERSAL`, and explicit
`UNCLASSIFIED`. Daily direction and break type must be present together. A
missing context cannot be forced into either named family, and signal/provenance
identity mismatch is an error. Classification consumes no outcome data and
does not change strategy eligibility.

## Portfolio-dependence observation contract

`PortfolioReturnObservation` is an append-only shadow fact for one closed 1H
bar in a registered cohort. It records venue, symbol, event/availability/
observation timestamps, previous and current close, deterministic close-to-
close return, policy version, and `LIVE` or `RECOVERED` quality. Its stable ID
is cohort + symbol + timeframe + event time; duplicate ingestion is idempotent.

These observations have no strategy, portfolio-veto, execution, Telegram, or
order authority. Recovered bars remain explicitly distinguishable from live
captures. Rolling correlation/beta research consumes them only after the
separately registered readiness gate passes.

A symbol may belong to multiple explicitly registered nested observation
cohorts. The collector then writes one immutable fact per cohort identity from
the same candle; the cohort is part of the stable observation ID. This is not
duplication within a sample: queries remain cohort-scoped, so the original
60-symbol panel and expanded 100-symbol panel stay independently attributable.

## Strategy-evaluation liveness contract

`StrategyEvaluationObservation` is an append-only operational fact proving
that the frozen HTF strategy path was visited for one registered symbol and
closed hourly bar. It records event, availability, and observation timestamps;
`LIVE` or `RECOVERED` quality; telemetry and strategy policy versions; active
candidate, new-FVG, and generated-signal counts; and one explicit status.

`EVALUATED` means the full strategy engine ran. `PREFILTER_NO_NEW_FVG` means the
causal latest-bar fast path intentionally avoided a full scan. `SOURCE_NOT_READY`
and `PIPELINE_ERROR` are unhealthy, attributable states. The stable identity is
cohort + symbol + timeframe + event time + telemetry policy. Observation
failure is isolated and cannot change candidate eligibility or any later-layer
decision. This contract proves liveness, not edge or profitability.
The supervisor grants this hourly panel a separate 4,500-second startup grace;
the shorter return-panel health grace is unchanged.

## Two-stage notification decision contract

`LifecycleNotificationDecision` is an immutable projection fact, not an order
or fill. It records opportunity and policy identity, source opportunity stage,
notification phase, disposition, typed reason, delivery authorization, UTC
evaluation time, entry-instruction permission, and `do_not_chase` state.

Only a non-suppressed `ACTIONABLE` decision may allow entry instructions.
`MISSED` must exactly set `do_not_chase`. `SEND_EXTERNAL` requires explicit
authorization; `SHADOW_ONLY` cannot claim authorization; and suppressed phases
use `NOT_APPLICABLE`. Duplicate phases and post-terminal reopening are
suppressed deterministically from prior recorded phase facts.

## Forward Shadow report contract

`ForwardShadowReport` is a derived, schema-versioned, read-only representation
of append-only prospective facts. It records no new market or decision event.
The report contains a journal-derived `data_as_of` timestamp rather than a wall
clock generation time, so an unchanged journal produces identical output.

- Funnel counts use distinct base or confirmation identities as appropriate.
- Quote, L1, and depth capture rates share distinct HTF confirmations as their
  explicit denominator.
- Paper lifecycle rates use distinct paper-order identities and may overlap
  when a partial fill is followed by cancellation.
- Prospective performance uses only each trade's terminal observation ordered
  by terminal event time. Open trades contribute MFE/MAE display facts but not
  realized expectancy, profit factor, or drawdown.
- Cost-stress performance is grouped independently by reference notional and
  `1x`/`2x`/`3x`; incomplete visible fills never contribute a realized return.
- Empty or insufficient samples use absent metrics and carry a mandatory
  descriptive-only warning; they cannot imply edge or readiness.

The API contract is exposed at `/api/forward-shadow` with schema version `1`.

`CollectionDataGap` is an immutable operational-quality fact emitted when a
new WebSocket candle is not contiguous with the last locally observed closed
bar. It records the symbol, timeframe, first and last missing availability
boundaries, detection time, expected and recovered bar counts, recovery status,
and policy version. Recovery uses only already-closed REST bars and replays a
contiguous prefix in timestamp order. A confirmation found during recovery is
never treated as a live quote capture; the missing quote remains attributable
in reconciliation and therefore penalizes operational capture quality.

## Decision and reason contract

All decisions contain: `decision_id`, `candidate_id`, `decision_time`, `authority`, `verdict`, typed `reason_codes`, evidence references, warnings, config versions, and data-quality status. Human-readable explanations are derived from structured facts; they are not the source of truth.

Initial reason namespaces: `DATA_*`, `SETUP_*`, `RISK_*`, `PORTFOLIO_*`, and `EXECUTION_*`. Near-miss records contain the tested value, threshold/policy, distance, and rejected stage. Threshold proximity never changes the original verdict.

## Evolution policy

Breaking persisted-contract changes require a schema version and migration/read compatibility decision. Unknown enum values fail safely at authority boundaries. Optional data remains explicitly absent; zero and `UNKNOWN` are not substitutes for missing.
