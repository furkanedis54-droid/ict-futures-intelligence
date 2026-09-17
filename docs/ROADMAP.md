# Roadmap

## Phase 0 — Project Constitution & Architecture

Status: **complete (documentation and boundaries)**.

Delivered: scope/constitution, modular-monolith architecture, authority chain, initial contracts, causality/backtest rules, risk constitution, experimentation/configuration/testing strategy, open decisions, and Phase 1 task plan.

No trading logic, market data, backtests, claimed edge, exchange access, ML, UI, or SaaS infrastructure is delivered.

## Phase 1 — Market Data Foundation

Goal: timestamp-safe, deterministic, inspectable minimum data foundation for later Daily/4H/1H research. Initial required scope is OHLCV only.

### Ordered task breakdown

1. **P1-01 — Decisions and fixtures:** choose runtime, instrument/timeframe/UTC/decimal conventions and one initial source; create provenance-recorded normal/gap/duplicate/malformed/out-of-order fixtures.
2. **P1-02 — Core data values:** implement `InstrumentId`, `Timeframe`, `Candle`, lineage, manifest, and quality types with invariant/property tests.
3. **P1-03 — Source port and one adapter:** paginated historical port and exactly one OHLCV adapter/file importer; repeat ingestion is duplicate-safe.
4. **P1-04 — Normalization:** canonical UTC schema, interval inclusion, availability policy, precision and traceability tests.
5. **P1-05 — Data Quality Guardian v1:** malformed OHLC, negatives, duplicate conflicts, gaps, misalignment, ordering, staleness, and forming-bar policies with typed issue codes.
6. **P1-06 — Storage spike/ADR:** compare smallest viable local formats; select one and implement immutable manifests, partitions and checksums with round-trip tests.
7. **P1-07 — Deterministic replay:** injected clock, ordered stream, explicit tie-breaking and range-boundary tests; identical replay hash.
8. **P1-08 — Multi-timeframe aggregation:** causal Daily/4H/1H bars; HTF publishes only at close; session/DST boundaries tested.
9. **P1-09 — Leak/determinism suite:** prefix-invariance harness; a deliberately leaky test implementation must be detected.
10. **P1-10 — Narrow operational CLI:** ingest/validate/manifest/replay only; output manifest, quality report, hashes and non-secret resolved config.
11. **P1-11 — Phase review:** audit reproducibility, quality policy, storage behavior and readiness for Phase 2.

### Exit criteria

- Same raw input/config produces the same normalized version, quality report, and replay order.
- Records have canonical identity, UTC boundaries, availability semantics, lineage, and schema version.
- Gaps/duplicates/conflicts/staleness are observable; invalid data blocks tradable replay.
- Daily/4H/1H closed bars are causal and boundary-tested.
- Pinned datasets are immutable and future suffixes cannot revise eligible prefix outputs.
- No ICT strategy, PnL backtest, live order, or later-phase context has leaked into Phase 1.

## Later phases

2. Market Structure Engine
3. Liquidity Engine
4. ICT Location & Displacement
5. Playbook Engine and state machine
6. Core Backtest Engine
7. Baseline ICT Validation
8. Auction Context
9. Order Flow / Derivatives
10. Global Market Context / relative strength / breadth / regime
11. Risk and Portfolio Engine
12. Trade Management and counterfactual exits
13. Advanced Validation
14. Meta-labeling ML, only with sufficient data
15. Paper Trading
16. Limited Live, only after explicit readiness approval

Each phase receives acceptance criteria before implementation. SaaS is not on this roadmap.
