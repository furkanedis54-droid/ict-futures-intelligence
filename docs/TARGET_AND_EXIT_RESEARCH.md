# Target and Exit Research Architecture

Status: **planned research; no strategy, execution, or production authority**

Last updated: **2026-09-24**

## Objective

Avoid economically trivial, friction-dominated trades without manufacturing
larger targets after seeing future price. Take profit must be defined from
information available when the plan is created and evaluated relative to the
same structural invalidation that defines risk.

“A longer TP” is not automatically better. The objective is a target with a
defensible liquidity/structure destination, sufficient net reward relative to
structural risk and costs, and a realistic path before thesis expiry.

## Non-negotiable rules

- Stop remains the structural thesis invalidation; TP cannot justify widening
  the stop or increasing size.
- Every target and its priority are frozen at decision time. Future extrema,
  hindsight zones, and post-entry target shopping are forbidden.
- Reward is measured in net `R` after registered fees, spread, slippage,
  funding, and applicable execution penalties—not in raw price distance alone.
- If no legitimate target offers sufficient room, `INSUFFICIENT_ROOM` and
  `NO_TRADE` are valid outcomes. Trade frequency is not a reason to accept a
  friction-dominated target.
- A nearer liquidity level may obstruct a farther target. The model must record
  both the intended objective and intervening opposing liquidity.
- Targets may differ by playbook; trend continuation, HTF reversal, and
  London/Asia intraday trades must not share one exit rule by convenience.
- Partial exits, trailing stops, break-even moves, and time exits are distinct
  policies. None may be mixed into the baseline without separate attribution.

## Causal target map

At plan creation, store all available candidates without selecting by outcome:

1. Fixed `2R` benchmark.
2. Fixed `3R` benchmark.
3. Opposite Asia-range boundary for the intraday playbook.
4. Prior-day high/low and registered session external liquidity.
5. Nearest confirmed opposing HTF swing or liquidity objective.
6. Registered unmitigated opposing FVG/order-block boundary when it represents
   a destination rather than merely another correlated label.
7. A vertical time barrier tied to the playbook/session thesis.

Each candidate records `event_time`, `available_at`, price, direction, source
timeframe, provenance, distance in gross/net `R`, intervening-liquidity count,
and data-quality state.

Minimum attributable reason vocabulary for later contracts:

- `TARGET_DATA_UNAVAILABLE`;
- `NO_CAUSAL_LIQUIDITY_OBJECTIVE`;
- `INSUFFICIENT_GROSS_ROOM`;
- `INSUFFICIENT_NET_ROOM_AFTER_COSTS`;
- `INTERVENING_LIQUIDITY_OBSTRUCTION`;
- `TARGET_AFTER_THESIS_EXPIRY`;
- `AMBIGUOUS_STOP_TARGET_ORDERING`;
- `EXIT_EXECUTION_EVIDENCE_MISSING`.

During the current blind pass these are descriptive feasibility outcomes. None
becomes a hard production gate until a later preregistered experiment earns it.

## Preregistered exit families

### TP-00 — fixed-R controls

Keep 2R and 3R as transparent reference arms. They are controls, not assumed
winners and not permission to optimize arbitrary decimal R values.

### TP-01 — nearest valid external liquidity

Exit at the nearest causally known external-liquidity objective that is beyond
the registered minimum-room label. If the nearest obstacle is too close, mark
the plan `INSUFFICIENT_ROOM`; do not skip it retrospectively to choose a farther
level that happened to be reached.

### TP-02 — playbook destination

Use the destination implied by setup identity: opposite Asia boundary for the
intraday raid model, opposing HTF liquidity for reversal, and the next aligned
external objective for continuation. This tests whether the playbook predicts
where price should travel, not merely initial direction.

### TP-03 — predeclared partial realization

Only after base-signal edge exists, compare no partial exit with one simple
predeclared realization schedule. Report expectancy, drawdown, right-tail loss,
fees, remaining-position exposure, and giveback. Multiple fraction/level grids
count as multiple trials.

### TP-04 — causal structural trail

Only after base-signal edge exists, test a trail that moves after a closed,
causally confirmed continuation structure event. Never trail from a future
extreme, arbitrary percentage, or unconfirmed pivot. Break-even is a separate
arm because it can truncate winners and is not automatically risk-free after
costs.

### TP-05 — thesis time exit

If the expected session or holding horizon ends without target or invalidation,
close under a frozen time rule. Time expiry prevents unlimited capital lock-up
and keeps an intraday thesis from silently becoming a swing trade.

## “Sinek ısırığı” prevention diagnostics

Before any target policy can be nominated, report:

- gross target distance and net target distance in `R`;
- round-trip cost as a fraction of intended gross reward;
- nearest opposing-liquidity distance;
- target-hit, stop-hit, time-expired, and ambiguous-ordering counts;
- net expectancy, profit factor, chronological max drawdown, and median hold;
- MFE, MAE, realized-R, and MFE giveback distributions;
- percentage of winners whose realized net reward is economically dominated by
  costs or by one normal adverse price increment;
- result stability by playbook, symbol, direction, time block, capacity tier,
  and 1x/2x/3x cost stress;
- portfolio occupancy and better-opportunity displacement while the trade is
  open.

MFE/MAE are diagnostic hindsight measurements. They may reveal exit behavior,
but the future MFE of a particular trade is never an input to its target.

## Selection and promotion rule

The first EXP-0038 outcome experiment must retain frozen 2R and 3R arms plus
causal target-map labels. It must not select an exit on held-out symbols. A
dynamic target family is eligible for a later challenger only if it:

1. improves the registered net objective on chronological OOS;
2. remains viable at 2x/3x costs;
3. is not dependent on one symbol, direction, or short regime;
4. does not create unacceptable drawdown, holding time, or portfolio occupancy;
5. survives pessimistic intrabar ordering and executable fill assumptions; and
6. later reproduces in genuine forward shadow observations.

No single metric, including win rate or average R, can promote an exit rule.

## Relationship to current work

The current queued EXP-0038 feasibility step only computes the already-frozen
2R/3R room and known opposing-Asia-boundary labels without outcomes. It does
not implement TP selection. This target architecture becomes active only when
the outcome protocol is separately preregistered and the relevant evidence
gate opens.

Transaction costs must be modeled jointly with entry and exit rather than
treated as a final cosmetic deduction; optimal entry/exit regions can change
when costs and stop constraints change. See Leung and Li,
[Optimal Mean Reversion Trading with Transaction Costs and Stop-Loss Exit](https://doi.org/10.1142/S021902491550020X),
as methodological motivation only—the project does not adopt their
mean-reversion model.
