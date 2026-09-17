# Architecture

## Architectural style

Use a modular monolith with ports and adapters. This keeps one deployable personal system and strong boundaries without premature services, queues, or distributed infrastructure.

```text
External feeds/files
        |
        v
Data adapters -> validation -> normalized event store -> deterministic replay
                                                    |
                                                    v
                              causal features / market context
                                                    |
                                                    v
                                      ICT + playbook engine
                                                    |
                                                    v
                                      opportunity lifecycle
                                                    |
                                                    v
                                  proposed TradePlan (or WAIT)
                                                    |
                        +---------------------------+-------------------+
                        v                           v                   v
                  RiskDecision              PortfolioDecision   ExecutionDecision
                        +---------------------------+-------------------+
                                                    |
                                                    v
                                   orders / simulated orders / journal
```

## Dependency rule

`domain` has no infrastructure dependency. Application orchestration depends on domain contracts and abstract ports. Exchange, storage, clock, and backtest adapters implement those ports. Concrete adapters never leak vendor objects into domain decisions.

```text
adapters ──> application ──> domain
backtest ──> application ──> domain
features ──> domain
strategy ──> domain + feature contracts
risk/portfolio/execution ──> domain
```

Strategy cannot import a concrete database, HTTP client, websocket, exchange SDK, UI, or backtest fill engine.

## Module responsibilities

| Module | Owns | Does not own |
| --- | --- | --- |
| `domain` | IDs, timestamps, market events, setup/trade/decision values, reason codes | I/O, exchange formats |
| `data` | ingestion, canonicalization, quality checks, lineage, storage ports, replay | ICT interpretation |
| `features` | causal measurements with availability timestamps | eligibility or trade action |
| `strategy` | structure/liquidity/ICT semantics, playbooks, opportunity transitions | account risk, fills |
| `risk` | sizing, structural risk checks, account limits, veto | setup discovery |
| `portfolio` | correlation/beta/exposure constraints, veto | single-trade alpha |
| `execution` | venue constraints, costs, order intent/fill feasibility, veto | directional thesis |
| `backtest` | deterministic event clock, simulated adapter, accounting | duplicate strategy rules |
| `journal` | append-only decisions, attribution, snapshots, outcomes | changing historical decisions |

## Authority chain

1. `StrategyDecision` proposes `WAIT`, `NO_TRADE`, or a `TradePlan` candidate.
2. `RiskDecision` may approve, resize, or veto using account and thesis constraints.
3. `PortfolioDecision` may approve, cap, or veto aggregate exposure.
4. `ExecutionDecision` may approve, adjust within declared policy, or veto feasibility.
5. Only unanimous executable approval creates an `OrderIntent`.

Each authority returns structured reason codes and evidence. Scores never override vetoes. Adapters do not make hidden policy decisions.

## Time and causality model

- Internal timestamps are timezone-aware UTC.
- Persist both `event_time` (when it happened) and `available_at` (when the system could know it). Ingestion time may also be stored for operations.
- Candle close events become available only at or after the closing boundary under the dataset policy.
- Higher-timeframe features publish only when their source bar is closed.
- Sessions are defined by versioned timezone/calendar rules, then converted to UTC.
- Corrections are new versioned facts; historical replay pins a dataset snapshot rather than silently adopting revisions.

## Shared logic across modes

The application consumes a clock and market-event stream and emits decisions/order intents. Backtest supplies replay events and a simulated broker; paper/live supply real-time feeds and brokers. Domain services are identical. Mode-specific concerns are confined to adapters and explicit execution assumptions.

## Persistence and audit model

Phase 1 begins with immutable partitioned source/normalized datasets plus manifests; the concrete format is an open decision evaluated by a small spike. Persisted records include schema version, dataset version, source, retrieval/availability policy, checksum/row counts, and quality report. The journal will be append-only and link decisions to input snapshots/config versions.

## Key quality attributes

Priority order: causality/data integrity, deterministic reproducibility, risk safety, explainability/auditability, testability, realistic execution, then performance. Optimize only after profiling representative workloads.
