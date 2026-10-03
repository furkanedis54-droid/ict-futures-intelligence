# Professional Scalper Phase 5C Offline Research Harness

## Scope and status

This harness is an independent, sequential Python port of the frozen Phase 3
and Phase 5 Pine contract. It is evidence infrastructure, not a strategy
redesign or optimizer. The authoritative behavioral reference remains
`tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine`.

Current status is `REAL_PINE_PARITY_PENDING`. Unit and deterministic synthetic
fixtures can establish implementation consistency, but broad historical output
must not be treated as validated strategy evidence until real TradingView
exports match the Python engine bar for bar.

> OFFLINE RESULTS ARE NOT REALIZED TRADING PERFORMANCE.

## Frozen contract

The machine-readable manifest is
`configs/pro_scalper_phase5c_v1.json`. Its SHA-256 fingerprint is embedded in
every event and plan. The manifest contains the fixed timeframes, ATR and DE
lengths, pivot flank, micro window, displacement boundary, range/retest rules,
volatility states, shock rule, costs, setup TTL, outcome horizon, and fixed
six-symbol cohort. No parameter search exists in the harness.

## Canonical input data

Local CSV input requires these columns:

`timestamp_open,timestamp_close,open,high,low,close,volume,symbol,timeframe`

- Timestamps must be timezone-aware and are normalized to UTC.
- Input timeframe must be `5m`.
- Bars must be strictly increasing and contiguous per symbol.
- Duplicate, missing, invalid-duration, invalid-OHLC, non-positive-price, and
  negative-volume rows are reported; strict loading rejects any issue.
- Missing volume is allowed and gives a neutral participation vote.
- OHLC bars are never forward-filled.
- A positive exchange tick size is required separately for every symbol.

## HTF construction and causality

The 15-minute and 1-hour bars use UTC/exchange-aligned boundaries. A bucket is
created only when all expected 5-minute constituents are present. The final
incomplete bucket is discarded.

A source HTF candle closing at time `T` is published to the 5-minute engine on
the 5-minute bar opening at `T`; the decision is made only when that 5-minute
bar closes. This mirrors the Pine previous-completed-HTF publication pattern:

- `event_time`: the source event time, such as a pivot's historical HTF close;
- `available_time`: the completed source HTF close that confirms it;
- `decision_time`: the close of the receiving 5-minute decision bar.

Confirmed pivots use two left and two right source bars. They are never
backdated. Active swing levels are consumed once by close-plus-tick BOS logic.
Setups, targets, plans, and outcomes are updated sequentially on closed bars.

## Engine architecture

- `config.py`: immutable contract loading, validation, and fingerprinting.
- `models.py`: UTC candles and immutable event/plan/outcome contracts.
- `data.py`: provider protocol, strict local CSV provider, validation, and
  complete HTF aggregation.
- `indicators.py`: Pine-compatible primitives, costs, votes, and targets.
- `engine.py`: pivots, BOS, directional/volatility state, Setup A/B, selection,
  immutable ledger, and research outcomes.
- `parity.py`: exact/tick-aware/tight-ratio comparison and mismatch reporting.
- `reporting.py`: deterministic CSV/JSON exports and dataset manifests.

The engine processes symbols independently and then deterministically sorts all
exported facts.

## Outcome semantics

A plan formed on bar `X` cannot resolve on bar `X`. Observation begins on
`X+1`. On a completed later bar:

- target only -> `TARGET`;
- stop only -> `STOP`;
- both -> `AMBIGUOUS`;
- neither through the 48th eligible bar -> `EXPIRED`.

OHLC cannot reveal target/stop order within a bar. Ambiguous results remain
ambiguous; the pessimistic research view counts them as `-1R`, while the strict
view excludes them. These are hypothetical model-R descriptors, not fills or
realized PnL.

## Running locally

```powershell
& '.\.venv\Scripts\python.exe' scripts/run_scalper_research.py `
  --data 'C:\path\to\canonical-csv-or-directory' `
  --output '.\artifacts\phase5c\run-001' `
  --tick-size 'BTCUSDT=0.10' `
  --tick-size 'ETHUSDT=0.01' `
  --pine-symbol-id 'BTCUSDT=BINANCE:BTCUSDT.P' `
  --pine-symbol-id 'ETHUSDT=BINANCE:ETHUSDT.P'
```

The optional Pine symbol mapping reproduces `syminfo.tickerid` inside Pine's
deterministic setup IDs while retaining the canonical dataset symbol in ledger
columns. It is required for exact plan-ID parity. Both mappings are recorded in
the dataset manifest. The CLI prints config and dataset fingerprints,
symbol/date coverage, parity status, and output directory. It never downloads
data.

Generated files are:

- `plans.csv`
- `outcomes.csv`
- `events.csv`
- `series.csv`
- `funnel.csv`
- `terminal_reasons.csv`
- `summary.json`
- `dataset_manifest.json`
- `parity_report.json`

## Real Pine golden-data workflow

The schema is documented in
`docs/schemas/pro_scalper_pine_golden_v1.json`. Do not synthesize or hand-edit
golden evidence. Export real TradingView Data Window/CSV evidence using the
same symbol, venue, interval, timezone, loaded-bar interval, tick size, and
frozen inputs.

Expected files:

- `pine_golden_series.csv`: primitives and per-bar state;
- `pine_golden_events.csv`: HTF, pivot, BOS, state, setup and plan events;
- `pine_golden_plans.csv`: immutable plan geometry and votes;
- `pine_golden_outcomes.csv`: outcome and bars-to-outcome facts.

Example comparison:

```powershell
& '.\.venv\Scripts\python.exe' scripts/compare_pine_python.py `
  --pine '.\golden\pine_golden_series.csv' `
  --python '.\artifacts\phase5c\run-001\series.csv' `
  --kind series --tick-size 0.10 `
  --output '.\artifacts\phase5c\run-001\series_parity.json'
```

IDs, timestamps, states, integers, and event presence require exact equality.
Prices use at most one declared symbol tick, and dimensionless ratios default
to `1e-9`. Every mismatch is retained in the report.

Parity status vocabulary:

- `UNIT_PARITY_PASS`
- `SYNTHETIC_PARITY_PASS`
- `REAL_PINE_PARITY_PENDING`
- `REAL_PINE_PARITY_PASS`
- `REAL_PINE_PARITY_FAIL`

## Testing

```powershell
& '.\.venv\Scripts\python.exe' -B -m pytest `
  tests/unit/test_scalper_phase5c_harness.py `
  -p no:cacheprovider --basetemp='.test-tmp\phase5c'
```

The fixtures cover data contracts, Pine primitives, timing boundaries, pivot
and BOS lifecycle, state hysteresis, both setups, concurrency, outcomes,
parity comparison, and reproducibility.

## Interpretation limits

- No exchange fill, queue position, intrabar path, or realized PnL is known.
- Results depend on the exact loaded dataset, venue, symbol metadata, tick size,
  and source quality.
- Small-sample labels describe sample count only, never significance.
- The fixed six-symbol cohort must not be changed after inspecting results.
- No broad 2024/2025/2026 performance conclusion is authorized until
  `REAL_PINE_PARITY_PASS` is demonstrated.
