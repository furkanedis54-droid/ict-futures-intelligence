# EXP-0038 — Trader Intraday Playbook Specification Audit

Status: **TRADE_PLAN_SEMANTICS_V1_VALID_BLIND_FEASIBILITY_NEXT**

- Source identity/link available: **Yes - Yusuf Trades**
- Audited public videos: **12 catalogued; 11 caption-supported, 1 visual follow-up pending**
- Research identity: separate ICT-aligned intraday liquidity playbook
- Source-semantic ambiguities retained: **11**
- Causal observation contracts: **6**
- Registered reason codes: **14**
- Session interpretations: **3; one Asia annotation hypothesis and two unselected London candidates**
- BTC 1m data: **89,279 continuous rows; 0 gaps; 0 duplicates**
- Coverage: **2026-07-18T03:33:00Z to 2026-09-18T03:31:00Z**
- Causal 5m aggregation: **FEASIBLE**
- Multi-symbol 1m: **10 symbols; 5,256,000 validated rows**
- Historical quote/depth: **NOT AVAILABLE**
- Entry/risk ablation: **NOT YET AUTHORIZED**
- Forward shadow or production change: **NOT AUTHORIZED**

The channel audit confirms the broad sequence of higher-timeframe structure,
liquidity, supply/demand or imbalance location, and lower-timeframe reaction.
It also reveals material conflicts: 1m is used in older examples but discouraged
in the dedicated entry lesson; trend alignment is emphasized but countertrend
examples exist; risk varies from 0.5%-0.75% guidance to a 1% walkthrough. Those
source ambiguities remain visible even where project-owned causal research
definitions have now been frozen; they are not presented as an exact replica.

The demonstrations are primarily FX, gold, and index examples. Their reported
results are not evidence for crypto perpetuals. `source_audit.json` therefore
preserves claims, conflicts, and research treatment without silently choosing
the historically best-looking interpretation.

`definitions_v1.json` now freezes the vocabulary, required timestamps,
provenance, quality fields, reason codes, candidate interpretations, and
fail-closed research gates. The validator proves that London calendar windows
change UTC offset across DST and that no active strategy variant or outcome
replay can be enabled while the ten identity-defining fields remain unresolved.
This is a definitions artifact, not a signal implementation.

The first BTC-only blind annotation now covers 61 complete project-hypothesis
Asia ranges and 62 complete ranges for each London interpretation. Fifty-seven
Asia dates raided at least one side before 17:00 London: 22 high-only, 21
low-only, 14 dual-raid, and 4 no-raid. First raids closed back inside the range
on 12 of 36 high raids and 13 of 35 low raids. These are event-density facts,
not setup success or edge measurements.

Both London interpretations remain unselected. The open-hour interpretation
had an Asia raid available by range close on 18 dates and the literal Turkey
11:00-12:00 interpretation on 32 dates. This difference cannot select a clock:
no entry, stop, target, PnL, future return, MFE/MAE, or winner label was computed.

Entry semantics v1 now maps deterministic supply/demand research to the
existing close-confirmed order-block contract and keeps it separate from the
causal three-candle FVG family. A generic discretionary `REACTION` route is
excluded. Wick confirmation requires a non-zero body, rejection wick at least
equal to body, a directional-half close, and overlap with a direction-aligned
location known by the bar open. CHoCH is strictly a close-confirmed MSS over a
strict 2-left/2-right swing; BOS is not relabeled as CHoCH.

The two location families may share provenance but cannot create two confidence
votes. Wick and CHoCH remain independent ablation arms, and a controlled union
is disabled. This authorizes blind fact annotation only—not entry prices, trade
plans, outcomes, sizing, shadow activation, or production changes.

The blind extension found 43 single-sided raid opportunities after excluding
14 dual-raid, 4 no-raid, and 2 incomplete dates. FVG first-touch facts appeared
in 43/43 opportunities and order-block first touches in 41/43. Five-minute wick
and MSS facts each appeared in 37/43, the 15m wick route in 20/43, and the legacy
1m MSS route in 41/43. At least one entry fact appeared in 41/43 (95.35%).

This is an observability result, not a performance result. The funnel is too
saturated for these facts to define a selective setup identity on their own.
No threshold was tightened after seeing this density.

The next blind pass is complete. It labels the first causal touch for each
location family and timeframe by freshness, departure displacement, preceding
liquidity, and DR/IDR relationship. Most locations were at most four hours old:
37/43 for 5m FVG, 36/40 for 15m FVG, 34/40 for 5m order blocks, and 19/26 for
15m order blocks. Freshness is therefore descriptive but not selective in this
sample. Displacement and preceding-liquidity labels split the population more
evenly and remain candidates for a later preregistered single-label analysis.

