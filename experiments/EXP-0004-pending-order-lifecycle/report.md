# EXP-0004 - Pending Order Lifecycle Ablation

Status: **DIAGNOSTIC_ONLY**

This is a diagnostic comparison on a previously inspected OOS window. It may
nominate policies for sealed forward evaluation but cannot promote production.

## OOS comparison (1m execution replay)

| Variant | TTL bars | Trades | Expired | Expectancy R | Profit factor | Max DD R | Median entry delay min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| UNLIMITED_BASELINE | unlimited | 13 | 0 | -0.4403 | 0.4841 | 6.8882 | 320.0 |
| TTL_4_BARS | 4 | 1 | 19 | -1.3310 | 0.0000 | 1.3310 | 47.0 |
| TTL_8_BARS | 8 | 1 | 19 | -1.3310 | 0.0000 | 1.3310 | 47.0 |
| TTL_16_BARS | 16 | 5 | 14 | -0.7349 | 0.2407 | 4.8395 | 138.0 |

## Result

Policies improving both descriptive expectancy and drawdown on this known window: none. The sample is selection-sensitive and already inspected; no lifecycle policy is approved until sealed forward evaluation. Structural stops and targets are unchanged.

## Data integrity

- Parent 15m exact reconstruction: 5759/5759
- Development 1m rows: 87822
- Sealed forward-OOS rows not consumed: 1457
- Sealed forward-OOS start: `2026-09-17T03:30:00+00:00`

## Reproducibility

- Git revision: `028b014ed11775a139a8e5a677f909abd92d40f1`
- Dirty working tree: `True`
- Implementation hash: `a4faaeb525c797d2b23d24b45d698af13a88e97a659882e3742b8a2b7148ec76`
- 1m dataset hash: `8a5fd370da657ff23ff4f7c17e9c204575a1ca85eae7c9b694837e53a3d36ec9`
