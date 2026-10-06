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

## Real Pine golden-data workflow (Phase 5D)

**CSV dışa aktarımı olmayan hesaplar:** Phase 5D.2'nin tek `pine.log`
iş akışını kullanın: [Premium gerektirmeyen kısa rehber](PHASE5D_NO_PREMIUM_PARITY_GUIDE.md).
Bu bölümdeki altı CSV sayfası yalnızca Phase 5D kaynak sürümünden alınmış eski
verileri okumak içindir. Güncel Pine artık Premium CSV slotlarını üretmez.

The schema is documented in
`docs/schemas/pro_scalper_pine_golden_v1.json`. Do not synthesize or hand-edit
golden evidence. Export real TradingView Data Window/CSV evidence using the
same symbol, venue, interval, timezone, loaded-bar interval, tick size, and
frozen inputs.

The legacy Phase 5D indicator had one presentation-only `Parity Export Mode`
input. It multiplexed twelve hidden Data Window series into six pages:
`CORE`, `STRUCTURE`, `ACTIVE`, `STATE`, `SETUP_A`, and `SETUP_B`. It also emits lossless
`P5D_META`, `P5D_SETUP`, `P5D_PLAN`, `P5D_OUTCOME`, and `P5D_TERMINAL` records to Pine Logs.
The exact mapping is frozen in the JSON schema and summarized in
`docs/PRO_SCALPER_PHASE5D_EXPORT_COVERAGE.md`.

### Legacy Phase 5D CSV export procedure (not supported by current Pine)

1. Compile the authoritative Pine file in TradingView and open the exact
   Binance perpetual 5m chart used for the canonical OHLCV file. Record the
   displayed `syminfo.tickerid` and minimum tick; do not infer them.
2. Load at least 750 complete warm-up bars before the comparison interval and
   target 500–1500 comparison bars. Record `DATA_START`, `COMPARISON_START`,
   and `COMPARISON_END` in UTC.
3. Select `CORE`, export chart data to
   `btc_binance_perp_5m_golden_001/core.csv`, then repeat without changing the
   chart/history for `STRUCTURE`, `ACTIVE`, `STATE`, `SETUP_A`, and `SETUP_B`.
4. In Pine Logs, filter for `P5D_`, select/copy the resulting sparse records,
   and save them unchanged as UTF-8 text at
   `btc_binance_perp_5m_golden_001/pine.log`. One page may remain enabled while
   saving; duplicate log records are accepted only when byte-equivalent after
   TradingView's timestamp prefix is removed by the importer.
5. The `CORE` chart export already contains the exact chart OHLCV. The importer
   deterministically writes it as `ohlcv.csv` with schema
   `timestamp_open,timestamp_close,open,high,low,close,volume,symbol,timeframe`.
   Use `--ohlcv` only for an independently obtained file from the exact same
   feed; a different venue/feed is invalid parity evidence.
6. Return `Parity Export Mode` to `OFF`. OFF creates no new log text and does
   not alter the engine under any mode.

Create and normalize the fixture (replace dates, ticker ID, data symbol and
tick with observed values):

```powershell
& '.\.venv\Scripts\python.exe' scripts/import_pine_golden.py `
  --fixture-dir '.\artifacts\pine_golden\btc_binance_perp_5m_golden_001' `
  --symbol-id 'BINANCE:BTCUSDT.P' --data-symbol 'BTCUSDT' --mintick 0.10 `
  --pine-log '.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\pine.log' `
  --page 'CORE=.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\core.csv' `
  --page 'STRUCTURE=.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\structure.csv' `
  --page 'ACTIVE=.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\active.csv' `
  --page 'STATE=.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\state.csv' `
  --page 'SETUP_A=.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\setup_a.csv' `
  --page 'SETUP_B=.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\setup_b.csv' `
  --data-start '2026-01-01T00:00:00Z' `
  --comparison-start '2026-01-03T14:30:00Z' `
  --comparison-end '2026-01-07T02:00:00Z'
```

Run the Python engine on that exact OHLCV, with the Pine ticker mapping, then
compare all six levels:

```powershell
& '.\.venv\Scripts\python.exe' scripts/run_scalper_research.py `
  --data '.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\ohlcv.csv' `
  --output '.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\python' `
  --tick-size 'BTCUSDT=0.10' `
  --pine-symbol-id 'BTCUSDT=BINANCE:BTCUSDT.P'

& '.\.venv\Scripts\python.exe' scripts/compare_pine_python.py `
  --fixture-manifest '.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\fixture_manifest.json' `
  --python-output '.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\python' `
  --output '.\artifacts\pine_golden\btc_binance_perp_5m_golden_001\parity_report.json'
```

The comparator reports observations, matches, mismatches, first timestamp,
field, both values, tolerance, and nearby timestamps for every parity level.
Missing plans/outcomes or any required page yields
`REAL_PINE_PARITY_INCOMPLETE`, never a false pass.

The legacy one-file comparator remains available for targeted diagnostics:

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
- `REAL_PINE_PARITY_INCOMPLETE`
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
