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

## Decision and reason contract

All decisions contain: `decision_id`, `candidate_id`, `decision_time`, `authority`, `verdict`, typed `reason_codes`, evidence references, warnings, config versions, and data-quality status. Human-readable explanations are derived from structured facts; they are not the source of truth.

Initial reason namespaces: `DATA_*`, `SETUP_*`, `RISK_*`, `PORTFOLIO_*`, and `EXECUTION_*`. Near-miss records contain the tested value, threshold/policy, distance, and rejected stage. Threshold proximity never changes the original verdict.

## Evolution policy

Breaking persisted-contract changes require a schema version and migration/read compatibility decision. Unknown enum values fail safely at authority boundaries. Optional data remains explicitly absent; zero and `UNKNOWN` are not substitutes for missing.
