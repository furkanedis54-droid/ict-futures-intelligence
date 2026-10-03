# Professional Scalper - Phase 4 Implementation Record

Date: 2026-10-02  
Source: `tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine`  
Authority: standalone research indicator only.

## Implementation notes

- Pine v6 indicator, not strategy.
- Implements only Trend Pullback Continuation and Compression Breakout Retest.
- Uses confirmed-close 5m decisions and previous-closed 15m/1H publication.
- Plans freeze analytical entry, structural stop, causal target, net R:R,
  modifiers, quality and deterministic ID.
- The optional hypothetical outcome tracker was omitted from v0.1 to protect
  core signal correctness.
- Two specification ambiguities were closed fail-safe: B-long is permitted only
  in UP/RANGE and B-short in DOWN/RANGE; a source bar satisfying both pivot-high
  and pivot-low is ignored as structurally ambiguous.

## Traceability

| Phase 3 requirement | Pine section |
|---|---|
| Defaults and parameters | A/B |
| TR, ATR normalization, DE, displacement | C and I/J |
| Exact transaction costs | D |
| Confirmed 15m/1H publication | E |
| Pivots, active levels, BOS | F/G |
| Directional state/hysteresis | H |
| Volatility and SHOCK | I/J |
| Prior-bar micro anchors | I/J |
| Nearest active target | `f_nearestTarget` |
| Setup A lifecycle | L block |
| Setup B lifecycle | M block |
| Three modifiers and VALID/STRONG | N/O |
| Same-target concurrency | P |
| Immutable plan snapshot | Q |
| Exact alert-event booleans | R |
| Bounded drawings/dashboard/debug | S/T |

## Repaint audit

- Both HTFs use `[1]` inside `request.security` with `lookahead_on`.
- A publication is processed once by its source `time_close` change.
- Pivots are actionable only on their later availability publication.
- BOS references only previously active pivots; new pivots are inserted after
  the same source bar's BOS scan.
- Micro anchors use `high[1]`/`low[1]`; the break bar cannot enter its anchor.
- Every decision is under supported-5m plus `barstate.isconfirmed`.
- Targets are selected from active arrays and frozen. Later HTF state cannot
  mutate an issued plan.
- Drawing deletion changes no analytical state.

## State-machine audit

- A and B have independent IDLE/WATCH/ARMED/PLAN/TERMINAL state.
- PLAN and TERMINAL remain observable for one bar, then reset.
- TTL admits differences 1..6 and expires when difference is greater than 6.
- A remembers a pullback touch even when reclaim occurs on a later bar.
- A resumption anchor is maintained incrementally, avoiding future/dynamic
  lookback.
- B freezes its 12-bar range before any later breakout and never expands it.
- Target touch, target deactivation, regime loss, SHOCK/EXTREME, failure and
  expiry have explicit terminal paths.
- Same-direction/same-target candidates retain higher net R:R; exact ties use
  lexical precedence (`COMPRESSION...` before `TREND...`).

## Transaction-cost audit

Defaults give `c_e=c_x=0.0010`.

Long example, E=100, S=99, T=103:

- gross risk 1; gross reward 3
- target cost `100*.001 + 103*.001 = .203`
- stop cost `100*.001 + 99*.001 = .199`
- net reward 2.797; net risk 1.199; net R:R 2.3328

Short example, E=100, S=101, T=97:

- gross risk 1; gross reward 3
- target cost `.100 + .097 = .197`
- stop cost `.100 + .101 = .201`
- net reward 2.803; net risk 1.201; net R:R 2.3339

The code applies percentage-to-decimal conversion once and uses price-notional
costs. It does not claim measured spread or slippage.

## Conceptual prefix tests

Trend Pullback:

1. Before impulse: only closed HTF state, active target and six prior 5m bars
   exist; state IDLE.
2. Impulse close: prior anchor breaks with displacement; ID/origin/target/ATR
   freeze; WATCH. No future pullback is assumed.
