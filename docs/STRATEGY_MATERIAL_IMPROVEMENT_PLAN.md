# Strategy Material Improvement Plan

Status: **planned research; no baseline or production authority**

Last updated: **2026-09-24**

## Purpose

The objective is not to accumulate tiny filters that make a backtest look a
little better. A strategy change must improve a material mechanism: opportunity
identity, causal timing, structural invalidation, payoff geometry, execution,
tail risk, portfolio contribution, or cross-regime robustness.

The ICT framework remains primary. New evidence may contextualize, rank, veto,
or execute an ICT candidate, but it cannot silently become an indicator-driven
replacement strategy.

## Materiality gate

A proposal enters the experiment queue only if all answers are explicit:

1. Which new market question does it answer?
2. Why is that information not already represented by an existing family?
3. Through which causal mechanism could it change net expectancy, drawdown,
   capacity, or regime robustness?
4. What observation would falsify it?
5. Which frozen baseline, population, costs, and OOS period will test it?
6. Can the result matter after 2x/3x costs and symbol/time concentration checks?

Changing a wick ratio, moving one threshold, adding another correlated score,
or selecting the best session after seeing outcomes fails this gate unless it
represents a separately justified mechanism and receives a new preregistration.

## Ordered material research themes

### MI-01 — playbook identity and opportunity selectivity

Separate trend continuation, HTF liquidity reversal, and the London/Asia
intraday liquidity model. Each receives its own candidate population, null,
entry routes, outcome series, and promotion decision. Determine whether Daily
direction plus raid/location sequence creates a genuinely selective identity;
do not solve the current 94.93% entry-fact saturation with arbitrary filters.

### MI-02 — location hierarchy rather than vote stacking

Test whether liquidity objective, premium/discount position, and the first
causal FVG/order-block interaction define an ordered location hierarchy. The
question is where the thesis is valid, not how many correlated ICT labels can
be counted. Hard gating is allowed only for identity or safety after OOS proof.

### MI-03 — confirmation timing and entry efficiency

Compare frozen 5m wick, 5m CHoCH, legacy 1m CHoCH, and a preregistered union on
the same opportunities. Measure net expectancy, adverse excursion, entry
distance, missed rate, cost sensitivity, and false-break behavior. A route is
useful only if timing improvement survives realistic execution costs.

### MI-04 — structural invalidation and payoff geometry

Treat stop placement and exits as first-class research rather than attaching a
fixed target to every entry. Compare only preregistered structural alternatives:
raid-plus-zone invalidation, 2R, 3R, opposing-liquidity room, and later partial
exit variants if the base signal has edge. Volatility remains a sanity check and
cannot replace thesis invalidation.

### MI-05 — execution-aware edge

Estimate spread, slippage, depth, partial-fill, latency, missed-entry, and
funding effects by capacity tier. Determine whether DIRECT_MARKET remains valid
or whether depth-veto/TWAP is materially necessary. Apparent gross edge that
does not survive executable net costs is rejected.

### MI-06 — portfolio contribution and independent sleeves

Evaluate proven playbooks as separate sleeves. Prefer complementary return
paths over a single composite confidence score. Rolling dependence, concurrent
risk, concentration, liquidation distance, and shared liquidity shocks may
reduce or veto exposure; portfolio cannot revive a strategy-level rejection.

### MI-07 — regime durability and degradation

After adequate OOS and forward samples, test whether edge persists across
trend/range, volatility, liquidity, clock block, long/short, symbol, and market
stress partitions. Begin with diagnostics. Any regime veto requires its own
preregistered challenger and new OOS evidence.

### MI-08 — capital preservation and scaling

Only a positive signal may proceed to risk-overlay research. Compare constant
0.5% thesis risk with bounded alternatives, daily shutdown, exposure caps, and
drawdown de-risking as capital-path policies. Scaling follows paper, minimum
live risk, and explicit review stages with a tested kill switch; account count
never justifies higher aggregate correlated risk.

## Anti-cosmetic decision rule

A candidate is not promoted merely because win rate, trade count, or one
backtest metric improves. It must show a meaningful improvement in the frozen
primary objective after costs without unacceptable deterioration in drawdown,
frequency, concentration, or robustness. It must survive chronological OOS,
multiple-testing adjustment when valid, and genuine forward observation.

If several small changes are necessary to make an idea work, they are treated
as one higher-complexity challenger with the full combined trial count—not as
independent confirmations.

## Execution order from the current checkpoint

1. Complete EXP-0038 ten-symbol outcome-blind trade-plan feasibility.
2. Freeze the outcome protocol, costs, conflict ordering, and acceptance rule.
3. Run entry-route and payoff arms on development time only for implementation
   verification; do not promote from it.
4. Evaluate one frozen candidate on chronological time OOS and the held-out
   symbols with embargo where horizons overlap.
5. Reject, revise through a newly registered hypothesis, or nominate exactly
   one challenger for isolated forward shadow.
6. Require operational quality, at least 50 closed forward trades for the first
   edge review, stronger multi-regime evidence before capital scaling, demo
   venue reconciliation, and explicit user approval before any live authority.

This plan runs beside the long-lived shadow collection. Waiting for forward
sample growth does not pause causal research, but historical research can never
backfill or impersonate genuine forward evidence.
