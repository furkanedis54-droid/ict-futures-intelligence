# EXP-0025 — PD Array Quality Audit

Status: **SHADOW_METADATA_LABEL_NOMINATED**

Baseline parity: **True**

| Feature | Label | N | Complement N | Expectancy | Complement expectancy | Decision |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| DAILY_VALUE_LOCATION | ALIGNED | 15 | 8 | 0.4917R | -0.3580R | NOMINATE |
| DAILY_VALUE_LOCATION | MISALIGNED | 8 | 15 | -0.3580R | 0.4917R | REJECT |
| FVG_WIDTH_ATR20 | BALANCED | 5 | 18 | -0.4057R | 0.3634R | INCONCLUSIVE |
| FVG_WIDTH_ATR20 | NARROW | 16 | 7 | 0.2733R | 0.0200R | INCONCLUSIVE |
| FVG_WIDTH_ATR20 | WIDE | 2 | 21 | 1.0841R | 0.1116R | INCONCLUSIVE |
| FVG_MIDDLE_BODY_FRACTION | HIGH | 10 | 13 | 0.3441R | 0.0824R | NOMINATE |
| FVG_MIDDLE_BODY_FRACTION | LOW | 3 | 20 | -0.1511R | 0.2483R | INCONCLUSIVE |
| FVG_MIDDLE_BODY_FRACTION | MODERATE | 10 | 13 | 0.1524R | 0.2298R | REJECT |
| ALIGNED_ACTIVE_OB_OVERLAP | NO | 23 | 0 | 0.1962R | 0.0000R | INCONCLUSIVE |
| ALIGNED_ACTIVE_BREAKER_OVERLAP | NO | 23 | 0 | 0.1962R | 0.0000R | INCONCLUSIVE |

## Decision

Nominate the listed labels only for a separately registered forward metadata study; do not use them as gates or scores: DAILY_VALUE_LOCATION=ALIGNED, FVG_MIDDLE_BODY_FRACTION=HIGH

No composite score or production gate was created. Results are offline,
development-only evidence on an already observed sample.