3. Later level touch: pullback start/extreme freeze; no signal.
4. Later reclaim: ARMED; resumption anchor is current known high/low.
5. Later close breaks prior pullback anchor: entry/stop and costs are computed;
   if gates pass, plan emits once.
6. Deleting all suffix bars leaves identical ID, entry, stop, target and class.

Compression Breakout:

1. Compressed close freezes a twelve-bar range; WATCH.
2. Only a later qualified close can break the already-frozen boundary; target,
   breakout ATR and zone freeze; ARMED.
3. Later zone intersection freezes/updates the retest extreme.
4. Directional close back beyond boundary computes the immutable plan.
5. Deleting suffix bars cannot change the frozen range, ID or plan.

## Failure scenarios

| Scenario | Expected behavior |
|---|---|
| Clean up/down trend | A may develop only with matching state |
| RANGE + compression | B watches; A cannot create |
| False breakout | Opposite range-boundary close -> FAILED |
| SHOCK | No creation/promotion; active pre-plan setup invalidates |
| Target consumed | MISSED, including creation/breakout candle |
| TTL exceeded | EXPIRED after six eligible later bars |
| Regime transition | Pre-plan setup invalidates |
| Missing volume | Participation 0; eligibility unchanged |
| Insufficient history | UNCERTAIN/no plan |
| Same target A/B | Higher net R:R only; exact-tie lexical rule |
| Non-5m chart | Warning and no actionable logic |

## Known limitations

- TradingView compilation and Bar Replay remain external validation gates.
- The UI inventory exposed no browser tab during implementation, so no compile
  result is claimed.
- Entry is an analytical confirmed-close reference, not executable fill proof.
- No hypothetical outcome tracker in v0.1.
- Dashboard retains the latest plan while bounded drawings retain recent plans.
- HTF publication is deliberately conservative and may add one execution-bar
  observation delay.
- Active structural arrays are data state, not visual objects; they are not
  truncated because doing so could change target selection.
- Simultaneous pivot-high/low source bars fail closed.

## Compilation-risk review

Highest-risk constructs to verify in Pine Editor:

1. Tuple `request.security` expressions containing user functions and offsets.
2. Typed arrays passed to helper functions.
3. Tuple returns for target and cost calculations.
4. User-input loop bound in exact pivot functions.
5. Script-size/token limits.
6. Unicode display strings on the current editor build.

Repository static contract tests pass but cannot prove Pine syntax/runtime.

## TradingView Bar Replay checklist

1. Paste the complete v0.1 file into a new Pine indicator and compile.
2. Confirm a non-5m chart says `UNSUPPORTED TF` and emits no signal.
3. On 5m, enable DEBUG and verify ATR14/56 and prior-bar micro anchors.
4. Stop replay immediately before a 15m close; confirm state does not update
   from the forming bar.
5. Advance until the first later 5m decision; confirm the 15m publication
   updates once, not three times.
6. Repeat for 1H BOS context.
7. Find a confirmed pivot and verify no state/target used it before confirmation.
8. For A, record ID/target at impulse; verify pullback, reclaim and resumption
   states in order and only one label/alert.
9. For B, record RH/RL before breakout; verify they never expand afterward.
10. Trigger target consumption before entry and confirm MISSED/no plan.
11. Trigger a SHOCK/EXTREME bar and confirm no new plan.
12. Let both setup TTLs lapse and confirm expiration after the sixth allowed bar.
13. Cause a directional transition during an active setup and confirm invalidation.
14. Use an instrument with missing volume; eligibility remains, modifier is 0.
15. Record an issued plan's ID, entry, stop, target, class and modifiers; advance
    100 bars and verify all remain identical.
16. Reload chart and compare every historical plan timestamp/level.
17. Replay through a same-target A/B collision and confirm only the survivor
    plots/alerts.
18. Create each of the eight setup-specific actionable alerts and verify each
    fires on the exact matching chart label only.
19. Pan/zoom and verify plan levels remain attached to candles/prices.
20. Confirm old visual cleanup does not change new signals.

