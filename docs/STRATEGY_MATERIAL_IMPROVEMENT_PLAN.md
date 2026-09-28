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

The detailed target hierarchy, anti-trivial-trade diagnostics, MFE/MAE usage,
partial/trailing separation, and promotion gate are frozen in
[`TARGET_AND_EXIT_RESEARCH.md`](TARGET_AND_EXIT_RESEARCH.md). The desired end
state is not “always hold longer”; it is “trade only when a causally known,
economically meaningful destination exists and the route remains executable.”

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

### MI-09 — falsification and negative controls

Require the claimed mechanism to beat preregistered placebo variants, not just
zero return. Examples include time-shifted confirmations, wrong-session ranges,
direction-swapped raids, ordinary BOS substituted for CHoCH, and matched random
eligible timestamps. These controls may diagnose whether session/liquidity
semantics add information; they can never become tradable variants themselves.

### MI-10 — parameter topology and rule compression

Inspect whether performance occupies a broad, economically coherent region or
a single sharp parameter peak. Prefer the simplest rule inside a stable plateau,
then freeze it. If nearby reasonable definitions collapse, classify the idea as
fragile rather than selecting the best coordinate. Complexity must earn its
place through OOS net improvement, not in-sample fit.

### MI-11 — opportunity cost and concurrency

Measure what happens when valid candidates overlap. Compare first-arrival,
highest-quality, playbook-priority, and portfolio-fit allocation policies on the
same timestamped candidate set. Include capital tied up, skipped alternatives,
correlated exposure, and queue latency. This is a portfolio decision and may
not rewrite which candidates the strategy produced.

### MI-12 — venue and instrument portability

Test whether the mechanism survives independently sourced candles and trading
rules from another credible venue before calling it a crypto-market edge. Keep
contract type, funding, tick/step size, mark/index price, and listing history
explicit. Cross-venue disagreement is a quality or external-validity finding,
not permission to select the venue with the best outcome.

### MI-13 — leverage-crowding and relative-strength context

Only after the price-action playbook is frozen, investigate whether causal
funding, basis, open-interest change, liquidation activity, and BTC/ETH-relative
strength answer distinct leverage-crowding or leadership questions. Start as
separate metadata families. They require coverage, timestamp, redundancy, and
ablation evidence before they may rank or veto anything.

The 2026-09-29 scouting review keeps the active user-nominated
`ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL` first and queues exactly one
materially different future question: `ICT_CROSS_MARKET_DISLOCATION_RECLAIM`.
It asks whether a causal ICT raid is broad price discovery or a perp-only
leverage dislocation by synchronizing spot/perp flow, basis, OI, and reclaim
state. `STRATEGY_SCOUTING_CROSS_MARKET_V1.md` defines the queue item; it has no
EXP identifier, data-collection authority, union route, or outcome access.

### MI-14 — edge decay and change detection

Define forward-only degradation monitoring for expectancy, capture quality,
slippage, adverse excursion, symbol concentration, and setup population drift.
Use warning and pause zones with minimum sample requirements. A degradation
alarm may freeze scaling or request review; it may not automatically retune the
strategy on the same recent losses.

### MI-15 — adversarial execution and tail survival

Replay ambiguous stop/target ordering pessimistically, widen latency and spread,
remove top-of-book liquidity, cluster losing trades, shock correlations, and
model exchange interruption or stale mark data. Evaluate risk of ruin and
recovery time, not only average drawdown. A strategy that survives only under
benign ordering or continuous liquidity is not eligible for live promotion.

### MI-16 — missing-not-at-random data audit

Treat missing quote, depth, funding, or venue events as potentially informative.
Compare failure periods with volatility, load, symbol, and venue state; never
assume missing execution evidence is a normal fill. Define conservative bounds
and fail closed when the unknown could reverse the decision.

### MI-17 — thesis integrity and abstention

Model the complete causal chain from playbook identity through execution and
make `WAIT`, `NO_TRADE`, missing data, later-layer veto, `MISSED`, and
`ACTIONABLE` different attributable outcomes. Preserve every rejected candidate
for counterfactual shadow analysis. The detailed contract is defined in
[`THESIS_INTEGRITY_AND_ABSTENTION.md`](THESIS_INTEGRITY_AND_ABSTENTION.md).

### MI-18 — sequential forward evidence

Prevent repeated checkpoint review from turning one favorable interim result
into a false promotion. Freeze review cadence and stopping rules, retain minimum
sample gates, and investigate time-uniform inference only when dependence and
trial-family assumptions are satisfied. Early safety rejection is allowed;
automatic early live promotion is not.

### MI-19 — opportunity frequency governance

Balance deployability against selectivity at every funnel stage. A dormant
model may be retained as a niche sleeve, while a saturated or duplicate funnel
is treated as spam risk. Create system-level opportunity continuity through
independent playbooks and universe breadth, never by forcing trades or loosening
identity gates. The detailed planning contract is
[`OPPORTUNITY_FREQUENCY_GOVERNANCE.md`](OPPORTUNITY_FREQUENCY_GOVERNANCE.md).

### MI-20 — interaction safety and complexity budget

Treat each additional playbook, state, adapter, and portfolio policy as a new
interaction surface, not as a free feature. Maintain an explicit playbook
interaction matrix covering same-symbol agreement, opposite direction,
simultaneous confirmation, reserved margin, later-layer veto, duplicate event,
partial fill, cancel/reconnect, and terminal lifecycle ordering. Prove layer
precedence and accounting invariants with deterministic scenario replay,
property-oriented tests where suitable, and fault injection. A second playbook
cannot share paper or live capital merely because it works alone; the combined
system must pass these interaction tests and stay inside a documented
complexity budget.

