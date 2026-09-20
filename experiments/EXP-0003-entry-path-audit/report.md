# EXP-0003 — Entry Path & Structural Stop Audit

Status: **DIAGNOSTIC_ONLY**

This is a diagnostic audit. It does not authorize an entry, stop, target, or
production-policy change.

## Dataset integrity

- Parent 15m bars reconstructed exactly from 1m: 5759/5759
- Audited filled signals: 82
- Sealed forward-OOS 15m start: `2026-09-17T03:30:00+00:00`
- Reserved 1m rows not consumed: 1457

## Path classification

| Class | Count |
| --- | ---: |
| FAST_STOP_NO_MFE | 11 |
| STOP_AFTER_LOW_MFE | 11 |
| STOP_AFTER_USEFUL_MFE | 24 |
| TARGET_REACHED | 16 |
| UNRESOLVED_INTRAMINUTE | 20 |

## Diagnostics

- Same-1m unresolved entry/stop ambiguity: 20
- Fast stops without 0.5R pre-exit MFE: 11
- Stops after at least 1R pre-exit MFE: 24
- Structural targets reached: 16
- Target seen before eventual entry: 81
- Median decision-to-entry delay: 135.5 minutes
- Maximum decision-to-entry delay: 3776 minutes
- Median MFE: 2.2702R
- Median MAE: 1.4146R
- Median stop/noise ratio: 3.2223
- Cost-feasibility vetoes among audited fills: 50

## EXP-0002 survivor re-audit

- Reported OOS survivors replayed: 13
- Same-1m unresolved ambiguity: 1
- Fast stops without 0.5R pre-exit MFE: 1
- Stops after at least 1R pre-exit MFE: 3
- Structural targets reached: 4
- Median decision-to-entry delay: 320.0 minutes
- Median MFE: 1.6122R
- Median MAE: 1.0275R

## Interpretation

The audit measures one-minute entry delay, unresolved intraminute ordering, and post-entry MFE/MAE. A target at or beyond the decision-time market before a retracement entry is attributed but is not treated as invalidation without a preregistered order-expiry rule. No threshold is promoted.

## Reproducibility

- Git revision: `028b014ed11775a139a8e5a677f909abd92d40f1`
- Dirty working tree: `True`
- Implementation hash: `1f9aacccaf66f0fd2f904f874f77117e5a2719ef253ccaf642da49111e4bae07`
- 1m dataset hash: `8a5fd370da657ff23ff4f7c17e9c204575a1ca85eae7c9b694837e53a3d36ec9`
