# HTF Data Source Decision

Status: **accepted for research foundation; not an edge claim**.

## Decision

Use the pinned Binance USD-M Futures 1H stream as the canonical source for the
HTF swing research track. Construct 4H and Daily candles causally from complete
UTC-aligned 1H groups. Do not mix independently downloaded native 4H/Daily bars
into strategy decisions or backtest execution.

## Reason

EXP-0011 found one contradictory native 4H record among 4,385 overlapping
bars, at `2024-10-28T20:00:00Z`. Its native open, low and volume differ from
the four constituent 1H records, while close and high agree. Treating both
streams as authoritative would make results depend on adapter choice.

A single canonical base stream gives every timeframe the same lineage and
makes availability explicit: 4H and Daily facts publish only after all source
1H candles close. The conflicting native 4H file remains pinned as audit
evidence and is quarantined from strategy decisions.

## Consequences

- Missing or invalid 1H source bars suppress the affected 4H/Daily bucket.
- Reconstructed bars retain the final source candle's `available_at`.
- Dataset manifests identify the 1H checksum and aggregation policy version.
- Native HTF endpoints may be used for quality comparison, never silent repair.
- Venue, symbol and contract must match live execution assumptions.
