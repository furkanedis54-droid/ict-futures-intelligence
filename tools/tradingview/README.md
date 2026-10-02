# Standalone TradingView research tools

These scripts are discretionary charting aids. They are deliberately isolated
from the repository's production strategy, Forward Shadow runtime, research
baseline, and order path.

## HTF RSI + OB Entry Assistant

`HTF_RSI_OB_ENTRY_ASSISTANT.pine` implements one testable workflow:

1. A regular RSI divergence is confirmed on Daily or 4H data.
2. The confirmed Daily EMA bias agrees with the direction when its optional
   filter is enabled. It is disabled by default so a confirmed Daily reversal
   divergence is not automatically contradicted by a lagging trend proxy.
3. Price reaches a confirmed 4H Order Block. The script defines an Order Block
   as the last opposite candle before a body displacement that closes beyond
   preceding 4H structure; it is not every opposite-colored candle.
4. On the chart timeframe (15 minutes recommended), price sweeps recent
   liquidity, closes through the opposing micro structure, and leaves a
   three-candle FVG.
5. A pending entry is placed conceptually at the FVG midpoint. The stop is
   beyond the sweep extreme plus a tick buffer. The target is prior external
   liquidity. Plans below the configured structural reward/risk floor are not
   emitted.

### How to use it

- Open a liquid market and use a 15-minute chart.
- Paste the Pine file into TradingView's Pine Editor and choose **Add to chart**.
- Treat `ACTIONABLE` as a plan, not a market entry. Wait for the yellow FVG
  midpoint to be revisited. If it is not revisited within the configured bar
  count, the plan becomes `MISSED`.
- Never widen the structural stop to manufacture a trade. Skip a plan when the
  displayed target is not a genuine liquidity destination or market costs make
  the displayed R:R unrealistic.
- Start with replay/paper observation. The indicator has no evidence of
  profitability and does not size positions or place orders.
- By default, only a context-matching 4H Order Block within six confirmed 4H
  ATRs of price is drawn. This prevents a stale but technically valid distant
  zone from compressing the visible candles. The display mode can be changed
  to `Nearby both` or `All valid` for diagnosis.
- The top-right table names the next missing condition. Seeing no LONG/SHORT
  marker while it says `WAIT RSI DIVERGENCE` or `WAIT OB TOUCH` is expected,
  not a rendering failure.
- Version 1.2 connects the last two confirmed chart-timeframe swing lows and
  highs with glow-backed automatic trendlines. Green/aqua slopes are rising;
  orange/red slopes are falling. These are structural guides, not entries, and
  they appear only after the configured right-side pivot confirmation delay.
- Setup lifecycle transitions now print on their event candles as `WATCH`,
  `ARMED`, `SWEEP / WAIT MSS`, `LONG/SHORT PLAN`, or `NO TRADE / RR VETO`.
  The table no longer duplicates setup state; it retains context, divergence
  ages, OB proximity, trend classification, next gate, and planned R:R.

### Causality limits

- Divergences use confirmed pivots and therefore appear after `pivotRight`
  higher-timeframe bars. This delay is intentional.
- Daily and 4H values are requested from the previous completed source bar via
  `lookahead_on`; incomplete HTF candles cannot revise a published signal.
- Markers are shown when information becomes available, not moved backward to
  the original pivot candle.
- The Order Block definition and Daily EMA bias are explicit proxies. They are
  configurable hypotheses, not proof of institutional activity or trend.

### Drawing limits

This version does not create `box` or `line` objects. Active Order Blocks and
entry-plan levels use bounded `plot`/`fill` calls, so setting
`max_boxes_count=500` or `max_lines_count=500` would not increase its capacity.
If historical OB/FVG objects are introduced later, they must be stored in
bounded queues and explicitly deleted when the configured history limit is
exceeded.

This indicator should be visually audited in Bar Replay before alerts are used.
Its output is educational/research information, not a promise of performance or
personalized financial advice.
