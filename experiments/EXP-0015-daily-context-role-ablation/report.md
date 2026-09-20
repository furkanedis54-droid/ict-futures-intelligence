# EXP-0015 - Daily Context Role Ablation

Status: **NOMINATED_FOR_OUTCOME_REPLAY**

| Variant | Candidates | Candidates/year | Cost approved | Median cost | Daily trend aligned | Daily location aligned |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| STRICT_DAILY_GATES | 9 | 4.50 | 9 | 0.0276R | 9 | 9 |
| DAILY_CONTEXT_QUALITY_ONLY | 63 | 31.48 | 60 | 0.0318R | 15 | 50 |

## Decision

DAILY_CONTEXT_QUALITY_ONLY is nominated for causal outcome replay, not production. Daily alignment remains visible as quality metadata and cannot add confidence twice.

Only the role of Daily alignment changed. The 4H setup identity, 1H entry,
structural stop, Daily target, minimum RR, fees and dataset are identical.
This experiment measures density and cost feasibility only; it makes no PnL or
edge claim. Outcome replay is required before any production decision.
