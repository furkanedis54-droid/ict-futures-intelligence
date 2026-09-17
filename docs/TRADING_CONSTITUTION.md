# Trading Constitution

## Purpose

The system exists to formalize how a professional futures trader discovers, monitors, validates, risks, executes, and manages ICT-based opportunities. It is not a mechanism for combining indicators into `LONG`/`SHORT` signals.

## Constitutional principles

1. **Opportunity before signal.** Observe an opportunity through explicit lifecycle states. A setup may remain `WATCHING` or `ARMED`; incomplete does not mean invalid.
2. **No forced trade.** `NO_TRADE`, `INVALIDATED`, and `EXPIRED` are correct outcomes. Excessive selectivity is also a defect and must be visible in the candidate funnel.
3. **ICT owns alpha semantics.** Structure, liquidity, location, displacement, and playbook logic form the primary hypothesis. Context modules provide distinct information rather than votes from unrelated strategies.
4. **Causality is absolute.** Every decision uses only information available at its decision timestamp. Repainting and silent historical revision are defects.
5. **Hard gates are scarce.** Hard requirements identify the playbook or protect data, feasibility, account, and thesis integrity. Supportive evidence adjusts quality or warnings.
6. **Independent authority.** Strategy proposes. Risk, portfolio, and execution each decide within their mandate and may veto. No score can bypass a veto.
7. **Thesis-based risk.** Entry, invalidation, and targets must be structurally related. Minimum reward/risk and executable costs are evaluated before approval.
8. **Measure the funnel.** Count observations, contexts, candidates, states, triggers, vetoes, executions, expirations, and near misses. Attribute every loss of opportunity.
9. **Learn from rejects.** Rejected setups remain in a research-only shadow book. Counterfactual outcomes never rewrite historical production decisions.
10. **Evidence earns complexity.** A feature enters production only after controlled ablation and out-of-sample incremental value. Redundant information is rejected.
11. **Robust expectancy over cosmetics.** Evaluate expectancy, average R, profit factor, drawdown, recovery, tail behavior, frequency, exposure, MFE, and MAE. Win rate alone is not an objective.
12. **One logic across modes.** Backtest, paper, and live invoke the same domain and strategy decisions against different ports/adapters.
13. **Explain every decision.** A candidate and every authority decision carry facts, warnings, reason codes, timestamps, and relevant configuration versions.
14. **Personal system first.** SaaS and multi-user concerns remain outside the boundary until explicitly authorized.

## Information families

| Family | Question | May do | Must not do alone |
| --- | --- | --- | --- |
| Structure | What has price structurally done? | Identify causal swings/BOS/MSS | Predict direction without context |
| Liquidity | Where is liquidity and was it taken/reclaimed? | Describe levels/events/targets | Treat every wick as a setup |
| Location | Where is price in the dealing range/POI? | Qualify ICT location | Generate a trade by itself |
| Displacement | Was repricing meaningful? | Measure impulse quality | Use an unvalidated magic threshold |
| Auction/value | Where is accepted/rejected value? | Contextualize location | Emit long/short independently |
| Order flow | Who appears to participate? | Confirm/weaken setup | Override price/structure |
| Derivatives | Is leverage crowded/changing? | Describe positioning risk | Interpret OI directionally in isolation |
| Regime/volatility | What environment applies? | Segment outcomes/adapt constraints | Retrospectively label with future bars |
| Market context | Is the move broad/relative/idiosyncratic? | Rank/contextualize assets | Kill all altcoin opportunities via one BTC gate |
| Risk/portfolio | Is risk permissible and coherent? | Size or veto | Invent alpha |
| Execution | Can the plan be filled realistically? | Estimate costs or veto | Predict strategic direction |

## State semantics

Initial vocabulary, subject to a versioned ADR before implementation:

`DISCOVERED → WATCHING → APPROACHING_POI → ARMED → EVENT_DETECTED → CONFIRMED → TRIGGERED → EXECUTABLE → IN_POSITION → CLOSED`

Terminal or side exits: `INVALIDATED`, `EXPIRED`, `NO_TRADE`, `DATA_INVALID`, `RISK_REJECTED`, `PORTFOLIO_REJECTED`, `EXECUTION_REJECTED`.

States express known facts at a point in time. A transition records its cause. `WAIT` is a presentation decision for valid non-terminal developing states, not a replacement state.

## Claims policy

- `Quality A+` means strong conformance to a specific playbook in its relevant context; it does not mean highest confirmation count.
- `87/100` means a bounded quality index only if its construction is documented; it never means 87% win probability.
- Probability requires a labeled dataset, time-aware OOS validation, calibration assessment, and explicit model/version provenance.
- Backtest performance is research evidence, not a promise of live performance.
