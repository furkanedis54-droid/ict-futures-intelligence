# Pro Scalper Suite v1.0

This is a standalone five-minute crypto decision aid, not part of the core
trading project and not evidence of profitability.

## Setup identity

A signal needs all of the following on a closed bar:

1. Confirmed 1H EMA regime alignment. The indicator requests only the previous
   completed 1H bar.
2. A 5m pullback into the EMA21/session-VWAP value zone while local momentum
   remains aligned.
3. A sweep and close-back-through of recent 5m liquidity.
4. A displacement candle closing through recent micro structure.
5. Relative volume above its configured baseline.
6. A structural sweep stop between the configured ATR limits and at least the
   configured reward after modeled round-trip costs.
7. A cooldown after each signal to reduce clustered duplicates.

Green/red rectangles show projected reward/risk, not filled orders. Signals
should first be inspected in Bar Replay and paper observation across trend,
range, high-volatility and low-liquidity regimes.

## Defaults

- Chart: 5m
- Bias: confirmed 1H
- Active UTC session: 07:00-21:00
- Gross target: 2R
- Modeled round-trip cost: 12 bps
- Minimum post-cost target: 1.8R

Do not loosen several gates together to manufacture more signals. Any change
should be evaluated as one isolated variant.
