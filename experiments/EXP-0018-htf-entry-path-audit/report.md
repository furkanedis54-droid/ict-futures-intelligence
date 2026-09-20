# EXP-0018 - HTF Entry Path MFE/MAE Audit

Status: **DIAGNOSTIC_COMPLETE**

## Filled path population

- Audited filled trades: 50
- Stopped trades: 39
- Target trades: 11
- Median stopped-trade MFE: 0.504R
- Median stopped-trade pre-exit MAE: 0.864R
- Stopped trades reaching +0.5R: 20
- Stopped trades reaching +1R: 11
- Stopped trades reaching +1.5R: 4

## Exclusive stopped-trade classes

- `DEEP_PROFIT_GIVEBACK_GE_1_5R`: 4
- `DELAYED_FAILURE_LT_0_5R`: 9
- `ENTRY_BAR_AMBIGUITY`: 2
- `PARTIAL_PROGRESS_0_5_TO_1R`: 9
- `PROFIT_GIVEBACK_1_TO_1_5R`: 7
- `RAPID_FAILURE_LT_0_5R`: 8

## Decision

Nominate ACTIVE_MANAGEMENT_AFTER_1R as separate one-factor experiments. Entry-quality work precedes management when both qualify.

MFE/MAE excludes entry and exit bars, so ambiguous favorable movement is never
used to justify a management rule. This remains a diagnostic experiment.