MI-05 and MI-15 must also distinguish a nominally favorable passive fill from
an adversely selected fill. Short-horizon post-fill markout, quote age, spread
expansion, book depletion, and realized adverse excursion are required before
passive limit or TWAP routing can be promoted. Price touch alone remains
insufficient evidence of either entry or exit fill.

`EXTERNAL_IDEA_TRIAGE_CVD_BASIS_EXECUTION.md` now preserves three further ideas
without promoting them: CVD absorption becomes an unproven flow proxy rather
than an iceberg/smart-money claim; spot–perp funding carry becomes a separate,
non-zero-risk future sleeve; and chasing-limit execution becomes a bounded
post-only/IOC ablation measured by total implementation shortfall. Their order
is fixed behind the active strategy, required data, positive edge, and demo
reconciliation gates.

Execution evidence must keep strategy observation price, last trade, bid/ask,
mark price, index price, and the venue-configured stop/trigger source distinct.
The demo reconciliation gate must verify the configured trigger basis and
exercise cases where last and mark cross a level at different times; an
unverified price source fails closed.

## Research budget and sequencing discipline

- Keep at most one outcome-bearing challenger active per playbook family.
- Place every tested variant and negative control in the trial ledger before
  results are read.
- Use cheap outcome-blind feasibility checks to eliminate impossible ideas
  before spending held-out data.
- Give every experiment a stop rule, decision owner, maximum permitted variants,
  and an explicit `ACCEPT`, `REJECT`, or `INCONCLUSIVE` terminal outcome.
- Do not reopen a held-out sample after rejection. A changed hypothesis needs a
  new untouched time block, symbol group, or genuine forward cohort.
- Reserve the four held-out EXP-0038 symbols for the frozen candidate; do not
  consume them while exploring definitions on development symbols.

This budget is intentionally restrictive. More ideas increase research value
only when their search exposure remains visible and bounded.

## Priority after the current EXP-0038 checkpoint

EXP-0038 is now terminal `INCONCLUSIVE`, and EXP-0039 found no aggregate basis
for a route, target, union, or threshold repair. Therefore MI-09/MI-10 are not
used to mine a favorable coordinate from this failed family. The immediate
research priority is MI-01: write an outcome-blind charter for a materially
different ICT mechanism and its falsification rule. MI-03/MI-04 only resume
after a new base signal demonstrates credible net evidence.

EXP-0040 tested `HTF_BREAKOUT_RETEST_CONTINUATION` and failed its frozen
development gates; EXP-0041 closed it without rescue while held-out remained
unopened. EXP-0042 now registers one materially different outcome-blind
question: `D1_FVG_REBALANCE_CONTINUATION`.
The immediate next dependency is causal semantics and blind feasibility—not an
outcome replay. Daily-FVG ownership, first-touch freshness, 4H
re-displacement, overlap attribution, stop, expiry, and destination rules must
be deterministic before any annotation.

The highest-value additions are ordered as follows:

1. `MI-09` falsification controls and `MI-10` stability topology, because they
   test whether an apparent edge is a real mechanism or a lucky specification.
2. `MI-03` entry timing and `MI-04` payoff geometry, because they directly shape
   executable expectancy without adding unrelated indicators.
3. `MI-05`, `MI-11`, and `MI-15`, because costs, concurrency, and tails decide
   whether a backtest can become a capital-preserving system.
4. `MI-12` portability and `MI-16` missingness, because external validity and
   incomplete data can invalidate apparently strong results.
5. `MI-13` alternative context and `MI-14` decay monitoring only after a base
   price-action edge exists. They must not be used to rescue a weak signal.
6. `MI-17` thesis integrity is designed alongside every playbook; `MI-18`
   sequential evidence is implemented before any recurring forward edge review.
7. `MI-19` frequency governance accompanies blind feasibility and every later
   stage so neither dormancy nor spam is discovered only after promotion.
8. `MI-20` interaction safety is mandatory before independently tested
   playbooks share paper or live portfolio state.

Infrastructure, collateral-mode, custody, venue, and regulatory risks are
tracked in `RISK_REGISTER.md`. They are readiness gates rather than alpha
features and must not be used to alter an outcome experiment or rescue a weak
signal.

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
2. Complete the roadmap-wide risk audit in `RISK_REGISTER.md` without opening
   EXP-0038 outcomes or retuning its frozen definitions.
3. Freeze the outcome protocol, costs, latency/friction margin, conflict
   ordering, and acceptance rule.
4. Run entry-route and payoff arms on development time only for implementation
   verification; do not promote from it.
5. Evaluate one frozen candidate on chronological time OOS and the held-out
   symbols with embargo where horizons overlap.
6. Reject, revise through a newly registered hypothesis, or nominate exactly
   one challenger for isolated forward shadow.
7. Require operational quality, at least 50 closed forward trades for the first
   edge review, stronger multi-regime evidence before capital scaling, demo
   venue reconciliation, and explicit user approval before any live authority.

This plan runs beside the long-lived shadow collection. Waiting for forward
sample growth does not pause causal research, but historical research can never
backfill or impersonate genuine forward evidence.

The falsification layer is consistent with White's Reality Check and Hansen's
Superior Predictive Ability framework: the relevant question is whether the
best searched candidate is genuinely superior to a registered benchmark after
selection exposure, not whether one isolated backtest looks attractive.

Primary references:

- Halbert White, [A Reality Check for Data Snooping](https://doi.org/10.1111/1468-0262.00152).
- Peter R. Hansen, [A Test for Superior Predictive Ability](https://doi.org/10.1198/073500105000000063).
