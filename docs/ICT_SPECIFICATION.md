# ICT Specification — Research Contract

This document sets the formalization standard; it does not declare final formulas or thresholds. Phase 2–4 must turn each accepted concept into a causal, parameterized, tested specification.

## Definition template

Every ICT concept must state inputs/timeframe/units/data availability; candidate and confirmation rules; event versus availability time; parameters and ranges; typed outputs/evidence; invalidation/consumption/mitigation/freshness/expiry; boundary behavior; prefix-invariance tests; and alternative hypotheses with acceptance criteria.

## Required concept groups

- Structure: swing high/low, HH/HL/LH/LL, internal/external structure, BOS, MSS, CHoCH.
- Liquidity: BSL/SSL, EQH/EQL, PDH/PDL, PWH/PWL, session and internal/external liquidity, sweep/grab/reclaim, targeting.
- Location: dealing range, premium/discount, FVG, OB, breaker, mitigation and freshness.
- Impulse: displacement dimensions such as body/range, ATR-normalized expansion, close location, consecutive impulse, participation, and FVG creation.
- Session context: London/New York boundaries and DST policy, session liquidity, Judas Swing hypotheses.

## Mandatory event detail

A liquidity event cannot be a boolean alone. Its output identifies the referenced level, penetration in price/ticks/normalized units, wick and close behavior, reclaim status/window, subsequent displacement/structure evidence, source timestamps, and freshness/consumption state.

BOS/MSS/CHoCH reference exact causally confirmed swings, break basis, magnitude/tolerance, confirmation time, and internal/external classification.

## Explicitly open research decisions

Causal swing algorithms; wick/close policies; EQH/EQL tolerances; sweep penetration/reclaim windows; FVG size/fill/mitigation/decay; OB and breaker definitions; dealing-range reset; displacement composite; and 24/7 crypto session/DST semantics remain open. No visual-trading convention becomes production truth without a documented experiment.
