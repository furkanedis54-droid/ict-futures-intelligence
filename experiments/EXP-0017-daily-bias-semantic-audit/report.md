# EXP-0017 - Daily Bias Semantic Audit

Status: **SEMANTICS_VERIFIED**

## Correctness

- Audited candidates: 63
- Label/provenance mismatches: 0
- Prefix-invariance failures: 0
- Context changed between sweep and entry: 7

## Staleness

- Median break age at sweep: 4.67 days
- Mean break age at sweep: 6.04 days
- Stale fraction over 30 days: 0.00%

- `AGING_8_30D`: 22
- `FRESH_0_7D`: 41

## Outcome warning

- Sweep-time aligned closed trades: 13
- Sweep-time aligned expectancy: -1.0631R
- Entry-time aligned closed trades: 14
- Entry-time aligned expectancy: -1.0621R

## Decision

The label is causal and sufficiently fresh, but its adverse outcome remains unvalidated. Keep it descriptive and proceed to entry-path MFE/MAE audit.

This audit verifies meaning and causality. Outcome segments are diagnostic and
must not be converted into an inverted production filter on the same history.
