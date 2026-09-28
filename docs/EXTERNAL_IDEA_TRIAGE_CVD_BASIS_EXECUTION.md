# External Idea Triage: CVD Absorption, Basis Carry, and Adaptive Execution

Status: **SAVED RESEARCH PLAN — NO CODE OR RUNTIME AUTHORITY**

Date: 2026-09-29

This note preserves the user's three externally suggested ideas without
changing the current research order. Discovery soak and longitudinal census
continue; `ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL` remains the first active
strategy-research identity; `ICT_CROSS_MARKET_DISLOCATION_RECLAIM` remains the
single queued complementary question.

## 1. CVD absorption and iceberg detection

Decision: **RETAIN, BUT CORRECT AND SPLIT INTO TWO CLAIMS.**

CVD is signed aggressive traded flow, not hidden-liquidity ground truth. The
direction in the submitted example needs correction:

- aggressive selling/CVD falling while price refuses to fall is consistent
  with passive **buyer absorption**;
- aggressive buying/CVD rising while price refuses to rise is consistent with
  passive **seller absorption**.

Neither pattern proves a whale, institution, or iceberg. Genuine iceberg
detection normally requires order-level identity/modification and replenishment
evidence around fills. Aggregated trades plus ordinary L2 depth can support an
`ABSORPTION_PROXY`, but it cannot honestly produce `ICEBERG_CONFIRMED`.

Research placement:

- information family: participation/order-flow microstructure;
- first use: observation-only metadata around the already frozen ICT raid/MSS
  population;
- primary question: does a causal absorption proxy add information after the
  identical price-action and crowding setup is held fixed?;
- required data: synchronized trade side, quote/depth sequence, receive time,
  book age, cancellations/replenishment where observable, and missingness;
- mandatory controls: same ICT events without absorption and a time-shifted
  flow placebo;
- forbidden claim: “signal quality is highest,” “smart money detected,” or
  “iceberg confirmed” before calibrated OOS evidence.

This belongs inside the future 10-symbol spot/perp feasibility pilot defined in
`STRATEGY_SCOUTING_CROSS_MARKET_V1.md`; it does not justify a new strategy or
collector today.

## 2. Spot–perpetual basis carry / funding capture

Decision: **DEFER AS A SEPARATE CAPITAL SLEEVE; REJECT “ZERO RISK” AND “FIXED
CASH FLOW.”**

Long spot plus short an overpriced perpetual can reduce first-order directional
delta and may earn basis convergence/funding. It still carries:

- legging and fill mismatch;
- basis widening and mark/oracle divergence;
- funding sign, interval, cap/floor, and payment changes after entry;
- spot inventory, borrow, transfer, custody, and venue counterparty risk;
- margin/liquidation/ADL risk on the short leg;
- fees, spread, slippage, capital lock-up, and unwind risk;
- symbol delisting, trading-rule, stablecoin, and cross-venue settlement risk.

It is not an ICT entry filter and must not be mixed with directional Shadow
PnL. If researched later it receives an independent ledger, collateral budget,
risk-of-ruin analysis, synchronized two-leg execution model, funding guarantee
semantics, and benchmark versus cash yield after all costs. No leverage, live
orders, or “passive income” claim follows from this plan.

Priority remains low until the directional research and demo reconciliation
gates mature. Academic evidence examines a wide range of funding-arbitrage
outcomes and specifically emphasizes timing, leverage, costs, and venue design;
it does not make the trade risk-free:
<https://doi.org/10.1016/j.bcra.2025.100354>.

## 3. Adaptive post-only / chasing-limit execution

Decision: **RETAIN AS A LATER EXECUTION ABLATION; REJECT “LATENCY ARBITRAGE,”
“MAKER GUARANTEE,” AND “ZERO SLIPPAGE.”**

Repeatedly cancelling and moving a post-only order loses queue priority, raises
cancel/request load, can chase a toxic move, increases missed-fill opportunity
cost, and may finish as a worse active fill. Maker fee treatment is venue/account
specific and a posted order can remain unfilled. A 200 ms threshold is an
unregistered parameter, not a universal fact.

The later bounded execution comparison will keep the strategy candidate fixed:

1. direct market control;
2. static post-only with a frozen timeout and cancel;
3. bounded post-only reprice with a strict maximum attempts/time/price budget;
4. IOC fallback only when its preregistered urgency and depth conditions pass.

Measure total implementation shortfall rather than fee alone: fill ratio,
partial fills, queue time, missed opportunity, adverse markout, spread capture,
cancel/reject rate, request budget, realized fee tier, slippage, and terminal
position reconciliation. The route may only reduce expected total cost; it can
never promise zero slippage.

This stays behind a positive base-signal result, L2/quote capture proof, demo
venue reconciliation, and MI-05/MI-15 adverse-selection tests. It cannot alter
the current Shadow entry decisions.

## Research-order preservation

1. Continue reliable-altcoin soak and 14-day longitudinal evidence.
2. Continue the active derivative-crowding warm-up and frozen research gates.
3. Review `ICT_CROSS_MARKET_DISLOCATION_RECLAIM` data feasibility when its turn
   arrives; absorption proxy may be a preregistered metadata/ablation arm there.
4. Consider basis carry only as a separate future market-neutral sleeve.
5. Consider adaptive execution only after a strategy has positive net evidence
   and demo execution can be reconciled.

No code, experiment identifier, collector, baseline change, paper order, or
real-order authority is created by this document.

Supporting iceberg-methodology reference:
<https://arxiv.org/abs/1909.09495>.
