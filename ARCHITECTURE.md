# System Architecture

## Hexagonal modular monolith

```text
CSV / JSON / exchange adapters
            |
            v
   data validation + lineage + replay
            |
            v
   immutable domain contracts/features
            |
            v
 structure -> liquidity -> imbalance
            |
            v
      PO3 strategy -> MTF confluence
            |
            v
      signal repository (point-in-time)
            |
            v
  backtest: execution -> portfolio -> metrics
            |
            v
       CLI report / journal adapters
```

Domain objects are frozen dataclasses and do not import exchange SDKs, databases, UI code or clocks. Engines are deterministic application services. Adapters perform I/O at the boundary and hand normalized contracts inward. The strategy proposes; risk, portfolio and execution remain independent authorities as later phases add them.

## Module responsibilities

| Boundary | Responsibility | Must not do |
| --- | --- | --- |
| `core/domain` | Immutable candles, structure, liquidity, imbalance, signal, order, portfolio and result contracts | I/O or strategy discovery |
| `data` | Provider abstraction, validation, aggregation and deterministic replay | Trade decisions |
| `engine/structure` | Confirmed swings, BOS/MSS and hierarchy | Use unconfirmed right bars |
| `engine/liquidity` | Confirmed pools, sweeps and lifecycle | Predict from future candles |
| `engine/imbalance` | FVG, OB and Breaker lifecycle | Manufacture unsupported setups |
| `engine/strategy` | PO3 candidates, HTF confluence and signal snapshots | Bypass risk/execution vetoes |
| `engine/backtest` | Closed-candle fill simulation, portfolio valuation and metrics | Duplicate strategy rules or use wall time |
| `cli` | Parse files, invoke engines and format reports | Add trading logic or external API calls |

## Temporal decoupling: `event_time` vs `available_at`

`event_time` is when the candle or structural event belongs on the market timeline. `available_at` is the earliest time at which the system may consume it. Every consumer uses `available_at` for point-in-time decisions. A candle may describe an earlier market interval but cannot be used before its availability timestamp.

For an analysis timestamp `T`, the legal input set is:

```text
eligible(item, T) := item.available_at <= T
```

For derived objects, the corresponding confirmation timestamp is used: a swing uses `confirmed_at`, an FVG/OB uses its creation confirmation, an order fill uses the closed candle's `available_at`, and a portfolio query uses the latest snapshot timestamp `<= T`.

## Bar-close confirmation

No wick or intra-bar observation creates a production decision. Structure points require all configured right bars to close; BOS/MSS is emitted on the breaking candle close; liquidity sweeps are confirmed on the sweeping candle close; FVG is published after bar three closes; HTF bars and zones enter confluence only after their own `available_at`.

Execution applies the same discipline: an order cannot fill on its creation candle, and only a candle opened after order placement and closed afterward may fill it. If one closed candle touches both stop and target, stop loss wins conservatively.

## Point-in-time state

Stateful services retain immutable snapshots rather than mutating historical objects. `SignalRepository` stores pending and terminal signal snapshots with `resolved_at`; `PortfolioTracker` appends `PortfolioState` values. A query at `T` selects only snapshots known by `T`, so later fills, expiries, mitigations or prices cannot rewrite an earlier answer.

## Backtest flow

Each base candle is processed exactly once in ascending availability order:

1. Update existing positions from the just-closed candle.
2. Process previously placed pending orders.
3. Call strategy and optional HTF confluence with the candle prefix and `as_of` equal to that close.
4. Create new limit orders after the close; they cannot fill on that same candle.
5. Append immutable equity and result records.

Backtest/live integrations must preserve this sequence while replacing only explicit ports such as data source, clock and broker adapter.
