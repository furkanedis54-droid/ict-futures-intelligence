# EXP-0023 — Feature Census Decision

Status: **completed audit; no feature promoted**

## Result

The active HTF forward model is narrower than the repository's legacy feature
surface. It uses Daily direction/value location as descriptive context, a 4H
liquidity sweep plus same-direction displaced MSS as setup identity, the first
compatible 1H FVG as entry location, and a later closed 1H retrace/rejection as
confirmation.

Order blocks are implemented but belong to the frozen legacy PO3 path. Breaker
blocks have domain and detector infrastructure but no strategy consumer. iFVG,
CSD, and relative volume are not implemented. Raw candle volume is data, not a
relative-volume feature. FVG mitigation is not an iFVG definition, and the
current rejection candle is not CSD.

## Redundancy findings

- Daily trend, 4H MSS direction, and legacy swing trend all describe directional
  structure at different horizons. They cannot be counted as independent votes.
- FVG, iFVG, OB, breaker, and premium/discount all substantially occupy the
  PD-array/location family. Future quality work should use typed attributes and
  controlled ablations, not additive name-counting.
- 4H displacement, a future CSD definition, and the current rejection candle
  all concern delivery/transition. EXP-0024 must compare entry routes on the
  same base setups rather than require every route simultaneously.
- Relative volume would answer the genuinely different participation question,
  but requires a causal, venue-aware normalization definition before testing.

## Decision

Accept this census as the baseline for the offline research lane. Promote no
feature and change no collector behavior. The next offline task is to register
EXP-0024 with precise CSD and iFVG event definitions, identical base setup
population, frozen costs, and mutually exclusive route reporting. Lane A keeps
collecting EXP-0022B without alteration.
