# Experiments

Versioned manifests and reports will live here after a baseline exists. Phase 0 contains no fabricated experiments or performance claims.

## Completed

- [`EXP-0001-exit-policy-oos`](EXP-0001-exit-policy-oos/report.md) — BTCUSDT
  15m chronological OOS comparison of baseline, Variant A, and Variant B.
  Decision: **REJECT**; neither liquidity-aware variant improved both net
  expectancy R and max drawdown R versus baseline.
- [`EXP-0002-cost-feasibility-oos`](EXP-0002-cost-feasibility-oos/report.md)
  — safety audit of the versioned execution-cost veto on the same BTCUSDT OOS
  window. Status: **SAFETY_FILTER_ACTIVE**; infeasible candidates and entry-bar
  ambiguity were reduced, but survivor expectancy remained negative.
- [`EXP-0003-entry-path-audit`](EXP-0003-entry-path-audit/report.md) — causal
  BTCUSDT 1m replay of coarse fills and the 13 EXP-0002 OOS survivors. Status:
  **DIAGNOSTIC_ONLY**; the main follow-up candidate is pending-order lifecycle
  expiry, while stop-path evidence remains too small for a stop-policy change.
- [`EXP-0004-pending-order-lifecycle`](EXP-0004-pending-order-lifecycle/report.md)
  — unlimited pending orders versus 4/8/16 parent-bar TTL policies with 1m
  execution replay. Decision: **REJECT fixed TTL for production**; drawdown fell
  with trade count, but no TTL improved both expectancy and drawdown.
- [`EXP-0005-structural-freshness`](EXP-0005-structural-freshness/report.md) —
  opposing-MSS, newest-same-side, and hybrid pending-order invalidation
  ablations with 1m execution replay. Status: **DIAGNOSTIC_ONLY**;
  `LATEST_SAME_SIDE` is nominated for sealed-forward evaluation, not production.
- [`EXP-0006-entry-mtf-alignment`](EXP-0006-entry-mtf-alignment/report.md) —
  2×2 proximal/CE entry and HTF trend/key-zone factorial with 1m execution
  replay. Decision: **REJECT**; CE worsened expectancy and drawdown, while HTF
  key-zone gates collapsed the OOS population to one trade per gated variant.
- [`EXP-0007-liquidity-sweep-alpha`](EXP-0007-liquidity-sweep-alpha/report.md)
  — 2×2 sweep-reclaim and MSS-displacement alpha redesign with attributable
  strategy rejects and 1m execution replay. Status: **DIAGNOSTIC_ONLY**;
  `STRONG_RECLAIM` is nominated for sealed-forward evaluation, while both
  displacement variants are rejected.
- [`EXP-0011-htf-swing-foundation`](EXP-0011-htf-swing-foundation/report.md) -
  data-readiness audit that exposed a native-4H/source-1H contradiction.
- [`EXP-0012-htf-canonicalization`](EXP-0012-htf-canonicalization/report.md) -
  accepted the pinned USD-M 1H stream as the sole causal source for 4H and
  Daily bars; status: **FOUNDATION_READY**.
- [`EXP-0013-htf-alpha-funnel`](EXP-0013-htf-alpha-funnel/report.md) - strict
  Daily context, 4H sweep/MSS/displacement and 1H FVG entry funnel. Status:
  **DESCRIPTIVE_ONLY**; two candidates are far too few for an edge claim.
- [`EXP-0014-htf-multi-asset-density`](EXP-0014-htf-multi-asset-density/report.md)
  - frozen EXP-0013 rules across seven USD-M majors. Status:
  **DENSITY_INSUFFICIENT**; nine candidates in two years.
- [`EXP-0015-daily-context-role-ablation`](EXP-0015-daily-context-role-ablation/report.md)
  - one-factor test of Daily evidence as a hard gate versus quality context.
  Status: **NOMINATED_FOR_OUTCOME_REPLAY**; 63 unique candidates, 60 cost-approved,
  with no PnL or production claim.
- [`EXP-0016-htf-causal-outcome-replay`](EXP-0016-htf-causal-outcome-replay/report.md)
  - causal 24-hour limit-order replay with conservative 1H ambiguity handling.
  Status: **RESEARCH_GATE_FAILED**; negative net expectancy and excessive
  signal-level drawdown require entry-path and context-semantic audits.
- [`EXP-0017-daily-bias-semantic-audit`](EXP-0017-daily-bias-semantic-audit/report.md)
  - exact Daily break provenance, freshness, sweep-to-entry drift, and prefix
  invariance audit. Status: **SEMANTICS_VERIFIED**; the label is causal and
  fresh, but its adverse outcome has no production or inversion authority.
- [`EXP-0018-htf-entry-path-audit`](EXP-0018-htf-entry-path-audit/report.md) -
  conservative post-fill MFE/MAE using only complete candles between fill and
  exit. Status: **DIAGNOSTIC_COMPLETE**; 11 of 39 stops first reached +1R.
- [`EXP-0019-htf-breakeven-ablation`](EXP-0019-htf-breakeven-ablation/report.md)
  - baseline versus next-candle-effective breakeven after a closed +1R candle.
  Decision: **REJECT**; drawdown improved, but profit factor and second-half
  expectancy deteriorated.
- [`EXP-0020-htf-sweep-reclaim-ablation`](EXP-0020-htf-sweep-reclaim-ablation/report.md)
  - frozen baseline versus the previously registered 0.50 4H reclaim-strength
  gate. Status: **NOMINATED_FOR_PROSPECTIVE_REPLAY**; every relative gate
  improved, but expectancy remains negative and there is no production claim.
