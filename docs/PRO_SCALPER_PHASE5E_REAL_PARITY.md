# Phase 5E real Pine/Python golden parity — first fixture

Status: **REAL_PINE_PARITY_FAIL**. The authoritative Pine trading script was not modified. No optimization or broad performance study was run.

The user-supplied `pine-logs-Professional Scalper — Research MVP v0.1.csv` was preserved byte-for-byte under the ignored `research_output/phase5e/` evidence directory. The Turkish `Tarih,Mesaj` wrapper was normalized without modifying exact IDs. The complete schema 1.3.0 log has one BEGIN, one PARAMS, one END, 190 contiguous CORE/STRUCT/STATE/SETUPS snapshots, `logged=190`, `ended=1`, and `overflow=0`. Ticker, tick, timeframe, frozen parameters, and config fingerprint match the declared contract.

The 190 comparison bars close from 2026-10-05 21:00 through 2026-10-06 12:45 UTC. The Python run begins from 2026-09-14 00:00 UTC, reproducing the Pine first-bar index with 6,299 preceding 5m bars. Public Binance USD-M BTCUSDT 5m data supplied 6,537 contiguous bars. All 190 TradingView OHLCV checkpoints match exactly (zero maximum price and volume deviation), so this is not a data-feed mismatch.

| Parity layer | Compared observations | Mismatches | Interpretation |
| --- | ---: | ---: | --- |
| 1 primitives | 2,090 | 0 | Exercised primitives match. |
| 2 HTF/structure | 4,560 | 2 | Both pivot-accepted pulses disagree at first comparison bar. |
| 3 state | 2,280 | 380 | Accepted-high and accepted-low cumulative counts differ by one on all 190 bars; other compared state fields match. |
| 4 setup lifecycle | 4,598 | 274 | Setup B range IDs/prices and some identity/diagnostic fields differ. |
| 5 plans | 0 | 0 | No plan was exercised; not an empirical pass. |
| 6 outcomes | 0 | 0 | No outcome was exercised; not an empirical pass. |

The first recorded mismatch is `pivot_high_accepted` at 2026-10-05 21:00 UTC (Pine 1, Python 0), with `pivot_low_accepted` also different. At that bar the Pine export says `new_15m_publish=0`. The authoritative pivot engine only runs on `new15Publication`, but the parity pulse compares `last15HighId[1]`/`last15LowId[1]` inside an exporter function first called at the window boundary. This is strong source-level evidence of a first-call export artifact, not proof of an actionable pivot. It remains uncorrected in this validation run.

The earliest substantive Setup B divergence is the range frozen on that same bar. The exact 12 feed-matched 5m bars have high **85837.2** and low **85604.1**, reproduced by Python; Pine logged range high **85785.9** and low **84522.1**. Pine invokes `ta.highest(high, rangeAge)` and `ta.lowest(low, rangeAge)` inside a conditional range-creation branch. Conditional evaluation history is a plausible source of the discrepancy and may represent a **potential authoritative contract defect**; it must be investigated in a separate, controlled fix phase, not changed during Phase 5E validation. The cumulative accepted-anchor count offset also precedes this comparison window and cannot yet be localized.

Reproduce the result from the supplied root attachment using `python scripts/execute_phase5e_real_golden.py`. The script preserves the original, normalizes it, reuses or downloads the fixed Binance data, gates on all OHLCV checkpoints, runs the frozen engine, and writes `feed_equivalence_report.json`, `parity_report.json`, `first_divergence.json`, `event_diff.csv`, ordered Pine/Python event ledgers, and `manifest.json` into the ignored evidence directory. A nonzero process exit is expected for this failing parity fixture.

The 190-bar fixture does not exercise a plan or outcome. Broad historical research remains blocked. Offline results are not realized trading performance.
