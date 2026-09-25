# EXP-0044 — D1 External-Liquidity Reversal Charter

Status: **CAUSAL_SEMANTICS_FROZEN_AWAITING_BLIND_FEASIBILITY**

EXP-0044 registers one outcome-blind ICT mechanism question. A candidate begins
only when a previously confirmed Daily external swing is first raided and
reclaimed on a closed 4H bar against the latest confirmed Daily structure
direction. It then requires closed 4H reversal displacement/structure and one
frozen H1 imbalance-retrace/rejection entry control.

The structural stop belongs beyond the known raid extreme. The destination is
the nearest opposing Daily external swing already confirmed at entry creation.
Unlike earlier count-only feasibility, the blind funnel must retain at least
1.5R after frozen one-times adverse entry slippage. Development requires at
least 30 such plans and held-out requires 20, with breadth and concentration
gates, before any outcome protocol may be written.

This is not a repair of EXP-0038, EXP-0040, or EXP-0042. It does not use their
winning symbols, sides, regimes, timing, or outcomes. EXP-0043 contributes only
the architectural lesson that confirmation count cannot substitute for
executable payoff geometry.

The causal-semantics contract is now hash-bound to the mechanism charter. It
freezes UTC closed-bar availability, unique latest Daily direction, strict
first trade-through/reclaim, terminal acceptance, the pre-raid 4H anchor,
inclusive 24-hour 4H and H1 windows, earliest owned H1 FVG, partial-versus-full
mitigation, structural invalidation, causal destination, and adverse-slippage
1.5R gate. Explicit `WAIT`, `NO_TRADE`, and reason states preserve missing data
and invalidations rather than forcing a candidate.

Synthetic tests cover timestamp edges, exact expiry boundaries, direction and
raid-extreme invalidation, contiguous H1 data, target geometry, and
future-suffix invariance. No outcomes were read. The next gate is a
deterministic, outcome-blind annotation of the frozen 100-symbol cohort to test
development/held-out plan supply, breadth, concentration, drought, and overlap.
No baseline, shadow, production, portfolio, Telegram, or live-order authority
is granted.
