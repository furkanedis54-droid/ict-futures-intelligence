# Thesis Integrity and Abstention Architecture

Status: **planned research; no strategy, risk, execution, or production authority**

Last updated: **2026-09-24**

## Architectural recommendation

Treat the option not to trade as a first-class source of capital preservation.
The system should not ask only “is there an entry pattern?” It should verify
that one coherent, timestamp-valid thesis connects context, liquidity event,
location, confirmation, invalidation, destination, risk, portfolio fit, and
execution feasibility.

This is not a confidence score and not a win-probability model. It is a causal
integrity check over named facts and vetoes.

## Thesis graph

Every proposed trade must preserve this ordered chain:

`PLAYBOOK_IDENTITY -> DIRECTIONAL_CONTEXT -> LIQUIDITY_EVENT -> LOCATION ->`
`CONFIRMATION -> STRUCTURAL_INVALIDATION -> TARGET_ROOM -> RISK -> PORTFOLIO ->`
`EXECUTION`

Each node stores its own `event_time`, `available_at`, provenance, quality, and
reason codes. A later node cannot repair an absent earlier identity fact and a
later layer cannot override an earlier veto.

Allowed states are deliberately distinct:

- `WAIT`: the thesis may still develop within its valid window;
- `NO_TRADE`: the opportunity completed without a valid thesis;
- `DATA_UNAVAILABLE`: a required fact cannot be established safely;
- `VETOED`: strategy was valid but risk, portfolio, or execution rejected it;
- `MISSED`: the executable entry passed and chasing is forbidden;
- `ACTIONABLE`: every required fact is timely and every independent layer
  approved it.

## Material abstention reasons

The initial research vocabulary should include:

- `PLAYBOOK_IDENTITY_CONFLICT`;
- `DIRECTIONAL_CONTEXT_UNRESOLVED`;
- `LIQUIDITY_EVENT_AMBIGUOUS`;
- `LOCATION_NOT_CAUSALLY_AVAILABLE`;
- `CONFIRMATION_TOO_GENERIC`;
- `STRUCTURAL_INVALIDATION_INVALID`;
- `INSUFFICIENT_NET_TARGET_ROOM`;
- `THESIS_WINDOW_EXPIRED`;
- `EXECUTION_COST_DOMINATES_REWARD`;
- `MARKET_DATA_QUALITY_UNSAFE`;
- `CORRELATED_EXPOSURE_CONFLICT`;
- `CAPACITY_OR_DEPTH_VETO`.

These reasons must remain attributable; they may not be collapsed into one
opaque score.

## Counterfactual shadow ledger

Preserve every abstained, missed, risk-vetoed, portfolio-vetoed, and
execution-vetoed candidate with the facts available at its decision time.
Observe subsequent outcomes in a separate shadow branch without changing the
original decision. This supports three questions:

1. Did abstention remove losses or merely reduce frequency?
2. Which vetoes protect tail risk after costs?
3. Are apparently good rejected outcomes isolated hindsight examples or a
   stable, preregisterable challenger hypothesis?

Rejected outcomes never grant permission to rewrite their historical reason.
A possible improvement becomes a new versioned experiment on untouched data.

## Abstention diagnostics

Report by playbook and decision stage:

- candidate coverage and abstention rate;
- `WAIT -> ACTIONABLE`, `WAIT -> NO_TRADE`, `MISSED`, and expiry transitions;
- reason-code distribution and stability over time;
- accepted versus rejected net outcomes only after the comparison is
  preregistered and its sample gate passes;
- drawdown and tail-loss contribution removed by each independent veto;
- opportunity cost from rejected winners;
- concentration of acceptance in symbol, direction, session, and regime;
- frequency collapse and months with no eligible opportunity;
- 1x/2x/3x cost sensitivity and execution-data completeness.

The goal is not maximum rejection. The goal is the best robust trade-off between
selective coverage, net expectancy, drawdown, and deployable frequency.

## Sequential evidence governance

Forward evidence will be inspected repeatedly while it accumulates. Ordinary
fixed-sample intervals can become misleading if promotion is triggered by
whichever interim checkpoint first looks favorable. Therefore:

- retain minimum operational and closed-trade sample gates;
- preregister review frequency, null, objective, stopping rule, and maximum
  horizon before comparative results are visible;
- use time-uniform confidence sequences or another justified anytime-valid
  method only when its assumptions match the dependent trading series;
- keep playbook, capacity tier, and trial-family multiplicity explicit;
- allow early rejection for safety or futility, but never automatic live
  promotion from one favorable interim reading;
- classify unresolved evidence as `INCONCLUSIVE`, not as hidden success.

Anytime-valid evidence is an uncertainty-control tool. It does not create edge,
remove the need for forward observations, or authorize setup probabilities.

## Promotion boundary

The thesis-integrity engine begins as an observation-only shadow evaluator.
An abstention reason may become a production identity gate or veto only after:

1. its semantics and availability are frozen;
2. prefix/future-leak tests pass;
3. the full rejected cohort remains observable;
4. chronological OOS shows material net benefit without unacceptable frequency
   or concentration damage;
5. 2x/3x cost and tail tests survive;
6. forward evidence reproduces the result; and
7. the user explicitly reviews the proposed baseline change.

## Research basis

The general decision-theory idea that rejecting uncertain cases can trade
coverage for error control dates to Chow's reject-option formulation:
[On Optimum Recognition Error and Reject Tradeoff](https://doi.org/10.1109/TIT.1970.1054406).
The project does not import a classifier or probability threshold from that
paper; it adopts only the explicit abstention principle.

For repeated forward review, Howard et al. develop intervals valid uniformly
over time: [Time-Uniform, Nonparametric, Nonasymptotic Confidence
Sequences](https://doi.org/10.1214/20-AOS1991). Applicability to dependent,
clustered trading outcomes must be established before use.
