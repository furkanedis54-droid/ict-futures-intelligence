# Microstructure Data Feasibility Pilot V1

Status: **frozen design; collector and data collection are not authorized**

Frozen: **2026-10-01**

Policy: `microstructure-feasibility-pilot-v1`

Config SHA-256:
`1416f4502964478959d39b55026b8fcfb288213291b06a48484de67b8b50579c`

## Question and boundary

Can this machine continuously preserve synchronized Binance Spot and USD-M
perpetual trade/top-book/depth evidence for ten liquid symbols with attributable
gaps, usable timestamps, bounded storage, and reproducible provenance?

This is a data-engineering feasibility question. It does not ask whether any
microstructure field predicts returns. The pilot cannot access candidates or
outcomes; create signals, labels, alerts, filters, scores, entries, exits, or
vetoes; change Shadow; or place paper/live orders. Passing it authorizes only a
later explicit review, not a collector, experiment ID, strategy feature, or
phase promotion.

## Frozen cohort and sources

The ordered cohort is `BTCUSDT`, `ETHUSDT`, `BNBUSDT`, `SOLUSDT`, `XRPUSDT`,
`ADAUSDT`, `DOGEUSDT`, `LINKUSDT`, `AVAXUSDT`, and `LTCUSDT`. Membership cannot
rotate after seeing message load, volatility, or apparent opportunities.

The only V1 venues are Binance Spot and Binance USD-M perpetual. The primary
48-hour panel continuously requests, for every symbol:

- spot and perpetual aggregate trades;
- spot and perpetual best bid/ask updates;
- spot and perpetual top-20 partial depth at one-second cadence;
- perpetual mark price at one-second cadence.

Binance aggregate trades represent one taker order at a common price/time, not
individual hidden orders. Partial depth is a bounded top-book snapshot, not
queue identity. Spot partial-depth snapshots publish an update ID but no
exchange event timestamp, so local receive time and availability time are
mandatory and the missing event time remains explicit. The two-symbol capacity
stress may use 100 ms diff-depth plus REST snapshots and strict update-ID
reconstruction; those stress rows are not research evidence.

Official interface assumptions were checked against the Binance Spot and
USD-M documentation on 2026-10-01. A connection must be expected to recycle at
24 hours, combined subscriptions remain bounded, and depth reconstruction must
respect published sequence/update IDs:

- [Binance Spot WebSocket streams](https://developers.binance.com/docs/binance-spot-api-docs/web-socket-streams)
- [Binance USD-M WebSocket subscriptions](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Live-Subscribing-Unsubscribing-to-streams)
- [Binance API documentation portal](https://developers.binance.com/en/docs/introduction)

The implementation must re-verify those specifications before collection;
documentation drift is a contract-review event, not something to guess around.

## Ordered phases

1. `CANARY_2_SYMBOL_60M`: BTC/ETH for 60 minutes. Quarantine-only operational
   evidence; it cannot enter later feature research.
2. `FIXED_10_SYMBOL_48H`: the full fixed cohort for 48 consecutive hours. It
   crosses the exchange's 24-hour connection lifetime and requires an
   attributed scheduled reconnect before 23.5 hours.
3. `DIFF_DEPTH_CAPACITY_STRESS_2_SYMBOL_60M`: BTC/ETH only for 60 minutes to
   measure 100 ms diff-depth reconstruction and resource cost. It cannot be
   compared with outcomes or used as a selected event sample.

No phase starts automatically. The present checkpoint freezes and validates
the design only; `collector_implementation_authorized`,
`data_collection_authorized`, and `automatic_phase_promotion` are all false.

## Provenance and storage contract

Every persisted fact carries venue, market type, symbol, stream name,
connection ID, local receive time, `available_at`, clock-quality status, raw
payload SHA-256, and each exchange timestamp/update ID actually published by
that stream. Missing fields are null with quality attribution; they are never
fabricated from arrival order.

Raw payloads are append-only, content-addressed, compressed, and separate from
the strategy journal. Checkpoints are atomic. Point-in-time listing/trading-rule
snapshots are required. Reconnects, subscription acknowledgements, snapshot
boundaries, sequence gaps, parser failures, clock anomalies, and process stops
are first-class events.

## Feasibility gates

The 48-hour panel is feasible only if all of these hold:

- all ten frozen symbols and all primary streams remain represented;
- one-second streams cover at least 99.5% of expected UTC buckets;
- required timestamp fields are 100% present according to each stream schema;
- negative receive-delay count is zero and receive-delay p99 is at most 2 s;
- reconnect gaps are attributed and no reconstruction gap remains unresolved;
- natural silence in an event-driven trade stream is not called a gap without
  sequence or connection evidence;
- raw/normalized row reconciliation and hashes pass;
- storage and process measurements stay inside the frozen safety envelope.

These are data-feasibility gates, not alpha thresholds. A failed gate yields
`INFEASIBLE` or a bounded redesign; it cannot be repaired by dropping difficult
symbols or recording only candidate windows.

## Resource stop policy

Collection must stop safely after three consecutive breaches of any applicable
resource ceiling, or immediately before the disk floor is crossed:

- 20 GiB maximum total pilot storage;
- 8 GiB/day maximum projected growth;
- 100 GiB minimum free disk;
- 2 GiB process RSS;
- 30 s maximum oldest write-queue age;
- six reconnects per rolling ten minutes.

REST snapshot recovery uses an independent, weighted request budget with
backoff. A reconnect storm must not fan out into simultaneous snapshot calls.
No storage migration, second venue, L3 feed, or larger universe may be added to
rescue the pilot.

## Claims explicitly prohibited

The dataset cannot identify iceberg ownership, queue position, fill
probability, market-maker intent, or clock identity across venues. It may later
support bounded proxies for spread, top-book asymmetry, trade imbalance,
replenishment, basis, and short-horizon markout, but each requires a separate
causal definition and outcome-blind ablation. Related fields form one
microstructure information family and must not be stacked as independent votes.

## Next gate

Before any network or disk-writing implementation, review this frozen resource
and source contract together with current host capacity and current Shadow/
derivatives load. If approved in a later checkpoint, implement only the
two-symbol canary behind a separate lock, database, heartbeat, supervisor, and
kill-safe storage cap. The current strategy and collectors remain unchanged.
