# Professional Scalper Phase 5D Export Coverage

The authoritative Pine implementation remains the behavioral reference. Phase
5D adds observation only. It does not alter an entry, gate, setup, plan,
outcome, alert, or parameter.

## Coverage audit

| Parity field family | Before Phase 5D | Phase 5D source |
|---|---|---|
| Existing cumulative Phase 5 counts/rates | EXISTING_EXPORT | Existing Data Window plots |
| ATR fast/slow, VR, shock, micro levels | EXISTING_EXPORT but DEBUG-gated | `CORE` page, independent of DEBUG |
| Previous ATR, DE, long/short DB, RVOL | MISSING | `CORE` page |
| 15m/1H publication time and pulse | PARTIAL/DERIVABLE | `STRUCTURE` and `STATE` pages |
| Accepted pivots, prices, classes and IDs | PARTIAL | `STRUCTURE` page |
| BOS pulses and latest/pending BOS IDs | PARTIAL | `STRUCTURE` and `STATE` pages |
| Directional/volatility state and epoch | EXISTING_EXPORT but DEBUG-gated | `STATE` page |
| Setup A/B lifecycle pulses and causal components | PARTIAL | `SETUP_A` and `SETUP_B` pages |
| Exact immutable plan identity and geometry | MISSING | `P5D_PLAN` Pine log record |
| Exact A creation/B range/B armed identities | MISSING | `P5D_SETUP` Pine log record |
| Exact terminal identity/reason | MISSING | `P5D_TERMINAL` Pine log record |
| Exact outcome identity/time/bars | MISSING | `P5D_OUTCOME` Pine log record |
| Symbol, tick, timeframe and config identity | MISSING | `P5D_META` Pine log record |

The six page exports reuse twelve stable `P5D_SLOT_*` plots. `ACTIVE` exposes
the post-publication active-level counts and nearest levels without adding a
plot. Page meanings are
declared in `docs/schemas/pro_scalper_pine_golden_v1.json`; they must never be
inferred from visual strings.

## Identity and timing

Numeric structural identities are exported directly. String plan/setup IDs are
not cast to floats. Pine logs them losslessly after replacing internal pipe
characters with tildes; the importer reverses that encoding. Python reproduces
the authoritative plan ID using Pine `syminfo.tickerid` even when canonical
OHLCV uses a shorter symbol such as `BTCUSDT`.

`chart_time` comes from TradingView's CSV time column. `time_close` is exported
without formatting. HTF publication timestamps, lifecycle pulses, plan times,
and outcome times refer to the exact authoritative decision bar. Python must
receive at least 750 complete 5m bars before `COMPARISON_START`; those rows are
warm-up only and are not compared.

## Limitations

TradingView page exports and the Pine log become real evidence only after the
patched source compiles in TradingView. No generated template or repository
test substitutes for that evidence. OFFLINE RESULTS ARE NOT REALIZED TRADING
PERFORMANCE.
