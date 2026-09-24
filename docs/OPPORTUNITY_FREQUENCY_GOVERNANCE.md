# Opportunity Frequency Governance

Status: **planning requirement; observation-only until separately registered**

Last updated: **2026-09-24**

## User objective

Avoid both failure modes:

1. a “perfect” setup definition that produces only one or two trades per year;
2. a permissive funnel that produces duplicate, low-quality, or cost-dominated
   trade spam.

The system should continuously find and develop opportunities across its
registered universe, but it must never manufacture an actionable trade. “Always
finding opportunities” means continuous causal scanning and a healthy candidate
funnel; it does not mean always holding a position.

## Frequency is a co-objective, not the edge objective

Primary optimization remains robust net expectancy subject to drawdown,
execution, concentration, and causality constraints. Frequency is monitored as
a deployability and learning-speed constraint. Win rate and trade count alone
cannot promote a strategy.

The intended balance is:

- frequent raw observations and developing candidates;
- selective but recurring confirmations;
- fewer executable plans after risk, portfolio, and execution vetoes;
- no forced fill when the complete thesis is absent.

## Funnel stages

Measure frequency separately at every stage:

`OBSERVED -> CANDIDATE -> ARMED -> CONFIRMED -> ACTIONABLE ->`
`RISK_APPROVED -> PORTFOLIO_APPROVED -> EXECUTABLE -> CLOSED`

Do not report raw pattern frequency as trade frequency. Every loss of population
must have stage and reason attribution. `WAIT`, `NO_TRADE`, `MISSED`, `EXPIRED`,
data failure, and each veto remain separate.

## Anti-dormancy requirement

Before a candidate can be called a primary strategy, its frozen historical
opportunity process over the intended universe should support at least **50
executable-plan opportunities per 365-day equivalent** after identity gates but
before discretionary capital scaling. This is a planning/deployability floor,
not a license to weaken the setup or a profitability claim.

- Below 12 per 365-day equivalent: `DORMANT`; research-only or niche sleeve.
- 12-49: `THIN`; may become a diversifying sleeve but not the primary engine.
- 50 or more: `FREQUENCY_REVIEWABLE`; still requires every edge, cost,
  concentration, and forward gate.

These labels are evaluated with exposure-adjusted time. Partial datasets cannot
be naively annualized, and forward frequency cannot be backfilled. The numeric
bands are user-directed operational requirements and must be preregistered
before they influence a candidate decision.

## Anti-spam requirement

There is no universal maximum trade count. High frequency is spam when its
incremental decisions do not represent independent, executable theses. Report:

- one-trade-per-base-opportunity compliance;
- duplicate confirmations from the same liquidity event;
- correlated symbol clusters and common BTC/market exposure;
- same-playbook re-entry and cooldown behavior;
- gross-to-actionable and actionable-to-executable conversion;
- cost-dominated trade share;
- median, 90th, and 95th percentile time between actionable opportunities;
- rolling 30/90/365-day counts and longest opportunity drought;
- symbol, direction, session, and playbook concentration;
- portfolio rejection and better-opportunity displacement.

A high-count model fails if deduplication, realistic costs, or portfolio netting
removes its apparent advantage.

## How to create opportunity supply without lowering quality

Use breadth and independent playbooks, not looser definitions:

1. Keep the 100-symbol liquidity-governed observation universe healthy.
2. Maintain separate trend-continuation, HTF liquidity-reversal, and
   London/Asia intraday sleeves.
3. Allow each sleeve to specialize by market condition without combining their
   scores or thresholds.
4. Deduplicate shared liquidity events and correlated asset expressions at the
   portfolio layer.
5. Preserve candidates rejected by later layers so the system can distinguish
   scarce strategy opportunities from excessive portfolio/execution vetoes.

A rare but robust playbook may remain valuable as a diversifier. It is not
discarded merely for being rare, but it cannot be represented as the always-on
primary opportunity engine.

## Promotion matrix

| Edge evidence | Frequency | Decision |
| --- | --- | --- |
| weak or negative | any | reject; frequency cannot rescue it |
| unproven | high | observation only; possible saturation/spam |
| robust | dormant/thin | niche sleeve or continue collecting |
| robust | reviewable | eligible for forward challenger review |
| robust | high but cost/concentration dominated | reject or execution/portfolio redesign |

## Current project application

- The active HTF shadow engine remains unchanged and continues collecting its
  genuine funnel.
- EXP-0038's 94.93% entry-fact incidence is definition saturation, not healthy
  trade frequency. Daily alignment, structural validity, target room, and
  lifecycle feasibility must show where real selectivity enters.
- The next blind feasibility report must include stage-by-stage counts by
  development/held-out group, annualized-equivalent opportunity supply, median
  interarrival time, longest drought, and concentration—without outcomes.
- Later outcome work evaluates net expectancy and cost survival inside the
  frozen frequency population; it must not retune definitions to hit a quota.

Relevant research confirms why activity cannot be evaluated without costs:
ignoring fees or liquidity costs can inflate trading-rule discoveries even
under multiple-testing procedures. See Carrasco and Koné,
[No Pain, No Gain](https://doi.org/10.1016/j.econlet.2022.110584).
