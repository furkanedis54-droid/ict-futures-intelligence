# Strategy Evolution Protocol

Status: **governance contract; no strategy, experiment, or order authority**

Last updated: **2026-09-30**

## Purpose

This protocol decides what happens after a strategy accumulates enough OOS and
genuine forward evidence. It prevents two expensive mistakes:

1. restarting the entire research programme after every weak result; and
2. repeatedly patching the same observed losses until noise looks profitable.

The goal is not one allegedly perfect strategy. The intended end state is a
small portfolio of independently validated ICT playbooks whose mechanisms,
regimes, and return paths are genuinely different. Shared data, causality,
execution, risk, portfolio, journal, and operations infrastructure is reused;
candidate-specific edge evidence is never inherited.

## Evidence is diagnosed before a strategy is changed

At the frozen review boundary, classify the result before proposing a revision.
Use net expectancy, profit factor, drawdown, 1x/2x/3x cost stress, opportunity
frequency, concentration, lifecycle attribution, and execution diagnostics.
Win rate alone is never the decision variable.

| Evidence state | Required decision |
| --- | --- |
| Sample or regime coverage insufficient | `INCONCLUSIVE`; continue the unchanged prospective cohort |
| Current data/operations failure | repair infrastructure; do not count corrupted intervals and do not change strategy |
| Gross edge positive but executable net edge fails | freeze strategy identity; run a separately registered execution ablation |
| Edge exists but structural payoff geometry is defective | permit one bounded, outcome-blind geometry hypothesis if a causal mechanism is stated |
| Pre-registered regime split is stable and complementary | retain as a specialist/niche sleeve; do not generalize it to all regimes |
| Adequate sample, negative gross/net edge, broad failure | retire the strategy family; risk sizing, portfolio filters, or higher frequency cannot rescue it |
| Robust positive net evidence | keep as champion; proceed through stress, paper/demo, and explicit approval gates |

`INCONCLUSIVE` is not failure and is not permission to modify rules. A rejected
family is not reopened on the same held-out outcomes.

## What can be reused

The following project evidence is reusable when its hashes, provenance, and
time coverage remain valid:

- normalized market/funding/OI data and integrity labels;
- causal feature implementations and prefix tests;
- exchange adapters, rate limiting, reconnection, backups, and health checks;
- execution simulator, cost tiers, ambiguity rules, and reconciliation;
- universe, portfolio, risk, journal, dashboard, and reason-code contracts;
- multiple-testing ledger and previously observed trial count.

Reusing this infrastructure means a new mechanism does **not** restart the
whole project. It starts at its earliest candidate-specific dependency.

## What must be earned again

A material change creates a new strategy version and must earn its own:

- hypothesis and falsifier;
- causal semantics and timestamp availability proof;
- outcome-blind frequency, payoff, drought, breadth, and concentration gate;
- development and untouched chronological OOS decision;
- genuine prospective forward evidence;
- interaction safety before sharing portfolio capital with another playbook.

No previous strategy's profitable trades, 30 confirmations, or 50 closures are
transferred to a materially changed candidate.

## Change classes and the shortest valid path

### Class 0 — observational or behaviorally equivalent

Examples: dashboard fields, attribution, deterministic performance refactor, or
a bug fix proven to produce identical historical and prefix decisions.

- Require equivalence, regression, and causality tests.
- Existing edge evidence remains attached to the unchanged decision contract.

### Class 1 — execution-only challenger

Examples: DIRECT versus bounded post-only, depth veto, or paper TWAP while
strategy candidate timestamps and trade plans remain identical.

- Reuse strategy signals.
- Run simultaneous prospective paper A/B with identical candidate population.
- Re-earn fill, slippage, partial-fill, latency, and net-cost evidence.
- Execution may veto; it cannot turn negative gross strategy edge positive.

### Class 2 — risk or portfolio overlay

Examples: correlated exposure cap, daily loss stop, or drawdown de-risking.

- Test on the frozen trade stream with time-ordered portfolio accounting.
- Re-earn drawdown, risk-of-ruin, opportunity-cost, and concentration evidence.
- It may preserve capital but cannot rescue a strategy with non-positive net
  expectancy.

### Class 3 — material strategy revision

