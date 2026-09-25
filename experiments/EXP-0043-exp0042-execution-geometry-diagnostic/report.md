# EXP-0043 — EXP-0042 Execution-Geometry Diagnostic

Status: **BOUNDED_DIAGNOSTIC_COMPLETE**

This write-once diagnostic reconciles all 43 frozen EXP-0042 development
plans. It opened no held-out price or funding file, simulated no exit path, and
read no PnL, MFE, or MAE. The immutable JSON report validates at SHA-256
`328a8bd8d42e16ab1d0e42a4c76bf8af8833e435b7732742f675d11a5b9e779f`.

The result is decisive about the attrition mechanism, but not about trading
edge. All 41 execution vetoes were already below 1.5R before slippage. Zero
plans crossed the threshold because of slippage; only two plans passed. Raw RR
had a 0.1918 median, 0.3257 75th percentile, and 0.5856 90th percentile. Of 43
plans, 38 were below 0.5R, two were from 0.5R to below 1R, one was from 1R to
below 1.5R, and two reached at least 1.5R.

Median structural risk distance was 838.14 basis points while median causal
destination room was 137.02 basis points. Median confirmation-close to next-H1
open gap was zero; its 90th percentile was only 3.64 adverse basis points.
Median RR erosion from the frozen entry slippage was 0.0030R. Therefore the
dominant issue is the mechanism's frozen stop-to-destination geometry, not
one-hour entry delay or modeled friction.

This does not authorize narrowing or widening the stop, moving the target,
lowering the 1.5R safety gate, selecting the two passing cases, or inspecting
held-out outcomes. Those actions would be post-outcome rescue. EXP-0042 remains
`INCONCLUSIVE` and unsuitable as a primary engine in its registered form.

The next research step must be a materially new outcome-blind mechanism
identity. Its feasibility contract must include payoff-geometry supply before
outcomes: causal structural invalidation, causal destination, post-slippage RR
distribution, executable count, breadth, concentration, and drought. This
prevents another count-rich but economically non-executable candidate funnel.
No baseline, forward-shadow, production, portfolio, or live-order authority is
granted.
