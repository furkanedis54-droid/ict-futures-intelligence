# EXP-0012 - HTF Canonicalization Audit

Status: **FOUNDATION_READY**

## Checks

- `MINIMUM_1H_COVERAGE`: **PASS** — observed=17543 required=17520
- `MINIMUM_4H_COVERAGE`: **PASS** — observed=4385 required=4380
- `MINIMUM_DAILY_COVERAGE`: **PASS** — observed=730 required=730
- `ZERO_DUPLICATES`: **PASS** — duplicates=0
- `ZERO_HOURLY_GAPS`: **PASS** — gaps=0
- `PREFIX_INVARIANCE_4H`: **PASS** — passed=True
- `PREFIX_INVARIANCE_DAILY`: **PASS** — passed=True

## Derived coverage

- Canonical 1H rows: 17543
- Derived 4H rows: 4385
- Derived Daily rows: 730
- Range: `2024-09-17T10:00:00+00:00` to `2026-09-18T09:00:00+00:00`

## Decision

The pinned USD-M 1H stream is admissible as the sole causal source for Daily/4H/1H swing research.

The independently downloaded native 4H stream remains quarantined evidence;
this audit reports no trading performance.