- [`EXP-0021-h1-retrace-confirmation`](EXP-0021-h1-retrace-confirmation/report.md)
  - passive first-FVG limit versus a causal, later closed 1H retrace-rejection
  market confirmation on the frozen strong-reclaim population. Status:
  **NOMINATED_FOR_PROSPECTIVE_REPLAY**; 23 closed confirmations produced
  +0.1962R net expectancy, 1.313 profit factor, and 5.05R max drawdown, but no
  live or production authority is granted.
- [`EXP-0022-prospective-delivery-shadow`](EXP-0022-prospective-delivery-shadow/report.md)
  - append-only, fresh-quote delivery audit started in shadow mode. Status:
  **COLLECTING**; current legacy rows validate plumbing only, while HTF evidence
  begins only when a frozen EXP-0021 market-confirmation signal is observed.
- [`EXP-0022C-capacity-gated-forward-100`](EXP-0022C-capacity-gated-forward-100/report.md)
  - immutable 60-symbol core plus a 40-symbol extension after causal capacity
  optimization. Status: **CAPACITY_GATE_PASSED_READY_FOR_FORWARD_ACTIVATION**;
  no strategy threshold, portfolio cap, Telegram, or order authority changed.
- [`EXP-0023-feature-census`](EXP-0023-feature-census/report.md) - causal feature
  inventory and redundancy audit. No feature was promoted.
- [`EXP-0024-entry-route-ablation`](EXP-0024-entry-route-ablation/report.md) -
  H1 rejection versus CSD, iFVG, and controlled union. No challenger met every
  preregistered requirement; H1 rejection remains the baseline.
- [`EXP-0025-pd-array-quality`](EXP-0025-pd-array-quality/report.md) - descriptive
  PD-array/value-location cohorts. Two labels were nominated only as forward
  metadata; no score or gate was created.
- [`EXP-0026-volume-participation`](EXP-0026-volume-participation/report.md) -
  causal relative-volume audit. Elevated H1 confirmation volume was nominated
  only as forward metadata; no absolute-volume rule was introduced.
- [`EXP-0027-playbook-separation`](EXP-0027-playbook-separation/report.md) -
  outcome-independent Daily-aligned continuation versus Daily-opposed HTF
  liquidity-reversal identities. Status: **SEPARATED_FOR_INDEPENDENT_RESEARCH**;
  small development cohorts must remain separately reported and cannot justify
  a production gate or edge claim.
- [`EXP-0028-portfolio-dependence-readiness`](EXP-0028-portfolio-dependence-readiness/report.md)
  - forward 1H return-panel readiness gate for later rolling correlation and
  BTC-beta research. Status: **COLLECTING_FORWARD_DEPENDENCE_PANEL**; no model
  was estimated and the conservative static portfolio policy is unchanged.
- [`EXP-0028B-portfolio-dependence-readiness-100`](EXP-0028B-portfolio-dependence-readiness-100/report.md)
  - distinct forward panel gate for the nested 100-symbol cohort. Status:
  **COLLECTING_FORWARD_DEPENDENCE_PANEL**; no correlation/beta model exists and
  the one-cluster safety baseline remains active.
- [`EXP-0029-two-stage-notification-lifecycle`](EXP-0029-two-stage-notification-lifecycle/report.md)
  - deterministic early/actionable/terminal notification projection and dual
  authorization gate. Status: **CONTRACT_READY_AWAITING_OPERATIONAL_GATE**;
  Telegram is not wired and no external message is sent.
- [`EXP-0030-twap-necessity-gate`](EXP-0030-twap-necessity-gate/report.md)
  - notional-specific forward depth, scheduling, and paper-fill readiness gate.
  Status: **COLLECTING_FORWARD_EXECUTION_EVIDENCE**; no TWAP slicing or order
  authority was introduced.
- [`EXP-0031-demo-venue-reconciliation`](EXP-0031-demo-venue-reconciliation/report.md)
  - deterministic acknowledgement/fill/cancel/reject/timeout, duplicate,
  sequence-gap and reconnect-snapshot contract audit. Status:
  **CONTRACT_READY_AWAITING_DEMO_AUTHORIZATION**; no external request or order
  was submitted.
- [`EXP-0032-forward-edge-readiness`](EXP-0032-forward-edge-readiness/report.md)
  - Step 25 forward-only edge and cost-stress readiness gate. Status:
  **COLLECTING_FORWARD_EDGE_EVIDENCE**; the initial eligible closed sample is
  zero, no notional tier passes, and no edge or production claim is authorized.
- [`EXP-0033-forward-strategy-metadata`](EXP-0033-forward-strategy-metadata/report.md)
  - append-only forward capture of playbook, Daily value-location, source-FVG
  body, and H1 relative-volume labels. Status:
  **COLLECTING_FORWARD_STRATEGY_METADATA**; labels have no decision or
  promotion authority and recovered observations remain separate.
- [`EXP-0034-forward-stratified-attribution`](EXP-0034-forward-stratified-attribution/report.md)
  - playbook-specific, single-label forward attribution with frozen sample,
  symbol-diversity and chronological-half gates. Status:
  **COLLECTING_FORWARD_STRATIFIED_EVIDENCE**; comparative deltas remain hidden
  and neither feature nomination nor promotion is authorized.
- [`EXP-0035-research-trial-ledger`](EXP-0035-research-trial-ledger/report.md)
  - complete experiment classification and selection-risk accounting. Status:
  **SELECTION_RISK_ACCOUNTING_READY_PBO_DEFERRED**; 46 observed candidate
  configurations, 8 observed descriptive questions, and 6 planned forward
  questions are retained without treating them as independent tests.
