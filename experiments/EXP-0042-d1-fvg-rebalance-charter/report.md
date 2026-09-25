# EXP-0042 — D1 FVG Rebalance Continuation Charter

Status: **OOS_REPLAY_COMPLETE_INCONCLUSIVE**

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

That protocol is now frozen without running outcomes. It preserves the 80/20
rank partition and prior count windows, uses the next contiguous H1 open with
adverse slippage, applies an inherited 1.5 post-entry live-RR veto, resolves
same-bar ambiguity stop-first, requires a contiguous 720-hour path, and includes
timestamped funding plus 1x/2x/3x commission/slippage stress. The primary metric
is mean net R at 2x cost with a one-sided 95% UTC-week cluster-bootstrap lower
bound. Effective N, profit factor, maximum drawdown, symbol concentration, and
3x-cost survival are mandatory gates.

Two falsification-only controls are frozen: a stale second touch of the same
Daily FVG, and a strictly earlier same-quarter/same-symbol/same-direction 4H
redisplacement without a Daily-FVG touch. Controls cannot change eligibility,
replace the primary candidate, or become a promoted winner. Held-out price and
funding files may be loaded only if development passes every gate. The next
step is to implement and synthetically test the write-once replay; real outcome
access is still unauthorized.

The implementation is now complete and hash-sealed, but the real replay has
not run. Rather than duplicate execution math, EXP-0042 reuses and pins the
already-tested EXP-0040 primitives for next-open fills, stop-first exits,
funding, cost stress, cluster bootstrap, and effective N. Its own planner and
control builders remain identity-specific.

An outcome-blind 100-symbol parity audit rebuilt all 393 primary plans and
matched every committed per-symbol count with unique Daily-FVG keys. Synthetic
tests cover missing/missed/RR-vetoed entries, stop-first and adverse gaps,
target-price fills, contiguous 720-hour exits, funding boundaries and signs,
1x/2x/3x stress, deterministic weekly clustering, effective-N bounds,
past-only/no-replacement control matching, adequate negative rejection,
insufficient-sample inconclusiveness, and the development-first held-out file
lock. The immutable-result validator is also sealed before outcome access.

The user authorized the single write-once replay on 2026-09-25 after the final
seal, clean Git/origin equality, absent-report check, full test suite, and
healthy 100-symbol shadow checkpoint all passed. The immutable result validates
at SHA-256 `a56e0ea1cef48d986832b3b13b5e8fc35bfb5be10397e42f96b1dcb32bebbd4c`.

The development decision is `INCONCLUSIVE`, not an acceptance and not a
statistically supported rejection. Of 43 preregistered development plans, 41
failed the inherited pre-outcome 1.5 live-RR execution gate. Only two primary
opportunities executed, across two symbols, for effective N 2.0; both stopped.
Their mean net result was -1.0198R at 1x, -1.0421R at 2x, and -1.0643R at 3x,
with 2.0841R maximum drawdown and zero profit factor. These two observations
are descriptive only because the registered minimums were 30 executions,
effective N 20, and four symbols.

The no-Daily-FVG control produced five executions, all stops; the stale-second-
touch control produced none. Neither control is eligible for promotion. Since
development did not pass every gate, held-out price and funding files remained
mechanically closed. The baseline, forward shadow, production, and live-order
authority remain unchanged.

The next bounded question is why causal confirmations so rarely retain 1.5R of
executable room at the next H1 open. That diagnostic may decompose entry delay,
stop distance, destination distance, slippage, and gap/missing-data exclusions
using development geometry, but it may not tune thresholds, widen stops, move
targets, inspect held-out outcomes, rerun this report, or rescue EXP-0042.

Premium/discount, order blocks, volume, sessions, volatility, funding, relative
strength, and depth remain supportive metadata. They cannot become hard gates
in blind feasibility. Overlaps with prior playbooks are tagged rather than
silently removed; excessive overlap falsifies novelty.

The architectural pre-mortem highlights lookahead in Daily-FVG ownership,
missing-bar freshness errors, next-open reward compression, cross-symbol
dependence, survivorship bias, three-timeframe state complexity, and duplicate
portfolio exposure. No runtime, shadow, baseline, production, or live-order
authority is granted.
