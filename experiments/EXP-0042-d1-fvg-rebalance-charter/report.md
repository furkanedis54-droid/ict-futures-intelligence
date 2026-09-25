# EXP-0042 — D1 FVG Rebalance Continuation Charter

Status: **BLIND_FEASIBILITY_PASSED_AWAITING_OOS_PROTOCOL**

The registered question is whether the first causal mitigation of a fresh Daily
FVG, while its Daily structure thesis remains valid, followed by closed 4H
re-displacement defines a distinct continuation opportunity.

This is not a repair of EXP-0040. It does not widen the failed stop, advance its
entry, select its winning symbols, or filter its observed losses. The identity
starts from a pre-existing Daily value imbalance rather than a 4H external
liquidity sweep/reclaim, a session raid, or acceptance beyond an external
breakout level.

The causal-semantics contract is now frozen and hash-pinned to the original
charter. A Daily FVG belongs to the unique latest same-direction Daily structure
break already confirmed when the FVG becomes available. Only its first wholly
post-creation 4H touch is considered, and only a partial first touch can begin a
candidate. A full first mitigation or any distal-edge print before confirmation
invalidates the first-rebalance thesis.

Closed 4H re-displacement must occur no later than 24 hours after the touch and
must close directionally through the latest eligible 4H swing that was already
confirmed when that 4H bar opened. The initial executable control remains the
next exactly contiguous H1 open. The destination is the nearest Daily swing in
the trade direction that was already confirmed by the 4H confirmation, while
the invalidation reference is the adverse-most known pullback/FVG boundary.
Missing bars produce `DATA_UNAVAILABLE`; they never imply freshness.

Synthetic boundary tests cover third-bar/availability timing, partial versus
full mitigation, pre-bar swing availability, the inclusive 24-hour expiry
edge, Daily invalidation, next-H1 contiguity, and future-suffix invariance. No
return, win-rate, expectancy, or exit outcome was accessed. The next gate is a
100-symbol count-only feasibility and overlap/concentration pass.

That pass is now complete. Across the full frozen cohort it found 393
next-H1 executable references at 256 distinct 4H timestamps. The preregistered
count windows contain 43 development confirmations across 34 symbols and 93
held-out confirmations across 20 symbols. Maximum single-symbol shares are
6.98% and 8.60%, and all six real BTC/ETH/XRP prefix checks match exactly.

The funnel also exposes the main mechanism risk: 3,058 first touches fully
mitigated immediately, 2,424 partial touches later reached the distal edge, and
2,665 expired without causal 4H re-displacement. Median system interarrival is
44 hours and maximum drought is 488 hours. Same-bar tags counted 48 incumbent
sweep/reclaim and seven EXP-0040 breakout events; tags never changed
eligibility. EXP-0038 event-level overlap remains explicitly unmeasurable from
its aggregate-only frozen reports and is not treated as zero.

These are supply, selectivity, causality, and concentration facts only. The
next gate is a preregistered negative-control and cost-aware chronological OOS
protocol. Outcomes remain unopened.

Premium/discount, order blocks, volume, sessions, volatility, funding, relative
strength, and depth remain supportive metadata. They cannot become hard gates
in blind feasibility. Overlaps with prior playbooks are tagged rather than
silently removed; excessive overlap falsifies novelty.

The architectural pre-mortem highlights lookahead in Daily-FVG ownership,
missing-bar freshness errors, next-open reward compression, cross-symbol
dependence, survivorship bias, three-timeframe state complexity, and duplicate
portfolio exposure. No runtime, shadow, baseline, production, or live-order
authority is granted.