DR/IDR creation overlap was rare under the London-open interpretation and more
common under the literal Turkey-clock interpretation. Frequency cannot resolve
the source-clock ambiguity, so neither clock was selected. No labels were
combined into a score, no hard gate was applied, and no outcome was accessed.
The 43 BTC opportunities are too small for credible multi-arm outcome claims;
versioned multi-symbol minute data is required before entry-route ablation.

That data dependency is now satisfied. A frozen Binance USD-M 1m cohort covers
BTC, ETH, BNB, SOL, XRP, ADA, DOGE, LINK, AVAX, and LTC over the same half-open
UTC interval from 2025-09-18 03:32 through 2026-09-18 03:32. Each symbol has
525,600 closed bars; all 5,256,000 rows passed exact-window, duplicate, gap,
ordering, OHLC, volume, availability-time, and SHA-256 checks.

The first six symbols are frozen as development assets and DOGE, LINK, AVAX,
and LTC as held-out assets before any outcome access. The CSV files are local
ignored research inputs; the tracked immutable manifest freezes their hashes
and the acquisition script can reconstruct and revalidate them. This step does
not authorize outcomes or route ablation. Next, the existing blind annotation
must be generalized from hard-coded BTC to this cohort and its cross-symbol
funnel density must be measured without PnL.

That blind generalization is complete. The common one-year cohort produced
2,643 single-sided raid opportunities: 1,578 in the six development symbols
and 1,065 in the four held-out symbols. At least one entry fact appeared in
2,509 opportunities (94.93%). Development incidence was 94.55% and held-out
incidence 95.49%, so the earlier saturation diagnosis generalizes beyond BTC.

The 1m legacy MSS route appeared in 2,487 opportunities, 5m MSS in 2,065, 5m
wick rejection in 2,091, and 15m wick rejection in 1,057. FVG touches appeared
in 2,528 opportunities and order-block touches in 2,361. These overlapping
counts are observability facts and must not be added as confidence votes.

Quality labels remained separate. At-most-four-hour freshness covered 2,041 of
2,510 5m FVG first touches and 1,796 of 2,329 5m order-block first touches.
Displacement and preceding-liquidity partitions remained more balanced. DR/IDR
overlap remained a minority and did not select either clock interpretation.
No outcome, trade plan, composite, hard gate, or runtime decision was produced.

That blind trade-plan contract is now frozen. Daily trend uses only confirmed
strict 2-left/2-right Daily swings aggregated from contiguous minute bars. A
low raid requires bullish structure and a high raid requires bearish structure;
mixed or incomplete swing sequences fail closed as `UNRESOLVED`.

Each route's reference entry is the first contiguous 1m open at its registered
confirmation availability time. It is explicitly not a historical fill claim.
The stop is the farther thesis boundary formed by the first-raid extreme and
the touched location edge. Fixed 2R and 3R targets remain parallel, unselected
research arms. Opposite-Asia-boundary room is descriptive and cannot gate a
plan. `MISSED` is terminal and forbids chasing; data absence, invalidation, and
expiry take fail-closed precedence.

The ten-symbol outcome-blind trade-plan feasibility annotation is now complete
and valid. Of 2,643 single-sided base opportunities, 721 aligned with the
causally confirmed Daily structure and 142 distinct opportunities retained at
least one structurally valid plan. Development contributed 83 and the untouched
outcome held-out group contributed 59. These 142 opportunities occurred at 131
distinct confirmation timestamps; median system interarrival was 24.93 hours
and the longest observed system drought was 434.57 hours.

The report retains 360 valid route/location/timeframe plan variants without
selecting among them. Opposite-Asia room was below 2R for 95 variants, between
2R and 3R for 80, and at least 3R for 185. Historical entries are terminal
`MISSED` facts because annotation occurs after the dataset; they are never
presented as actionable or filled. No PnL, outcome, route/target winner, fill
simulation, sizing, forward-shadow activation, or production authority was
opened. The next mandatory checkpoint is the roadmap-wide risk audit before an
outcome protocol may be preregistered.

A BTC-only definitions prototype is feasible with the current local dataset.
A cost-aware multi-symbol ablation is not yet feasible and must not be inferred
from 1H bars or current forward-only quote/depth snapshots.

## RA-02 minute-data anomaly audit

