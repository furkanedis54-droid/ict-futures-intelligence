# EXP-0026 measurement contract

Relative volume is a causal context measurement, not a strategy. The numerator
is the volume of the already closed decision candle. The denominator is the
median volume of exactly 20 same-symbol, same-timeframe candles whose
`available_at` precedes that decision candle. No future candle, cross-symbol
normalization, absolute volume floor, or fixed coin-specific threshold is used.

The 4H observation is attached to the displaced MSS already required by the
frozen setup. The 1H observation is attached to the existing rejection candle.
They remain separate because setup participation and entry participation occur
at different timestamps. They are never added into a confidence score.
