# EXP-0024 causal route definitions

These definitions are frozen before the ablation is run. They are mechanical
research definitions, not claims that all discretionary ICT practitioners use
the terms identically.

## Common clock and precedence

Only 1H candles with `available_at` later than the base plan's creation and no
later than its 24-hour expiry are eligible. Candles are processed in
`(available_at, event_time)` order. If a candle touches the structural stop, the
setup is invalidated before any entry confirmation on that candle. An accepted
confirmation enters at its close and must preserve at least 1.5 gross R and
pass the frozen cost policy.

## H1 rejection baseline

Use the existing EXP-0021 definition unchanged. After price touches the frozen
FVG entry level, a bullish setup confirms when that closed candle closes above
both the entry and its open. A bearish setup is symmetric below the entry and
its open.

## CSD confirmation

After the frozen entry is first touched, identify the latest closed
counter-delivery candle: bearish for a bullish setup, bullish for a bearish
setup. Its open is the frozen delivery-state reference. A later candle confirms
bullish CSD only when it closes strictly above that reference; bearish CSD only
when it closes strictly below it. The reference may update only when another
counter-delivery candle closes before confirmation. The confirming candle must
be later than the reference candle; wick-only breaches do not confirm.

No arbitrary volume, body-size, or bar-count filter is attached to CSD. The
24-hour common validity window is the only time bound.

## iFVG confirmation

After the base plan exists, use only an opposite-direction 1H FVG: bearish for
a bullish setup, bullish for a bearish setup. It becomes aligned iFVG only when
a later closed candle closes strictly through the far boundary in the setup
direction: above a bearish FVG's top for bullish, or below a bullish FVG's
bottom for bearish. This close publishes the inversion; a wick is insufficient.

The route confirms only on the first still-valid later closed candle that
retests the inverted FVG price interval and closes beyond it in the base trade
direction. Thus inversion and retest cannot be inferred from the same OHLC
candle. The route is intentionally expected to be sparse; zero eligible trades
is a valid result.

## Controlled union

Choose the earliest confirmation timestamp among rejection, CSD, and iFVG.
When routes confirm on the same timestamp, use the fixed tie order:
`H1_REJECTION`, `CSD`, `IFVG`. Record every simultaneously satisfied route for
overlap analysis, but create only one proposal and never add route scores.

## Implementation invariants

- Prefix invariance: adding future candles cannot alter an earlier decision.
- All reference candles and zones must have been available at decision time.
- Base setup, stop, target, validity, costs, and evaluation population are
  identical across routes.
- Every non-confirmation has a reason and decision timestamp.
- Backtest and any later shadow challenger must call the same pure route logic.