Compilation proves syntax only; acceptance requires every relevant replay check.

## Phase 4.6 diagnostic instrumentation

The user confirmed that the audited v0.1 source compiles and runs on BTCUSDT
5m. Phase 4.6 adds observation only; it does not change Phase 3 eligibility,
state transitions, thresholds, setup levels, costs, classification,
concurrency, or alerts.

- A separate DEBUG dashboard exposes 15m structure/state facts plus the full A
  and B eligibility chains, raw DB/VR/ATR values, frozen levels, target status,
  TTLs, last reached net R:R, and deterministic reason codes.
- Terminal records now retain diagnostic subreasons such as `REGIME_LOST`,
  `TARGET_DEACTIVATED`, `BREAKOUT_NOT_FOUND`, `RETEST_NOT_CONFIRMED`,
  `GEOMETRY_INVALID`, and `RR_TOO_LOW` alongside the authoritative terminal
  class.
- The latest 15m transition stores old/new state and source publication time.
  Active confirmed levels, most recently consumed BOS levels, frozen targets,
  and B range boundaries are visible only in DEBUG mode.
- Causal event labels are placed on the actual decision/publication bar and
  retained in a bounded diagnostic queue (default 30). No pivot is backpainted.
- Diagnostic variables are never consumed by authoritative setup, target,
  quality, concurrency, or alert expressions. DEBUG OFF retains the same eight
  actionable event booleans and eleven alert conditions.

The Phase 4.6 source still requires a fresh TradingView compilation and Bar
Replay inspection; repository tests cannot substitute for the Pine compiler.

## Phase 4.7 contract verification

The user confirmed that Phase 4.6 compiles and runs in TradingView. A complete
source audit against the frozen Phase 3 contract found one behavioral contract
defect and one missing frozen-state field:

- Setup A previously initialized its resumption anchor on the reclaim bar. It
  now begins at the first pullback bar and accumulates the maximum high (long)
  or minimum low (short) through every completed pre-trigger pullback bar. The
  trigger remains strictly later than ARMED, so the current decision bar cannot
  enter its own reference anchor.
- Setup B now retains the range-creation `ATRprev` required by the frozen range
  contract. This value is diagnostic/state evidence only; breakout, retest,
  entry, stop, target and cost logic are unchanged.

The two-BOS directional hysteresis, pivot/BOS lifecycle, confirmed HTF
publication, both setup TTLs, target selection, cost formulas, modifiers,
quality, concurrency and actionable alert booleans required no correction.
The latest directional transition now snapshots its triggering BOS direction
and ID, pending ID before/after, DE, swing classes, range count, epoch and 15m
source close for deterministic Replay inspection. Suppressed concurrency
candidates now display their persisted terminal reason instead of the earlier
`PLAN_READY` projection, and qualified-body breakout attempts report
SHOCK/EXTREME blockers accurately. A reserved-looking custom parameter named
`text` was renamed to `eventText` as compiler-safety cleanup.

Static regression coverage is 21 focused Pine-contract tests and 1,099 full
repository tests. These checks do not replace a fresh TradingView compile and
Bar Replay validation of the updated source.

## Phase 4.7B no-Replay historical self-audit

When DEBUG is enabled, ordinary historical chart evaluation now builds an
independent Setup A shadow from the frozen break level and raw OHLC. It derives
pullback start, reclaim, the prior-bar resumption anchor, and expected trigger
without seeding from authoritative pullback/armed/anchor variables. It compares
the shadow and authoritative values at every eligible decision point.

The same downstream audit also verifies pending BOS identity/order, transition
evidence, and unique 15m/1H source-close publication. A top-left table reports
cumulative checks/failures plus the latest completed Setup A record. All audit
variables occur after actionable booleans and alerts and have no decision
authority. Focused coverage is 25 tests and the full suite is 1,103 passing.
TradingView compilation and a normal loaded-history run remain external gates.

## Phase 5 research evidence collection

