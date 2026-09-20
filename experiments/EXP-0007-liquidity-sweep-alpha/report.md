# EXP-0007 - Liquidity Sweep & Signal Alpha Redesign

Status: **DIAGNOSTIC_ONLY**

| Variant | Trades | Alpha rejects | Expectancy R | Profit factor | Max DD R | Median MFE R | Median MAE R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ALPHA_BASELINE | 13 | 0 | -0.4403 | 0.4841 | 6.8882 | 1.6122 | 1.0275 |
| STRONG_RECLAIM | 11 | 153 | -0.3971 | 0.4809 | 5.4870 | 1.6122 | 1.0275 |
| MSS_DISPLACEMENT | 8 | 40 | -0.8009 | 0.1886 | 6.4069 | 1.3380 | 1.0539 |
| RECLAIM_AND_DISPLACEMENT | 8 | 193 | -0.6403 | 0.2253 | 5.1221 | 1.6499 | 1.0539 |

## Decision

Sealed-forward nominees: STRONG_RECLAIM. This known window is diagnostic and does not authorize production.

## Data integrity

- Parent 15m exact reconstruction: 5759/5759
- Development 1m rows: 87822
- Sealed forward-OOS rows not consumed: 1457
- Sealed forward-OOS start: `2026-09-17T03:30:00+00:00`

## Reproducibility

- Git revision: `028b014ed11775a139a8e5a677f909abd92d40f1`
- Dirty working tree: `True`
- Implementation hash: `c6b9489c1b64e641435c6844cf46f9d3b46a2f6778fca02841ae19773ddaadcd`
