# External Idea Triage — Derivative Crowding V2

Status: **planned research only; active sequence and frozen V1 unchanged**

Reviewed: **2026-10-01**

## Decision

The proposal identifies useful information families, but it does not authorize
new production filters or a replacement for the frozen derivative-crowding V1.
Several suggestions already exist in stronger causal form. The remaining ideas
are retained as descriptive measurements or separately registered ablations so
that extra filters cannot silently reduce frequency, create double counting,
or rescue a weak result after outcomes are visible.

## Triage

| Proposal | Decision | Research treatment |
|---|---|---|
| Funding/OI `|Z| >= 2` | Reframe | Do not replace V1's past-only funding-tail transition and positive 30-day OI-change percentile. A robust past-only z-score may be reported descriptively after adequate warm-up, with zero-variance, funding-interval, cap/floor, and outlier handling frozen first. It cannot become a gate from the same outcomes. |
| Volume `>= 2.5x SMA(20)` | Reframe | V1 already requires closed 5m quote-notional volume at or above its past-only seven-day 90th percentile between raid and MSS. Record the causal ratio as descriptive metadata only; a fixed 2.5x arm would require a new preregistered challenger and untouched evidence. |
| OI-price divergence | Retain as metadata | Record price/OI change quadrants and availability, but do not infer trapped direction from OI alone. Promotion to an eligibility rule requires one exact causal definition and a separate ablation. |
| BTC 4H/D1 trend veto | Context first | Add causal BTC structure/regime labels to blind and later forward reports. Test incremental net expectancy, drawdown, opportunity loss, drought, and side symmetry before any veto. A severe market-risk circuit breaker remains a safety rule, not an alpha filter. |
| Simultaneous altcoin cluster / beta veto | Retain | Count same-window candidates and common-BTC exposure in blind preflight. Later test portfolio caps on the frozen candidate stream. Begin with measured exposure budgets; do not hard-code one or two positions from intuition alone. Portfolio may veto but never rewrite the strategy population. |
| Net `R >= 1.5` after costs | Already frozen | V1 already requires the causal destination to retain at least 1.5R after the registered 1x fee/slippage model and reports the identical geometry at 2x/3x. Funding is added only when an actual holding interval exists. |
| Sweep stop plus universal 2–3 bps | Partly reject | Keep structural invalidation beyond the owned raid extreme with venue-valid tick rounding. Reject a universal 2–3 bps buffer: it can be smaller than spread, tick noise, or executable cost on altcoins. Spread/cost/volatility are feasibility checks, not arbitrary stop generators. |
| Replace depth study with five-slice TWAP | Reject as shortcut | The 56-bucket study is a 135-symbol admission and capacity audit, not HFT alpha research. The $10k figure is a reference capacity tier, not an intended live order. TWAP cannot invent replenishing liquidity or fix an insufficient book; EXP-0030 remains the evidence gate for a later paper slicing ablation. |
| Persist limited Binance history | Already active | The derivatives sidecar already stores append-only 5m OI, volume, funding, provenance, gaps, recovery state, backups, and continuity from a frozen forward epoch. Missing pre-epoch OI is never synthesized. |
| Migrate now to QuestDB/ClickHouse/Parquet | Defer migration | SQLite is currently measured, backed up, integrity-checked, and within projected storage limits. Add an immutable analytical Parquet export only if replay throughput or retained volume becomes a demonstrated bottleneck; do not add a database migration risk without evidence. |
| Parallel hypothesis pool | Accept with bounded scope | Keep one outcome-bearing challenger per family. Parallel work may create lightweight, outcome-blind candidate cards and data-feasibility audits. Only one frozen candidate consumes OOS/forward evidence; every trial remains visible in the ledger. |

Binance's official derivatives documentation states that the relevant OI
statistics and taker buy/sell history expose only the latest 30 days. This
supports the existing forward sidecar and prohibits a fabricated one-year
derivatives replay. API behavior remains a monitored external dependency:
[Binance derivatives market-data documentation](https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Get-Funding-Info).

## Ordered additions without changing the active sequence

1. **Continue current natural collection.** Do not change V1 thresholds,
   candidate identity, Core-100, Discovery admission, or order authority.
2. **Before blind annotation, freeze descriptive fields only:** robust funding
   z-score, volume/SMA ratio, price/OI quadrant, causal BTC 4H/D1 state, and
   same-window candidate-cluster size. Missing data stays explicit.
3. **Blind preflight reports supply and geometry:** distributions, overlap,
   concentration, cluster counts, BTC-context counts, 1x/2x/3x room, and
   frequency/drought. These fields do not select a favorable subgroup.
4. **Run the existing two falsification controls first:** identical ICT events
   without derivative context, then the frozen time-shift/placebo. Do not add a
   z-score/volume/BTC grid.
5. **Only after adequate OOS edge, register separate ablations:** BTC context
   veto, correlated-exposure cap, and—only if EXP-0030 supports it—paper TWAP.
   Measure net expectancy, drawdown, opportunity cost, fill quality, frequency,
   and interaction safety on identical candidate populations.
6. **Maintain a bounded scouting queue:** candidate cards may proceed in
   parallel through semantics and data feasibility, but no second outcome-
   bearing challenger in the same family and no promotion by win rate alone.

## Explicit non-authority

This triage creates no experiment ID, outcome access, baseline mutation,
strategy veto, risk allocation, symbol admission, TWAP slices, paper order, or
real order. It adds no claim of edge or profitability.

## Implementation checkpoint

The step-2 descriptive contract is now frozen in
`DERIVATIVE_CROWDING_DESCRIPTIVE_CONTEXT_V1.md` and implemented as a pure,
synthetically tested feature module. It remains deliberately disconnected from
candidate annotation, the active strategy, portfolio decisions, runtime, and
orders until the natural data gates close. This completes contract preparation;
it does not complete or accelerate any evidence gate.
