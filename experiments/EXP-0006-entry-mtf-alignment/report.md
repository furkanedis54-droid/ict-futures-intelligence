# EXP-0006 - Entry Variants & Multi-TF Alignment

Status: **DIAGNOSTIC_ONLY**

| Variant | Trades | Expectancy R | Profit factor | Max DD R | Median MFE R | Median MAE R | Median entry delay min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| PROXIMAL_TREND_BASELINE | 13 | -0.4403 | 0.4841 | 6.8882 | 1.6122 | 1.0275 | 320.0 |
| CE_TREND | 16 | -0.5132 | 0.4454 | 8.2110 | 1.5387 | 1.0737 | 140.5 |
| PROXIMAL_TREND_KEY_ZONE | 1 | 1.4894 | 1000000000.0000 | 0.0000 | 1.9885 | 0.0559 | 2331.0 |
| CE_TREND_KEY_ZONE | 1 | -1.2810 | 0.0000 | 1.2810 | 1.0357 | 1.1011 | 2656.0 |

## Decision

Sealed-forward nominees: none. Results use an already inspected window and cannot authorize production.

## Data integrity

- Parent 15m exact reconstruction: 5759/5759
- Development 1m rows: 87822
- Sealed forward-OOS rows not consumed: 1457
- Sealed forward-OOS start: `2026-09-17T03:30:00+00:00`

## Reproducibility

- Git revision: `028b014ed11775a139a8e5a677f909abd92d40f1`
- Dirty working tree: `True`
- Implementation hash: `2495e75c8de76e520027bf07bb572772575b9b6912e279c78530af83d020a49c`
