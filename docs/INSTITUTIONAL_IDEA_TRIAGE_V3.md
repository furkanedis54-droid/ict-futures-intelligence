# Institutional Idea Triage V3

Status: **BACKLOG GOVERNANCE ONLY - NO STRATEGY OR RUNTIME AUTHORITY**

Reviewed: **2026-10-01**

## Decision principle

The submitted ideas contain useful research questions, but several claims use
unsupported certainty such as `90%`, `+15-20%`, zero slippage, or impossible
ruin. Those claims are discarded. An idea is retained only when it answers a
new causal question, can be observed point in time, has a bounded falsification
test, and does not duplicate an existing information family.

No item in this document changes the frozen HTF baseline, derivative-crowding
V1, portfolio limits, execution route, collector universe, paper orders, or
real-order authority.

## Already controlled - do not create duplicate projects

| Submitted concern | Existing control / disposition |
|---|---|
| Funding carry drag | Exact timestamped funding belongs to holding-path PnL and 1x/2x/3x cost stress; pre-entry geometry correctly excludes unknowable future funding. |
| Silent gaps and synthetic spikes | Sidecar continuity, unresolved-gap events, quality states, current-health attestations, and fail-closed missingness prohibit zero-fill or forward-fill fabrication. |
| Closed-bar lookahead | `event_at`/`available_at`, closed-window publication, HTF close rules, boundary tests, and future-suffix prefix tests are constitutional requirements. |
| Survivorship/delisting | The frozen point-in-time cohort retains ineligible/delisted symbols with reason attribution and no retrospective replacement. |
| Execution latency, partial fills, cancel/replace, toxic fills, flash liquidity loss | Already assigned to MI-05/MI-15, EXEC-01/02, MICRO-01/02, and demo reconciliation. Price touch is never assumed to be a fill. |
| Correlated altcoin/BTC exposure | Candidate clusters are now descriptive; PORT-01/MI-06/MI-11 own later measured-beta and concurrency ablations. |
| Rate limits and reconnect storms | OPS-03 owns shared budgets, bounded queues/backoff, 429/418 handling, and reconnect deduplication. WebSockets do not reduce all request weight to zero. |
| Capacity as capital grows | The 56-bucket fillability rotation supplies symbol/capacity evidence; scaling cannot exceed the measured tier. |
| Alpha decay and regime drift | MI-07/MI-14 own diagnostics, minimum-sample warnings, pause review, and no automatic retuning. |
| Drawdown circuit breaker and kill switch | MI-08/MI-15 and the limited-live gate own capital safety. They reduce exposure; they cannot prove or create alpha. |
| CVD absorption, basis carry, adaptive post-only routing | Already triaged in `EXTERNAL_IDEA_TRIAGE_CVD_BASIS_EXECUTION.md`; no iceberg, risk-free carry, maker, or zero-slippage claim is accepted. |

## Accepted additions, in order

### V3-A - data maturity and regime representation review

Priority: **NOW, outcome blind**.

Calendar completion is not evidence sufficiency. Before the write-once
derivative annotation, report:

- exact continuity, gaps, quality states, funding schedules, and point-in-time
  cohort changes;
- candidate-independent BTC/market trend, realized-volatility, liquidity, and
  clock-block coverage;
- whether the collected month represents one narrow regime or several;
- symbol/time concentration and the number of independent market episodes;
- the scope of any conclusion when regime breadth is limited.

Regime labels are descriptive and fixed without reading candidate outcomes.
Insufficient regime diversity does not invite threshold tuning. It limits the
claim and requires later genuine forward evidence in unseen conditions.

### V3-B - sweep dynamics and funding-settlement metadata

Priority: **after current natural gates, before outcome access if data permits**.

Retain as descriptive metadata, not entry gates:

- elapsed time from known-liquidity approach to first raid and from raid to
  reclaim/MSS, normalized by the registered bar clock;
- raid-window quote volume and signed taker-flow concentration when the source
  is complete;
- funding-rate change using interval-normalized, causally available facts;
- time to the next funding settlement and whether a holding path later crosses
  a settlement.

Five-minute bars cannot support millisecond sweep claims. A millisecond study
requires a separate trade/book feed, exchange event time, receive time, clock
quality, and missingness contract. Settlement timing is scheduled context, not
proof of front-running or reversal.

### V3-C - bounded 10-symbol microstructure feasibility pilot

Priority: **parallel design only; collection begins only after a resource and
source contract is approved**.

Bundle the related proposals into one information family rather than stacking
votes:

