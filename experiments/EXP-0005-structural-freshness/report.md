# EXP-0005 - Structural Freshness & Invalidation Ablation

Status: **DIAGNOSTIC_ONLY**

| Variant | Trades | Invalidations | Expectancy R | Profit factor | Max DD R | Median entry delay min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| UNLIMITED_BASELINE | 13 | 0 | -0.4403 | 0.4841 | 6.8882 | 320.0 |
| OPPOSING_MSS | 6 | 13 | -0.8447 | 0.1869 | 6.2331 | 148.5 |
| LATEST_SAME_SIDE | 10 | 4 | -0.3841 | 0.5087 | 5.0063 | 242.5 |
| HYBRID | 6 | 13 | -0.8447 | 0.1869 | 6.2331 | 148.5 |

## Decision

Sealed-forward nominees: LATEST_SAME_SIDE. This known window is diagnostic only; nomination is not production approval.

## Scope limitation

TradeSignal does not persist source POI or dealing-range identity. POI mitigation/invalidation is intentionally excluded rather than inferred after the fact.

## Data integrity

- Parent 15m exact reconstruction: 5759/5759
- Development 1m rows: 87822
- Sealed forward-OOS rows not consumed: 1457
- Sealed forward-OOS start: `2026-09-17T03:30:00+00:00`

## Reproducibility

- Git revision: `028b014ed11775a139a8e5a677f909abd92d40f1`
- Dirty working tree: `True`
- Implementation hash: `9e0cbfb44cede6ef924a827ffbd0ccb9e650da7737631fcd5acaadfb8a8636bd`
