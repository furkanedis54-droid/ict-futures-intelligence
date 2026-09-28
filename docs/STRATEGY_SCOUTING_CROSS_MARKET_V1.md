# Strategy Scouting: OI/FR, Order Flow, and Cross-Market Dislocation

Status: **RESEARCH QUEUE ONLY — NO EXPERIMENT, RUNTIME, OR ORDER AUTHORITY**

Date: 2026-09-29

## Architectural decision

The active user-nominated research identity remains
`ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL`. The Scalper Tolga/Visivero
material already motivated its funding-tail, OI-buildup, participation,
liquidity-raid, MSS, FVG, structural-stop, and causal-target chain. A second
FR/OI/volume strategy would duplicate the same information family and inflate
research degrees of freedom.

The useful complementary question found in this review is:

> Did an ICT liquidity raid represent broad price discovery, or a temporary
> dislocation concentrated in the leveraged perpetual market?

This becomes a future research candidate named
`ICT_CROSS_MARKET_DISLOCATION_RECLAIM`. It is queued behind the current
derivative-crowding candidate and receives no EXP identifier yet.

## Why this is materially different

Funding and OI describe leverage crowding; perpetual/spot basis and signed
aggressive flow describe where price discovery occurred. Published research
does not justify assuming that spot always leads. Bitcoin studies often find
futures leadership, while fragmented-market work finds both Binance spot and
perpetual markets important. The candidate must measure leadership/dislocation
rather than hard-code “spot is smart money.”

The mechanism is falsifiable: a preconfirmed 4H external-liquidity level is
raided primarily by the perpetual price while spot/index does not accept beyond
the level; the perp premium then closes, contract OI contracts rather than
continues building, and both markets reclaim the level before a closed 5m ICT
MSS and first FVG retrace. If these facts add no information over the identical
ICT raid population, reject the idea.

## Provisional causal chain — not frozen semantics

1. Point-in-time eligible spot/perpetual pair with valid mark, index, tick,
   event-time, receive-time, and quality provenance.
2. A preconfirmed 4H external-liquidity level known before the raid.
3. A bounded perp-versus-spot/index dislocation expressed in comparable basis
   units, never raw ticks or a cross-symbol fixed threshold.
4. Perp OI and taker-flow transition recorded independently. OI contraction is
   exposure removal, not proof of which side is “smart money.”
5. Both markets causally reclaim the raided level; no later repainting.
6. Closed 5m MSS, first owned FVG retrace/rejection, next contiguous reference
   open, structural stop beyond the raid extreme, and an already-known opposing
   1H/4H destination retaining at least 1.5R after frozen costs.

The exact dislocation window, synchronization tolerance, and reclaim ordering
must be frozen outcome-blind, never selected from winning examples.

## Required data audit

The current derivatives sidecar contains perpetual 5m kline/taker volume, OI,
mark, index, basis, and funding, but no synchronized spot trade/book stream.
This candidate therefore cannot be tested from current data and must not be
approximated with candle volume.

A later feasibility pilot may collect only 10 predeclared liquid symbols:

- Binance spot and USD-M perpetual aggregate/native trades;
- spot/perp best bid/ask with sequence and age metadata;
- mark/index/premium and 5m contract OI;
- exchange event time, local receive time, `available_at`, reconnect/gap state,
  and raw provenance;
- point-in-time listings and trading rules.

The pilot first measures clock alignment, missing-not-at-random behavior,
storage/network cost, and sparse-altcoin spot flow. It cannot emit candidates,
labels, returns, alerts, or orders.

## Bounded controls and gates

Only two falsification controls are allowed:

1. the identical ICT raid/MSS/FVG population without cross-market dislocation;
2. a preregistered time-shift of spot/perp alignment with price events fixed.

If feasibility passes, the usual gates remain: causal prefix tests, write-once
blind supply/payoff preflight, chronological cost-aware OOS, isolated forward
shadow, operational quality, 50 closed forward trades, demo reconciliation,
and explicit user review. No union with the active funding/OI candidate is
allowed before each works independently and MI-20 interaction safety passes.

## Supporting safeguards added to the queue

- **OI integrity label:** cross-venue OI disagreement and unit/contract
  reconciliation are quality facts, not directional signals.
- **Funding-clock normalization:** intervals and cap/floor rules can change, so
  every rate stays interval-normalized and schedule-aware; existing semantics
  already enforce this.
- **Flow-toxicity diagnostic:** later paper execution records short-horizon
  post-fill markout, spread expansion, and book depletion. Taker flow may
  explain adverse selection but cannot rescue a strategy without base edge.

## Evidence and limitations

- The existing channel reconstruction remains in
  `DERIVATIVE_CROWDING_STRATEGY_INTAKE.md`. This environment could not refresh
  YouTube’s listing through web or browser access, so no new creator claims are
  invented beyond the recorded public examples.
- Binance exposes funding, OI, basis, taker-volume, mark/index, and trade data
  as separate contracts; several statistical endpoints retain only recent
  history, supporting prospective collection rather than synthetic backfill:
  <https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data>
- *Order Flow and Cryptocurrency Returns* supports order flow only at the
  information-family level, not this setup:
  <https://doi.org/10.1016/j.finmar.2026.101047>
- *Price Discovery in Bitcoin Spot and Futures Markets* emphasizes asynchronous
  high-frequency data and transaction-size effects:
  <https://doi.org/10.1016/j.jimonfin.2025.103415>
- *Reconciling Open Interest with Traded Volume in Perpetual Swaps* motivates
  the OI integrity label: <https://arxiv.org/abs/2310.14973>

These sources support asking the question, not an edge, win-rate, or
profitability claim.

The later external-idea triage in
`EXTERNAL_IDEA_TRIAGE_CVD_BASIS_EXECUTION.md` adds an absorption proxy as a
possible bounded metadata/ablation question, explicitly refuses to call it an
iceberg detector, separates funding/basis carry into an independent future
capital sleeve, and places bounded post-only repricing behind positive edge and
demo reconciliation. None changes this candidate's priority or authority.