- spread expansion/recovery;
- L1/L2 depth asymmetry and its change;
- taker-flow/CVD exhaustion or absorption proxy;
- book age, replenishment, cancellation, and short-horizon markout;
- perp/spot basis and, optionally, a second venue's comparable facts;
- raw liquidation share only if source completeness and aggregation semantics
  are reproducible.

The pilot is limited to ten preregistered liquid symbols and observation-only
storage. It measures message load, gaps, timestamp lag, storage growth,
cross-venue semantic comparability, and whether an absorption proxy can be
computed without inventing iceberg identity. It cannot filter V1 candidates or
consume outcome evidence.

### V3-D - adversarial execution and portfolio ablations

Priority: **only after positive base-signal OOS evidence**.

Keep the candidate stream fixed while separately testing:

- signal-to-submit/ack/fill and cancel/replace degradation scenarios;
- partial-fill state, residual quantity, stop coverage, IOC fallback, and
  terminal venue reconciliation;
- normal, 2x/3x, and discontinuous spread/slippage/order-book-vacuum stress;
- measured common-beta exposure, simultaneous-stop shock, and portfolio heat;
- position-capacity tiers derived from observed fillability;
- direct market, static post-only, bounded reprice, and TWAP only when the
  registered execution evidence supports the comparison.

No route promises zero slippage. No portfolio overlay may rescue a strategy
whose standalone executable expectancy is negative.

### V3-E - later external-validity research

Priority: **low, conditional**.

- Binance/Bybit/OKX OI, funding, basis, and trade-flow portability;
- cross-venue OI migration as a descriptive state, not an automatic veto;
- Deribit option IV skew/put-call context only after timestamp, instrument,
  expiry, liquidity, and vendor-history semantics are reproducible;
- smart order routing only after positive edge, meaningful capital capacity,
  demo reconciliation, and counterparty/collateral controls.

These sources cannot be selected because they improve the observed result.

## Deferred or rejected proposals

| Proposal | Decision | Reason |
|---|---|---|
| `Z(FR) * Z(OI) * taker ratio` squeeze index | Reject as submitted | Multiplies dependent families, is unstable around zero/sign changes, hides missingness, and creates an opaque tunable score. Test components and ablations separately. |
| Volatility/expectancy Kelly risk step-up | Defer; no automatic risk increase | Edge is uncalibrated and non-stationary. Fixed small risk is the control; later sizing research may only use bounded de-risking first. |
| Dynamic CVD take-profit | Defer to MI-04 exit ablation | It changes the exit thesis and adds execution cost. It cannot be fitted on the same winners it aims to save. |
| Cross-asset squeeze contagion front-running | Reject for V1 | Entering before the owned sweep changes mechanism identity and can multiply common-beta risk. It would require a separate hypothesis and untouched data. |
| Estimated liquidation heatmap | Reject unless venue-grounded | Third-party estimated liquidation levels are model outputs with unknown leverage/entry assumptions and can create hidden lookahead. |
| Selective L2 capture only after `|Z| >= 2` | Reject as the primary dataset | Triggered capture misses pre-event baseline and creates selection-dependent missingness. A pilot needs continuous minimal coverage over a fixed cohort. |
| L2 wall equals market-maker intent | Reject claim | Displayed size can cancel, spoof, or be consumed. Only fills, replenishment, cancellations, price response, and markout support a bounded proxy. |
| All-WebSocket architecture eliminates limits | Reject claim | Subscriptions, snapshots, recovery, metadata, listen-key/account state, and order APIs retain endpoint/IP/account budgets. |
| Automatic pause at a universal ATR or PF threshold | Reject universal threshold | Regime and decay policies need baseline distributions, minimum samples, persistence, and hysteresis. Safety stops remain separate from alpha filters. |
| Smooth daily profit, guaranteed non-loss, zero slippage, impossible ruin | Reject | These are not defensible properties of a trading system. |

## Complexity and ablation budget

1. V1 remains unchanged while natural data accumulate.
2. New measurements begin as observation-only metadata.
3. One information family is tested at a time on the identical candidate set.
4. A family must improve net expectancy or tail/implementation risk after
   costs without unacceptable frequency, drought, concentration, or complexity
   damage.
5. Failed additions are retired and remain visible in the trial ledger.
6. No same-sample subgroup rescue, feature union, or threshold grid is allowed.
7. At most one outcome-bearing challenger per strategy family remains active.

## Next exact action

Freeze the outcome-blind derivative data-maturity review before annotation.
The review must distinguish `calendar warm-up complete`, `data integrity
complete`, `candidate supply adequate`, and `regime external validity adequate`.
None substitutes for another, and none grants outcome or order authority.
