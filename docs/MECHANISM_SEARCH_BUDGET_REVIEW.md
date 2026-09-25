# Mechanism Search Budget Review

Status: **BOUNDED_REVIEW_COMPLETE — PAUSE_AUTONOMOUS_HTF_MECHANISM_NOMINATION**

This review compares the four registered HTF mechanism searches without
opening any new outcome, creating a challenger, or changing the running
strategy. It exists to stop repeated historical searches from becoming an
unbounded hunt for a favorable specification.

## What the four searches actually showed

| Family | Evidence state | Dominant blocker | Decision |
|---|---|---|---|
| EXP-0040 breakout/retest | 68 development trades across 45 symbols | Negative at 1x cost, worse under stress, PF 0.7433, 77.94% stops | Close; no entry/stop/subgroup rescue |
| EXP-0042 Daily-FVG rebalance | 43 plans, only 2 executable | Median 838.14 bps risk versus 137.02 bps destination room | Close; geometry inadequate and outcome N insufficient |
| EXP-0044 external-liquidity reversal | Outcome-blind only | 5/30 development and 1/20 held-out; median live RR 0.4458 | Close before outcomes |
| EXP-0045 value repricing | Outcome-blind only | 6/30 development and 10/20 held-out despite 62 full-window eligible plans | Close before outcomes |

The infrastructure did its job: causal timing, prefix invariance, data
continuity, breadth, concentration, and reconciliation generally passed. The
recurring bottleneck is economic construction—structural risk versus causal
destination room—and the number of executable opportunities remaining inside
frozen evaluation windows. More confirmation filters would usually worsen
that supply problem, while EXP-0040 shows that high supply alone can still
carry negative edge.

## Budget decision

Autonomous HTF mechanism nomination is paused. The next cycle reserves exactly
one primary slot for a user-proposed strategy. It receives an EXP-0046 identity
only after a no-data intake confirms that it asks a materially new question,
has strictly causal facts, defines structural invalidation and an already-known
destination, has a plausible non-spam/non-dormant opportunity supply, and does
not begin as a parameter grid or entry union.

The cycle permits one primary configuration and at most two preregistered
falsification controls. If its blind supply/payoff preflight fails, it is not
replaced by another historical candidate in the same cycle. No failed family
may donate a winning symbol, side, regime, threshold, stop, target, expiry, or
route to the new proposal.

## Remaining conditional roadmap

There are eight major gates between the current checkpoint and even a review
for limited live use:

1. User strategy intake and outcome-blind charter.
2. Causal semantics, timestamp boundaries, and future-suffix tests.
3. Frozen 100-symbol supply and payoff-geometry preflight.
4. Cost-aware chronological OOS replay, only if gate 3 passes.
5. Isolated forward shadow, only if OOS evidence passes.
6. Operational quality at 30 genuine forward confirmations.
7. Edge review at 50 closed forward trades with 1x/2x/3x stress.
8. Demo-venue reconciliation and explicit user approval before limited live.

These are conditional gates, not eight guaranteed implementation projects. A
proposal can correctly stop at gates 1–3. Shadow collection and operational
health monitoring continue in parallel and never grant live authority.
