# EXP-0002 — Execution-Cost Feasibility OOS Audit

Status: **SAFETY_FILTER_ACTIVE**

OOS window: `2026-08-30T03:30:00+00:00` to `2026-09-17T03:15:00+00:00`

## Funnel

- Full-history cost vetoes: 66
- OOS cost vetoes: 25
- OOS filled survivors: 13
- Full-history entry-bar stop ambiguities after veto: 11

## OOS rejection attribution

- `EXECUTION_COST_R_EXCEEDS_LIMIT`: 24
- `NET_REWARD_R_BELOW_MINIMUM`: 1

- Median rejected stop-cost R: 2.1198R
- Minimum rejected stop-cost R: 0.8005R
- Maximum rejected stop-cost R: 19.7142R

## Survivor baseline (descriptive only)

- Net expectancy: -0.5364R
- Profit factor: 0.435
- Max drawdown: 8.1380R
- Entry-bar ambiguity exits: 4

These metrics use a filtered population and are not directly comparable to
EXP-0001 as evidence of edge.

## Reproducibility

- Git revision: `028b014ed11775a139a8e5a677f909abd92d40f1`
- Dirty working tree: `True`
- Implementation hash: `f52cb1f0a2d43cac31757a0b1ec6c14e154936d0641bda4b8ce65e3dbc6d852c`
