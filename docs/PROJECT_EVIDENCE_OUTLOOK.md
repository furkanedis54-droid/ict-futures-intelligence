# Project Evidence Outlook

Status: **engineering foundation credible; durable trading edge unproven**

Last updated: **2026-09-24**

## Current management assessment

The project has two deliberately separate outcomes:

1. Building a reliable, causal research and forward-observation platform.
2. Discovering a strategy that remains net profitable out of sample, forward,
   after realistic costs and through changing regimes.

The first outcome currently has **high qualitative confidence**. The system has
deterministic contracts, future-leak tests, a supervised 100-symbol shadow
collector, durable health attestations, verified backups, reconciliation, and
explicit veto/reason attribution.

The second outcome remains **unproven and low-confidence today**. The active
forward cohort has no genuine `LIVE` confirmation yet, the earlier HTF evidence
does not authorize a profitability claim, and EXP-0038 has intentionally not
opened outcomes. A numerical success probability would therefore be false
precision and is prohibited until calibrated out-of-sample evidence exists.

The working assumption is that substantial strategy revision may still be
required. The project should be judged by whether it rejects weak ideas early
and preserves capital, not by whether every registered playbook is promoted.

## Evidence ladder for long-run profitability

1. **Operational integrity:** sustained fresh panels, at least 90% quote/L1
   capture, explicit depth coverage, and zero unresolved lifecycle or
   reconciliation defects.
2. **Frozen historical evidence:** chronological, embargoed OOS evaluation with
   positive net expectancy, profit factor above 1, acceptable drawdown, stable
   frequency, and survival at 2x/3x costs.
3. **Selection-risk control:** full trial accounting, Deflated Sharpe and
   minimum-track-record diagnostics when valid, plus symbol/time/capacity
   concentration checks.
4. **Forward confirmation:** at least 30 genuine confirmations for operational
   review and at least 50 closed forward trades for the first edge review. A
   stronger capital decision should normally require 150-200 or more closed
   forward trades spanning at least two materially different regimes.
5. **Venue proof:** demo acknowledgement, partial fill, cancel, reject,
   reconnect, and state reconciliation using the same order contract.
6. **Controlled capital ladder:** paper, then minimum-risk live only after
   explicit user approval, then stepwise scaling. Every level keeps exposure
   caps, drawdown limits, and a tested kill switch.

Passing a level permits review, never automatic promotion.

## Added architectural safeguards

- Keep the frozen baseline as champion and every new idea as a separately
  versioned challenger.
- Account for every attempted threshold, route, target, clock, feature, and
  subgroup so repeated testing cannot disappear from the record.
- Use block-based uncertainty analysis only after the OOS return path is frozen;
  retain serial dependence and clustered losses.
- Audit delisted and formerly liquid symbols before claiming that a current
  universe generalizes historically.
- Monitor live feature/population drift and execution degradation separately;
  either may pause scaling but neither may rewrite strategy history.
- Prefer a small portfolio of independently evidenced playbooks over one large
  composite score whose components double-count the same information.

## Immediate next decision

Run EXP-0038 trade-plan feasibility across the frozen ten-symbol cohort without
accessing outcomes. Report the Daily-aligned population, structurally valid
plans, room labels, and terminal lifecycle reasons by development/held-out
symbol group. Only after that audit passes may a separately preregistered
outcome experiment be considered.

The subsequent strategy-development queue deliberately excludes cosmetic
threshold tuning and is defined in
[`STRATEGY_MATERIAL_IMPROVEMENT_PLAN.md`](STRATEGY_MATERIAL_IMPROVEMENT_PLAN.md).
Its second layer adds falsification controls, stability plateaus, opportunity
cost, venue portability, leverage-crowding metadata, edge-decay monitoring,
adversarial tail tests, and conservative treatment of missing execution data.

Target quality has its own saved protocol in
[`TARGET_AND_EXIT_RESEARCH.md`](TARGET_AND_EXIT_RESEARCH.md). It prevents short,
cost-dominated profit objectives without assuming that farther targets are
automatically superior.

The project will also treat abstention as an explicit capital-preservation
decision rather than a missing signal. See
[`THESIS_INTEGRITY_AND_ABSTENTION.md`](THESIS_INTEGRITY_AND_ABSTENTION.md) for
the causal thesis graph, rejected-candidate ledger, and sequential forward
evidence rules.

Opportunity frequency is governed separately in
[`OPPORTUNITY_FREQUENCY_GOVERNANCE.md`](OPPORTUNITY_FREQUENCY_GOVERNANCE.md).
The primary engine must be frequent enough to evaluate and deploy, while rare
robust models remain optional sleeves and high-count cost-dominated models are
classified as spam rather than progress.