Examples: changed entry route, stop/invalidation, target hierarchy, regime
eligibility, or use of FR/OI/volume in the decision.

- Register one new causal mechanism, one primary configuration, and at most two
  falsification controls before outcomes.
- Use new untouched time/symbol data or a genuinely prospective cohort.
- Repeat candidate-specific blind feasibility, OOS, and forward gates.
- Preserve the parent result and link the new version; never overwrite it.

### Class 4 — new playbook family

Examples: replacing continuation with derivative-crowding exhaustion reversal,
or adding a separately identified mean-reversion sleeve.

- Enter through full mechanism intake because the decision identity is new.
- Reuse only shared infrastructure and admissible raw data.
- Prove low incremental dependence and interaction safety before portfolio use.

## Bounded revision budget

After a strategy's first adequate forward edge review:

- allow at most one material revision derived from a clearly attributable
  failure mechanism;
- allow at most two preregistered falsification controls;
- prohibit threshold grids, best-symbol/session rescue, repeated target/stop
  movement, or unions assembled after outcomes;
- if the revision fails, retire the family until genuinely new information or
  a new untouched market period justifies a new intake.

Every attempted revision remains in the trial ledger. This is the cost paid for
searching and prevents ten failed versions from disappearing behind one winner.

## Champion–challenger operation

- The current production/shadow baseline is the `CHAMPION`; it is unchanged by
  challenger research.
- At most one outcome-bearing `CHALLENGER` per playbook family is active.
- Challengers begin observation-only and cannot emit real orders.
- A challenger replaces a champion only after net OOS and forward superiority
  survives costs, drawdown, concentration, frequency, and interaction review.
- A complementary challenger may become a separate sleeve rather than replace
  the champion, but correlated candidates are clustered and portfolio-vetoed.
- An accepted champion receives forward decay monitoring; decay pauses scaling
  and opens review, never automatic retuning.

## How the best system is built without lowering quality

The main improvement loop is therefore:

1. diagnose the failed information family rather than edit visible losers;
2. make the smallest **material** causal hypothesis that answers that failure;
3. eliminate weak ideas cheaply with outcome-blind feasibility and payoff
   geometry before using outcome data;
4. expose only one frozen challenger to untouched OOS;
5. require genuine forward confirmation and executable net performance;
6. retain independent winners as separate sleeves and reject redundant ones;
7. allocate risk by portfolio dependence and drawdown, not by confidence-score
   stacking or recent win rate.

This process can improve the system, but it cannot guarantee a profitable
strategy or a particular success rate. Its value is that failures become
information without becoming post-hoc curve fitting.

## Application to the current project

- The active HTF forward baseline stays unchanged through its frozen 30/50
  checkpoints. Two closed losses are far too few for revision.
- The derivative-crowding candidate is a separate Class-4 family. Its natural
  OI/funding/volume evidence, blind preflight, OOS, and isolated forward gates
  cannot inherit HTF results.
- Reliable Altcoin discovery increases opportunity supply and execution
  coverage; it does not transfer edge or admit symbols before 14-day/56-bucket
  gates.
- When 50 HTF trades close, classify the failure mode first. Only a clearly
  attributable Class-1/2/3 question may enter the bounded revision budget.
  Broad negative edge retires the family and advances a genuinely distinct
  playbook rather than another cosmetic filter.

## Machine-readable enforcement

`configs/strategy/strategy_portfolio_registry_v1.json` implements the current
observation-only portfolio ledger. The pure domain validator enforces exactly
one incumbent champion, at most one active challenger per family, the one-plus-
two material-revision budget, explicit retirement, no edge transfer, no
win-rate-only promotion, and no attempt to rescue negative edge with risk
overlays. Invalid or missing registry state fails visible in the forward
checkpoint bundle but cannot change the baseline or submit an order.

The current registry deliberately labels `HTF_FROZEN_BASELINE_V1` as both
`CHAMPION` and `UNPROVEN`: champion is an operational role, while edge remains
unproven until the frozen evidence gates close. The derivative-crowding family
is the sole active challenger and remains in data warmup with no experiment ID,
outcome evaluation, or promotion eligibility. Five earlier research families
remain visible as retired rather than disappearing from the search history.
