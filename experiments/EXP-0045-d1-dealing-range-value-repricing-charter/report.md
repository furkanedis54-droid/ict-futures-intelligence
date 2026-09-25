# EXP-0045 — D1 Dealing-Range Value Repricing Charter

Status: **BLIND_PROTOCOL_FROZEN_BEFORE_ANNOTATION**

EXP-0045 registers one symmetric, outcome-blind ICT continuation question. The
candidate begins only after the latest confirmed Daily direction and a causal
Daily dealing range are known. A closed internal 4H displacement in that
direction must create the earliest owned directional 4H FVG inside the correct
Daily value half. Only its first partial repricing and one closed-H1 rejection
route are eligible.

The location thesis is invalidated at the 4H FVG distal edge; the destination
is the nearest same-direction Daily external swing already known at entry. A
plan must retain at least 1.5R after frozen adverse slippage before any outcome
protocol can open. This directly tests whether ordered value location can
create usable stop-to-destination geometry without adding a correlated score.

The identity requires no external raid, external breakout acceptance, Daily
FVG, or session range. Overlaps with the incumbent and EXP-0038/0040/0042/0044
are tags and falsifiers only. Exact range pairing, equilibrium boundary, 4H
impulse/FVG ownership, repricing, invalidation, H1 rejection, expiry, missing
data, duplicates, and prefix invariance are frozen by the causal-semantics
contract below. No outcome, baseline, shadow, production, portfolio, Telegram,
or live-order authority is granted.

The causal-semantics gate is now complete. A bullish Daily range pairs the
latest uniquely confirmed swing high with the latest uniquely confirmed swing
low strictly earlier in event time; bearish logic is symmetric. Both endpoints
must be available before the 4H impulse opens, their midpoint is frozen, and
later swings cannot rewrite the range. Distinct prices at a selected endpoint
timestamp make the range ambiguous rather than inviting discretionary choice.

The 4H impulse closes directionally through the latest internal swing known at
its open while its close remains strictly inside the Daily range. Its owned 4H
FVG becomes available only when the following contiguous source candle closes.
The whole FVG must be in discount for bullish candidates or premium for bearish
candidates; touching equilibrium is allowed, spanning it is not.

Only the first partial H1 repricing inside an unchanged Daily direction and
unaccepted external range may reject and create an entry reference. Full
mitigation, a first touch without rejection, a Daily-direction change, a 4H
close at or outside either range boundary, missing H1 data, or 24-hour expiry
terminates the lifecycle with an attributable reason. The stop is the exact
FVG distal edge and the destination is the nearest same-direction Daily swing
beyond entry already confirmed at rejection time. Frozen adverse slippage must
still leave 1.5R.

Synthetic tests cover range pairing, ambiguity, equilibrium boundaries,
pre-impulse anchors, strict internal acceptance, third-bar FVG availability,
partial versus full mitigation, first-touch terminality, contiguous H1 data,
exact expiry, direction/range invalidation, payoff geometry, long/short
symmetry, stable deduplication, and future-suffix invariance. No outcome or
cohort annotation was opened. The next gate is a write-once outcome-blind
100-symbol protocol; runtime and production authority remain closed.

That 100-symbol protocol is now frozen before annotation. It pins the EXP-0022C
manifest and causal semantics, preserves the immutable registration-rank 80/20
partition, and reuses the unchanged count windows, 0.0002 adverse slippage,
1.5R threshold, 30/20 eligible-plan gates, breadth limits, and concentration
limits. No observed EXP-0045 count selected any of these rules.

Every funnel stage uses one consistent unit: a causal closed-4H impulse/FVG
lifecycle. Stage counts must be monotone, primary keys unique, and every
internal displacement must reconcile to exactly one terminal lifecycle or
`DATA_UNAVAILABLE` reason. Geometry includes raw/live RR, structural risk,
destination room, confirmation gap, FVG width, and value-half depth without
reading any exit path or return.

The wrong-value-half and equilibrium-spanning populations are descriptive
controls only. A stale second-repricing control is explicitly deferred because
its episode boundary has not been separately preregistered; it cannot be
invented after seeing counts. Prefix checks, hourly continuity, hash checks,
timestamp clustering, drought, prior-playbook overlap, and missing-data
attribution are mandatory. The exact write-once annotation is authorized but
has not run; outcome, runtime, baseline, and live-order authority remain closed.