Phase 5 adds no trading authority. It observes the already concurrency-resolved
`aSelected`/`bSelected` events after all eleven alert declarations and records
one immutable research snapshot per unique plan ID. Active records retain all
frozen plan fields and a fingerprint; completed records are compacted to ID and
terminal outcome while cumulative one-pass statistics preserve their evidence.

Outcome evaluation begins on the bar after issuance. LONG/SHORT target and stop
touches use completed 5m OHLC, a bar touching both is permanently stored as
`AMBIGUOUS`, and untouched plans expire after the configurable research-only
48-bar default horizon. This layer supports multiple simultaneous pending plans
and removes terminal records in reverse order.

The Phase 5 dashboard and Data Window exports report loaded-history-only
funnels, terminal reasons, plan mix, planned Net R:R distribution, strict and
pessimistic outcome rates, expectancy proxies, and invariant counters. These
are not fills, realized PnL, or evidence of profitability. Focused source and
independent semantic fixtures total 45 passing tests; the full repository has
1,123 passing tests. Static Pine verification is clean, but TradingView
compilation and ordinary-chart validation are still required.

## Phase 5.1 compiler-architecture refactor

TradingView reported CE10295 because the Phase 5 build expanded 322 table-cell
calls in the global executable body. The five table renderers were wrapped as
one presentation-only Pine function. Table allocation and invocation remain in
global scope; plots and alert conditions were not moved. The helper receives
the table IDs, reads existing state, and mutates no global scalar.

This reduces the structural main-body estimate from 1,886 executable lines to
1,502 and leaves no `table.cell` call in the estimated main body. The source
diff contains no trading-engine, audit-accounting, ledger, outcome, funnel,
statistics, threshold, plot, or alert changes. Verification is 46 focused and
1,124 full tests passing. A real TradingView compilation is still required to
confirm that CE10295 no longer occurs.

## Phase 5.2 external-element split

The Phase 5.1 renderer produced confirmed Pine error CE10116 because one helper
captured 360 external elements. It is now split into eight presentation-only
renderers: main, diagnostic structure, diagnostic A, diagnostic B, directional
transition, Phase 4.7B audit, Phase 5 summary, and Phase 5 details.

Conservative typed dependency estimates with margin are 54/65/59/86/44/72/
107/90, all below the repository guard of 180 and Pine's hard limit of 254.
All 322 table cells remain outside the main body, while plots, eleven alerts,
accounting, audit and trading logic are unchanged. Verification is 47 focused
and 1,125 full tests passing. TradingView compilation is still required.

## Phase 5.3 zero-plan bottleneck audit

TradingView accepted the Phase 5.2 build, but loaded BTCUSDT 5m history showed
zero plans after a non-empty lifecycle funnel (Setup A: 101 created, 64
pullbacks, 42 armed). Phase 5.3 does not alter this result. It instruments the
remaining path with unique setup-identity stages for A resumption and B retest
confirmation, stop/target/gross geometry, cost-adjusted R:R evaluation/pass,
candidate construction, concurrency selection, authoritative plan issue, and
Phase 5 registration.

The observer also retains one primary terminal reason per identity, six R:R
buckets, geometry failure components, registration parity counters, and the
latest deepest A/B snapshot. A qualified B breakout is observed before target
selection; the separate ARMED event remains post-target and therefore exposes
target attrition without changing it. First-blocking authoritative target
consumption is preserved instead of being overwritten by downstream geometry.

Actual code order remains candidate -> concurrency -> selected event -> frozen
plan and chart/alert -> research registration -> audit -> later reset. No
implementation defect was proven. The four audit executors mutate only their
own arrays and no audit value is read by trading or Phase 5 outcome authority.
There are still two `request.security` calls and eleven alert conditions.

The ninth renderer has a conservative external-element estimate of 97; the
maximum across all renderers remains 107. Global table-cell count remains zero
and the approximate main-body guard is 1,657 <= 1,700. Verification is 59
focused and 1,137 full tests passing. A fresh TradingView compilation and
normal-chart counter return remain required.