The preregistered, outcome-blind audit scanned all 5,256,000 frozen 1m rows and
found zero hard integrity failures: no malformed/nonfinite values, invalid OHLC
envelopes, non-positive prices, negative volumes, duplicates, ordering errors,
timestamp gaps, availability mismatches, or hash drift. No raw row was deleted
or rewritten.

The audit retained 83 extreme close jumps, 214 extreme intrabar ranges, 5 open
discontinuities, 73 stale-OHLC runs, and 1 zero-volume observation as suspect
labels. Nineteen extreme timestamps were isolated to a single cohort symbol.
These labels are deliberately diagnostic: they do not prove a venue error and
cannot become strategy gates. Any later promotion evidence materially dependent
on one requires external trade/mark/index, venue-status, depth, or second-venue
corroboration under a preregistered rule. Outcomes and PnL remain unopened; the
next gate is RA-03 experiment-family and interaction freeze.

## RA-03 experiment-family and interaction freeze

The analysis unit is now one distinct single-sided opportunity keyed by symbol,
Asia local date, and raid side. A plan variant is not an independent sample.
Within each route, overlapping FVG/order-block and timeframe plans collapse by
a fixed outcome-independent order. The controlled union selects the earliest
deduplicated route and applies a fixed tie order with 5m close-confirmed CHoCH
first and legacy 1m CHoCH last.

The confirmatory family contains exactly ten cells: four standalone routes plus
one controlled union, each crossed with fixed 2R and 3R exits. Holm step-down
controls the family, UTC calendar weeks define dependence clusters, and seven
calendar days separate chronological folds. Quality, DR/IDR clock, location,
symbol, direction, anomaly, and regime slices remain descriptive only. RA-04
must freeze executable costs and OOS decisions before any outcome is opened.

## RA-04 executable OOS protocol

The final pre-outcome contract is frozen. Development-symbol evidence is read
only in the chronological OOS interval after a seven-day embargo; it may lock
at most one Holm-controlled candidate. The four held-out symbols then confirm
that already locked candidate without reranking or tuning.

The primary metric is mean net R at 2x friction. The replay must also report 1x
and 3x costs, profit factor, max drawdown, effective N, and droughts using
weekly dependence clusters. Entry is an adverse-slippage-adjusted causal 1m
reference open, gap-through stops fill adversely, same-bar stop/target is
stop-first, and historical timestamped funding is mandatory with its true sign.
Suspect anomaly paths are quarantined unless externally corroborated. Passing
can authorize only a separate forward-shadow challenger. No outcome has yet
been computed; funding data versioning and the preregistered replay are next.

The funding dependency is now satisfied without opening a trade outcome. The
ten symbols each have 1,095 timestamped Binance USD-M funding observations
(10,950 total), preserved with their true signed rates and mark prices. Every
file passed duplicate, ordering, finite-value, positive-mark, boundary, gap,
and SHA-256 checks.

The write-once replay implementation is also synthetically validated. It
freezes AR(1)-adjusted effective N, 10,000 UTC-week cluster bootstraps, Holm
adjustment, adverse entry/exit slippage, two-fill commissions, signed funding,
stop-first ambiguity, gap-through stops, strict time exit, and anomaly-path
quarantine. Held-out symbol files are not loaded unless one development-OOS
cell clears every frozen gate. This code and its input manifests must be
committed before the real replay runs.

## Preregistered OOS replay result

The complete pre-outcome package was committed and pushed at
`4be07d466f2de9e35a83384199eae80e8b4a2114` before the write-once replay opened
any real outcome. The resulting report validates against that exact code
revision and every frozen protocol, family, minute-data, funding, anomaly, and
definitions hash.

The terminal decision is `INCONCLUSIVE`. None of the ten development-symbol
chronological-OOS cells cleared every frozen gate, so no candidate was locked
and the four held-out symbols were not loaded or evaluated. Per-cell distinct
opportunity counts ranged from 6 to 19, below the preregistered minimum of 30;
effective sample sizes were also below the required 20. Moreover, every cell's
2x-cost mean and one-sided 95% lower bound were negative, every 2x profit factor
was below one, and every Holm-adjusted p-value was one. The controlled union
had 19 opportunities and mean net R of -1.1188 at 2x cost for the 2R arm and
-1.2357 for the 3R arm. These are development-OOS diagnostics, not a basis for
retrospective tuning.

EXP-0038 therefore creates no forward challenger, baseline change, production
authority, sizing rule, or live-order authority. The held-out cohort remains
unconsumed. Any materially revised London/Asia hypothesis must be registered as
a new challenger with a new untouched chronological block or genuine forward
cohort; it may not change this experiment's route, target, cost, or gate after
seeing these outcomes.
