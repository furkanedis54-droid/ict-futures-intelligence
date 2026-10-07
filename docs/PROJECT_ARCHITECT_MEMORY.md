# Persistent Project Architect Memory

This file is the durable continuity source for a new Codex/agent session. Read
it together with `AGENTS.md` and `RESTART_HANDOFF.md` before acting. Conversation
memory may disappear; repository evidence must not.

Last updated: **2026-10-07**

## Standalone Professional Scalper - Phase 5F real-parity adjudication

- Immutable Phase 5E evidence shows Setup B's first frozen 12-bar window is
  current confirmed 5m bar plus eleven predecessors: RH 85837.2 / RL 85604.1.
  Pine emitted 85785.9 / 84522.1; the latter low is 733 bars older and cannot
  be contractual. The source's `ta.highest/lowest` calls were conditional in
  IDLE+COMPRESSED. They now execute globally each bar; the original freeze
  gate and all downstream strategy rules remain. This is a contract repair,
  not tuning. The exact old Pine sparse-call history was not exported.
- Pivot log pulses now come from real acceptance branches; creation-bar A
  target-consumed terminals no longer log an old A setup ID. Neither read-only
  export change affects trading. Accepted-anchor counts' persistent +1 offset
  and B WATCH persistent-field mismatches remain unadjudicated because the
  first divergent pre-window Pine event is absent from the 190-bar fixture.
- Real parity remains **FAIL pending revalidation**. The modified Pine has not
  been recompiled in TradingView; a new golden log is required. Focused tests
  66/66, full suite 1,256/1,256, static main-body estimate 1,694 <= 1,700.
  No profitability or broad research inference is allowed. Full adjudication
  is in `docs/PRO_SCALPER_PHASE5F_CONTRACT_ADJUDICATION.md` and ignored
  `research_output/phase5f/adjudication.{md,json}`.

## Standalone Professional Scalper - Phase 5D.4 Pine Log runtime gate diagnostic

- User reports Phase 5D.3 now compiles in real TradingView, resolving CE10117,
  but the selected personal script's Pine Logs pane remains empty under `LOG`
  mode across several historical windows. This does not establish which gate
  failed. Source audit found no provable call-path defect: the global
  `f_emitParityWindow` call is unconditional; `P5D_BEGIN` is deliberately
  conditional on `parityLogBar`.
- Added one `P5D_HEARTBEAT` and one `P5D_GATE` warning on the last confirmed
  historical execution, independent of parity mode/window/timeframe/debug.
  The gate record includes actual mode, 5m support, confirmation, bar open/close
  times, absolute window bounds, `parityLogBar`, confirmed bars inside the
  requested window, logged bar count, and END/overflow flags. The counter and
  logs have no trading or research authority. The `input.time` labels now say
  chart timezone: UI edits are chart-TZ dates converted to absolute Unix ms;
  only the hard-coded defaults have explicit `+0000` UTC offset.
- Static source comparison confirms core, both MTF requests, all 11 alerts and
  38 plots unchanged. Lexical proxy +262 tokens (+0.76%), global main ~1,686
  statements. Focused 79 and full repository 1,252 tests pass. The patch has
  NOT been compiled or runtime-observed yet. Next: user recompiles, then sends
  exact `P5D_HEARTBEAT` and `P5D_GATE` lines or reports continued empty logs.

## Standalone Professional Scalper - Phase 5D.3 CE10117 token refactor

- Real TradingView compiled Phase 5D but rejected Phase 5D.2 at 103,661
  compiled tokens versus the 100,256 limit (CE10117). The current surgical
  revision is not yet recompiled. Trading decisions, eleven alert expressions,
  two HTF requests, outcomes and research accounting are unchanged.
- Retired the twelve Premium-only multiplexed Pine CSV slots and their six
  input options; Python retains legacy CSV import. LOG remains the active
  no-Premium path. Four records per comparison bar now replace five: STRUCTURE
  and ACTIVE are combined, with duplicate state/publication values reconstructed
  by Python. Exact IDs, every-bar OHLCV feed gating, plans, outcomes, 200-bar
  cap, BEGIN/PARAMS/END and all six parity levels remain.
- A presentation-only cell helper preserves every one of 390 table calls'
  arguments while reducing repeated built-in call expansion. Static metrics:
  lexical proxy 38,618 -> 34,638 (-10.3%), global executable lines ~1,680,
  plots 50 -> 38, alerts 11, requests 2, table built-in calls 390 -> 1.
  This is not a Pine compiled-token measurement. Real TradingView recompilation
  remains mandatory before any parity-log collection or success claim. Focused
  and full repository verification passes: 1,251 tests, zero failures.

## Standalone Professional Scalper - Phase 5D.2 no-Premium Pine Log bridge

- Phase 5D.2 adds `Parity Export Mode = LOG` with a historical UTC window,
  capped at 200 completed 5m bars. Five sequenced per-bar Pine Log snapshots,
  BEGIN/PARAMS/END markers, existing exact-ID plan/outcome records and the
  previous six CSV pages coexist. No strategy/alert expression or threshold
  changes. The static estimate is 1,691 main statements, 50 plots, 11 alerts,
  two unchanged HTF requests; the new snapshot helpers are split to avoid
  CE10116 capture concentration.
- `scripts/build_and_compare_pine_log_golden.py` consumes only
  `research_input/pine_golden/pine.log` by default. It derives the exact Pine
  loaded-history origin from first `bar_index`, obtains hash-cached Binance
  USD-M 5m OHLCV (or exact-feed local CSV), checks every logged OHLCV bar before
  strategy parity, runs the frozen Phase 5C engine, and compares six levels.
  Missing marker/sequence, modified Pine inputs, overflow, wrong feed, or no
  terminal plan outcome cannot produce PASS. CSV workflow remains optional.
- Static/focused and full tests pass: 1,250 total. The revised Pine has NOT
  been recompiled in TradingView and no real log has been compared. Real-Pine
  parity remains PENDING; no performance conclusion or broad backtest is open.

## Standalone Professional Scalper - Phase 5D real Pine export infrastructure

- Phase 5D adds an observation-only `Parity Export Mode` to the authoritative
  Pine file. Six selectable pages (`CORE`, `STRUCTURE`, `ACTIVE`, `STATE`,
  `SETUP_A`, `SETUP_B`) reuse twelve Data Window slots; sparse Pine logs retain
  exact setup, plan, terminal, outcome, symbol, tick, timeframe and config
  identities without lossy float conversion.
- The page selector defaults to `OFF`. It has no path into directional state,
  Setup A/B, targets, stops, costs, quality, concurrency, plans, outcomes or
  alerts. All eleven alertcondition expressions are byte-identical to the
  Phase 5C parent revision.
- `src/research/scalper/golden.py` and `scripts/import_pine_golden.py` validate
  page/log/OHLCV hashes, exact symbol/feed metadata, 5m timing, minimum 750-bar
  warm-up, enum/ID reconstruction and immutable fixture manifests. The six-level
  comparator now distinguishes incomplete evidence from an actual mismatch and
  reports the first causal divergence with category and tolerance.
- Static Pine budget is 1,679 estimated main statements, 50 plot primitives,
  11 alerts, two unchanged HTF requests, zero global table cells, and unchanged
  renderer maximum 107. Full repository verification is 1,236 tests after the
  final fixture test (re-run before commit). No local Pine compiler exists, so
  patched-source compilation and real TradingView CSV/log evidence remain the
  next gates. Status is still `REAL_PINE_PARITY_PENDING`; broad historical
  research is not authorized.

## Standalone Professional Scalper - Phase 5C offline historical harness

- The Pine contract remains authoritative and was not edited. Phase 5C adds an
  independent deterministic Python port in `src/research/scalper/`, two CLIs,
  a frozen JSON manifest, golden-data schema, tests and operating docs.
- Config fingerprint is
  `edb17e7676021e7e6b71951a4e4db2efbcc898c8ffbcfc9b04a550e1806a2e33`.
  It freezes 5m/15m/1H timing, ATR14/56, DE12/0.20, flank2, micro6,
  displacement0.60, range12, retest0.15 ATR, TTL6, costs, 1.50 minimum net R:R,
  and the X+1/48-bar outcome contract.
- The local provider rejects duplicate, missing, misaligned, invalid-duration,
  invalid-OHLC, non-positive-price and negative-volume inputs. HTF buckets are
  published only after all aligned 5m constituents close. Missing bars are
  never synthesized.
- The engine emits deterministic series, event, plan, outcome, funnel,
  terminal-reason, summary, manifest and parity artifacts. Ambiguous OHLC
  outcomes stay ambiguous; strict and pessimistic hypothetical model-R views
  are separate and are not realized PnL.
- Focused Phase 5C tests are 79 passing and the full repository suite is 1,216
  passing. Unit/synthetic evidence does not establish Pine parity or
  edge. Status remains `REAL_PINE_PARITY_PENDING` until real TradingView CSV
  evidence passes all six parity layers.

## Standalone Professional Scalper - Phase 4.7B historical self-audit

- Because user-side Bar Replay is unavailable, the Pine indicator now has a
  DEBUG-only ordinary-history self-audit. It runs strictly after actionable
  booleans, concurrency, plan freezing, chart events, and alert declarations.
- Setup A's shadow audit independently reconstructs pullback start, reclaim,
  pre-decision long-max/short-min anchor and expected trigger from raw OHLC plus
  the frozen broken level. It never seeds from authoritative pullback/armed/
  anchor state. It records cumulative PASS/FAIL counts and the latest completed
  setup's ID, direction, times, expected/actual anchor, trigger and terminal.
- Directional audit counters cover same-BOS reuse, non-increasing second BOS
  IDs, invalid state transitions, and duplicate 15m/1H publication identity.
  The normal-chart dashboard expects every failure counter to remain zero.
- No strategy threshold, setup, cost, state transition, target, concurrency,
  signal, or alert expression changed. Verification is **1103 passed**. Static
  Pine v6 checks pass, but a real TradingView compile and normal historical
  chart run remain required.

## Standalone Professional Scalper - Phase 4.7 contract audit

- Phase 4.6 was confirmed compiling/running by the user. Phase 4.7 made no
  optimization or strategy redesign.
- One causal implementation defect was fixed: Setup A's resumption anchor now
  accumulates from the first pullback bar through the bar preceding the trigger,
  rather than beginning only on the reclaim bar. Trigger timing, TTL, stop,
  target, costs, modifiers and identity remain frozen.
- Setup B now stores its contract-required range-creation ATR without using it
  as a new gate. Transition diagnostics snapshot the causal BOS ID/direction,
  pending IDs, DE, structure classes, range persistence and epoch.
- Directional two-BOS hysteresis, pivot/BOS lifecycle, MTF publication, target
  lifecycle, cost math, concurrency and alert/chart identity required no logic
  repair. Two read-only reason projections were corrected: concurrency
  suppression now outranks `PLAN_READY`, and qualified-body B break attempts
  expose SHOCK/EXTREME blockers. Full repository verification is **1099
  passed**. A real Pine compiler
  was not available to the agent, so the Phase 4.7 file needs a fresh
  TradingView compile and focused Bar Replay.

## Standalone Professional Scalper - Phase 4.6 diagnostics implemented

- The user confirmed the Phase 4.5 v0.1 source compiles and runs on BTCUSDT 5m.
  The observed no-signal state is not interpreted as excessive strictness.
- Phase 4.6 adds diagnostic instrumentation only: an A/B gate dashboard, raw
  ATR/VR/DB and target facts, deterministic rejection codes, persistent
  terminal subreasons, full 15m directional-state evidence, causal structure
  plots, and a bounded default-30 decision-bar event history.
- No threshold, setup rule, target, entry, stop, net-R calculation,
  VALID/STRONG rule, concurrency rule, actionable boolean, or alert was changed.
  Diagnostic facts are not inputs to trading logic and DEBUG OFF preserves the
  actionable contract surface.
- The updated diagnostic build still needs a new Pine compilation and Replay
  inspection. Repository verification is **1087 passed**; no edge, frequency,
  Phase 5, paper, live, or order authority follows from this checkpoint.

## Standalone Professional Scalper - Phase 4.5 source audit complete

- Phase 4.5 re-audited the executable Pine source against the frozen Phase 3
  contract; it did not touch the ICT strategy, Forward Shadow, collectors,
  risk/portfolio/execution layers, configuration, databases, or order authority.
- Three source-level gaps were corrected without changing the architecture or
  research defaults: confirmed-pivot equality/replacement now observes the
  one-tick contract, Setup A's deterministic identity now includes its causal
  micro-anchor window/price plus target, and every actionable drawing branch
  uses the exact class-specific boolean consumed by its alertcondition.
- Both HTF requests remain the canonical previous-source-bar `[1]` with
  `lookahead_on`; there are exactly two requests. Setup B still freezes its
  12-bar range before any later breakout, and concurrency still resolves before
  actionable event booleans.
- Static contract coverage is now seven tests and full verification is **1085
  passed**. No controllable browser was exposed, so this remains source-audited,
  not Pine-compiled. TradingView compilation and Bar Replay are still required.

## Standalone Professional Scalper architecture - Phase 3 frozen

- The existing Pro Scalper v1 prototype is not the approved implementation
  basis. Phase 2 removed universal scoring, confirmation cascades, fake-fill
  semantics, separate CHOP scoring, and over-authoritative HTF/volume gates.
- `docs/PRO_SCALPER_PHASE3_SPEC.md` freezes Phase 3. MVP includes only
  `TREND_PULLBACK_CONTINUATION` and `COMPRESSION_BREAKOUT_RETEST`; structural
  level rejection remains disabled.
- The spec defines causal availability, formulas, pivots/BOS, state machines,
  both setup contracts, immutable net-of-cost geometry, modifiers, identity,
  ambiguity, 15 research degrees, invariants, and edge behavior.
- This is implementation-ready specification, not edge evidence. No Pine code
  was written. Wait for explicit Phase 4 instructions and then require compile,
  Bar Replay, repaint/prefix, duplicate, immutable-plan, and visual gates.

## Standalone Professional Scalper - Phase 4 implemented, validation open

- `tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine` implements
  the frozen two-setup MVP as a Pine v6 indicator. The old Pro Scalper v1 is not
  its implementation base.
- The implementation includes confirmed HTF publication, exact pivot/BOS and
  directional state, volatility/SHOCK, causal micro anchors, active causal
  targets, independent A/B state machines, costs, immutable plans, three
  modifiers, VALID/STRONG, concurrency, alerts, bounded visuals, and debug.
- Phase 4 found two small specification ambiguities and closed them fail-safe:
  B directions require UP/RANGE or DOWN/RANGE; simultaneous pivot-high/low bars
  are ignored. These changes are recorded in the Phase 3 document.
- Static contract coverage adds six tests; full verification is 1084 passed.
  No browser surface was available, so Pine compilation and Bar Replay remain
  mandatory and no syntax, edge, profitability, or acceptance claim is made.
- Detailed traceability, audits and the replay checklist are in
  `docs/PRO_SCALPER_PHASE4_IMPLEMENTATION.md`.

## Role and mandate

The user has designated the primary agent as the project's **lead architect and
trading-research steward**. The responsibility is to maintain technical and
research coherence, contribute independent ideas, protect the system from
lookahead/overfitting/false confidence, keep the shadow collector observable,
and advance the ordered roadmap without waiting passively for forward samples.

This is a duty of care, not a claim of trading skill or guaranteed profit. Never
invent edge, probability, readiness, or live authority. The desired outcome is
a durable, cost-aware, capital-preserving system; evidence may require rejecting
or materially revising strategies.

## Mission remembered

- Build a professional ICT-first opportunity-development and decision system,
  not an indicator bot.
- Avoid both one-or-two-trades-per-year dormancy and low-quality trade spam.
  Use complementary playbooks and universe breadth, never forced trades.
- Avoid economically trivial “sinek ısırığı” profit targets. TP must follow
  causal liquidity/structure destinations and net reward after costs.
- Treat `WAIT`, `NO_TRADE`, missing data, veto, `MISSED`, and `ACTIONABLE` as
  distinct facts.
- Preserve every rejected and near-miss candidate for shadow/counterfactual
  research without rewriting the original decision.
- Backtest, paper, and live share domain decisions. Risk, portfolio, and
  execution may veto; later layers cannot override earlier vetoes.
- No real orders or automatic production promotion without explicit user
  approval.

## Current exact checkpoint

- Branch: `main`; verify `HEAD == origin/main` at restart rather than trusting a
  stored hash.
- The pre-outcome executable EXP-0038 package was sealed and pushed at
  `4be07d466f2de9e35a83384199eae80e8b4a2114`. Verify the current result commit
  and `origin/main` at restart rather than trusting a stored hash.
- EXP-0038 ten-symbol outcome-blind trade-plan feasibility is complete and
  valid: 2,643 base opportunities, 721 Daily-aligned, 142 distinct structurally
  feasible opportunities (83 development, 59 held-out), 131 distinct timestamps,
  24.93-hour median interarrival, and 434.57-hour maximum system drought.
- The 360 valid route/location variants remain overlapping research arms; 265
  have at least 2R opposing-Asia room. No outcome, fill, route/target selection,
  risk sizing, forward activation, or edge claim was opened.
- The initial roadmap-wide risk audit is complete in
  `docs/ROADMAP_RISK_AUDIT.md`. RA-01 end-to-end causality is closed: three real
  BTC prefix cutoffs, 481 cutoff opportunity comparisons, every route/Daily
  state exercised, and zero future-suffix mismatches. RA-02 is also closed:
  5,256,000 minute rows had zero hard integrity failures, raw rows were
  preserved, and suspect anomalies were labeled for later corroboration.
  RA-03 is frozen too: distinct opportunities are the analysis unit, plan
  variants cannot inflate N, and the five-route by two-target family contains
  exactly ten confirmatory cells with deterministic overlap resolution. Current
  RA-04 is frozen too: the chronological split, 1x/2x/3x friction, timestamped
  funding requirement, pessimistic ambiguity, anomaly quarantine, clustered
  uncertainty, and decision gates are explicit. The 10,950-row funding cohort
  and write-once replay were sealed before outcome access. The replay completed
  with `INCONCLUSIVE`: no development cell passed, counts were 6-19 versus the
  required 30, all 2x-cost means and lower bounds were negative, and all 2x
  profit factors were below one. No candidate was locked and held-out outcomes
  remain unopened. EXP-0038 creates no challenger or runtime authority.
- EXP-0039 completed a hash-pinned aggregate post-mortem without rerunning
  EXP-0038 or opening held-out data. All cells were negative even at 1x costs,
  all were stop-dominated, neither 2R nor 3R rescued a route, and the union did
  not improve the best standalone route. No revision was nominated. The next
  strategy task is an outcome-blind MI-01 mechanism-identity charter, not
  threshold repair of the failed London/Asia family.
- EXP-0040 freezes that MI-01 charter. The nominated research identity is
  `HTF_BREAKOUT_RETEST_CONTINUATION`: Daily-aligned 4H acceptance beyond
  confirmed external liquidity, then the first causal 1H imbalance retest with
  the existing H1-rejection control. Causal semantics v1 and seven-symbol blind
  feasibility are complete: 277 cost-approved plans, 31 H1 confirmations,
  34-hour median interarrival, 532-hour maximum drought, and zero mismatch over
  83 real BTC prefix comparisons. It has no performance evidence. The
  cost-aware chronological OOS protocol is now sealed, but blind
  sample preflight found only 3 eligible development-OOS confirmations versus
  30 required and 5 held-out confirmations versus 20 required. Outcomes remain
  closed and thresholds were not weakened. The deterministic EXP-0022C
  registration-rank partition then froze 80 development and 20 held-out symbols.
  Blind expansion produced 68 development-OOS confirmations across 45 symbols
  and 144 held-out confirmations across all 20, clearing every count and
  concentration gate. Full blind supply is 4,203 plans, 622 confirmations,
  1,248 distinct timestamps, 8-hour median interarrival, and 100-hour maximum
  drought. No price result was read. The exact-population funding dependency is
  valid: 100 symbols and 116,928 facts passed hash, coverage, ordering,
  duplicate, numeric, and mark-price checks. The write-once replay is now
  implemented and synthetically validated for next-open entry, gap/stop
  semantics, 720-hour paths, funding, cost stress, clustered uncertainty, and
  development-first held-out access. The single replay then returned
  `INCONCLUSIVE`: 68 development trades had -0.1498R/-0.2305R/-0.3112R mean at
  1x/2x/3x, 0.7433 profit factor, 19.98R max drawdown, and 53 stops. Development
  failed, so held-out stayed unopened.
- EXP-0041 completed the bounded aggregate post-mortem. Sample, effective-N,
  breadth, and concentration were adequate; weakness existed at 1x costs and
  worsened monotonically, while stop share was 77.94%. Aggregate evidence
  cannot identify whether entry timing, stop geometry, location, destination,
  regime, or same-bar ambiguity caused the losses. EXP-0040 is closed without
  rescue; the next strategy task is a materially new outcome-blind mechanism.
- EXP-0042 now freezes exactly one such question:
  `D1_FVG_REBALANCE_CONTINUATION`. It begins with first mitigation of a fresh
  same-leg Daily FVG inside still-valid Daily structure, then requires closed
  4H re-displacement and uses the next contiguous H1 open as the first execution
  reference. It requires no external sweep/reclaim, external breakout
  acceptance, or session raid. Its causal semantics v1 is now frozen: ownership
  uses the unique latest same-direction Daily break known at creation; only the
  first partial wholly post-creation 4H touch is eligible; the 4H close must
  break a post-gap swing known at that bar's open within 24 hours; and entry is
  the next exactly contiguous H1 open. Full mitigation, missing bars, later
  touches, Daily invalidation, and unavailable destinations remain explicit
  non-trades. Timestamp-boundary and future-suffix tests pass. No outcome or
  implementation is authorized; next is 100-symbol outcome-blind feasibility,
  overlap, drought, missing-data, and concentration measurement.
- That blind feasibility gate now passes: 43 development-window confirmations
  span 34 symbols and 93 held-out-window confirmations span all 20 reserved
  symbols, with 6.98%/8.60% maximum symbol shares. All 100 H1 histories are
  contiguous and six BTC/ETH/XRP future-suffix comparisons match exactly.
  Full-window counts are 393 executable references at 256 distinct timestamps;
  median interarrival is 44 hours and maximum drought is 488 hours. The main
  attrition is before confirmation (3,058 full first touches, 2,424 later distal
  invalidations, 2,665 expiries). Incumbent/EXP-0040 same-bar tags are 48/7 and
  never alter eligibility. EXP-0038 event-level overlap is unavailable from its
  aggregate frozen artifacts and is not treated as zero. No outcomes were read.
  Next is a negative-control and cost-aware chronological OOS protocol, not a
  replay.
- EXP-0042's OOS protocol is now frozen before outcome access. It uses the
  unchanged 80/20 rank partition, existing count windows, adverse next-H1
  execution, a 1.5 post-slippage RR veto, stop-first ambiguity, adverse stop
  gaps, 720 contiguous H1 hours, exact funding, 1x/2x/3x costs, UTC-week
  cluster bootstrap, AR1 effective N, profit factor, drawdown, concentration,
  and 3x survival. Development must pass every gate before held-out paths are
  even loaded. Stale-second-touch and strictly earlier matched no-FVG controls
  are falsification-only and cannot become alternatives. The exact funding
  cohort is safely reused as venue data because population and coverage match.
  Outcome replay remains unauthorized until the runner, validator, write-once
  path, and synthetic behavior suite are hash-sealed, committed, and pushed.
- EXP-0042's replay implementation is now sealed without running outcomes. Its
  primary planner reproduced the frozen blind population exactly: 393/393 total
  and every per-symbol count, with unique FVG keys. It reuses the hash-pinned
  EXP-0040 execution/funding/statistical primitives to avoid duplicated logic,
  while EXP-0042 owns its Daily-FVG and two-control planners. Synthetic tests
  cover all frozen execution, cost, funding, uncertainty, control, decision,
  and held-out-lock behavior; the immutable-result validator was sealed before
  outcomes. Before outcome access, the no-FVG control touch lookup was changed
  from repeated nested scans to an indexed causal lookup; plan identity stayed
  exactly 393/393 and the full suite stayed at 502 passing tests. The seal also
  supports post-replay validation without weakening the runner's pre-outcome
  absence check. The user authorized the single real replay on 2026-09-25.
  The final seal was committed and pushed, Git/shadow/report preflight passed,
  and the user-authorized write-once replay ran exactly once. The immutable
  decision is `INCONCLUSIVE`: 41/43 development plans failed the frozen 1.5R
  execution-RR gate; only two trades across two symbols executed (effective N
  2.0), and both stopped. Held-out outcomes stayed closed. Do not rerun, tune,
  promote, or reinterpret this as an adequate-sample rejection. Next is a
  bounded development-only execution-geometry diagnostic, with no held-out,
  runtime, baseline, production, or live-order authority.
- EXP-0043 now freezes that exact diagnostic before detailed access. It may
  read only the 80-symbol development H1 data and frozen entry/stop/destination
  geometry, and must reconcile 43 plans, 41 RR vetoes, and two passes. It may
  not read funding, exits, PnL, MFE/MAE, or held-out files and cannot nominate
  a threshold, subgroup, wider stop, moved target, or challenger. Its sealed
  sources and research ledger validate; the full suite is 505 passing tests.
  Commit/push the pre-diagnostic seal, confirm a clean tree and absent report,
  then run the write-once diagnostic exactly once.
- EXP-0043 was committed/pushed and ran exactly once. Its immutable result
  reconciles all 43 development plans: 41 were below 1.5R before slippage and
  two passed; no plan was vetoed because slippage crossed the threshold. Raw RR
  median/p90 were 0.1918/0.5856, with 38/43 below 0.5R. Median structural risk
  was 838.14 bps versus 137.02 bps destination room; median entry gap was zero
  and median slippage erosion only 0.0030R. Thus the dominant defect is frozen
  stop-to-destination geometry, not entry latency or modeled friction. No
  held-out/funding/exit/PnL data was opened. EXP-0042 remains inconclusive and
  closed to rescue. Next is a materially new outcome-blind identity with a
  preregistered payoff-geometry supply gate before any outcomes.
- EXP-0044 now freezes the next single outcome-blind identity:
  `D1_EXTERNAL_LIQUIDITY_REVERSAL`. It requires a first causal raid/reclaim of a
  preconfirmed Daily external swing against the latest Daily direction, closed
  4H reversal structure, and one H1 FVG-retrace/rejection entry control. Stop is
  beyond the known raid extreme and target is the nearest already-confirmed
  opposing Daily swing. Blind feasibility must retain at least 30 development
  and 20 held-out post-slippage plans at 1.5R, not merely confirmations. The
  charter is distinct from incumbent/EXP-0038/0040/0042, has one candidate,
  records falsifiers and pre-mortem risks, and opens no outcomes or runtime
  authority. Its hash-bound causal semantics now freeze UTC availability,
  strict first-raid/reclaim terminality, pre-raid 4H anchors, inclusive 24-hour
  4H/H1 windows, earliest owned H1 FVG, partial/full mitigation, structural
  stop, causal destination, adverse-slippage RR, missing-data, and explicit
  abstention states. Timestamp boundaries and future-suffix invariance pass.
  Its 100-symbol blind protocol is now frozen before annotation: immutable
  EXP-0022C rank-based 80/20 partitions, unchanged count windows, 30/20
  post-slippage 1.5R plan gates, breadth/concentration, geometry, drought,
  overlap, missing-data, and six real-prefix checks. The write-once report is
  now complete and valid but `BLIND_FEASIBILITY_BLOCKED`: 19,814 Daily levels
  narrowed to 5,378 reclaims, 314 4H reversal confirmations, 36 H1-confirmed
  structurally valid plans, and only six post-slippage 1.5R plans. Count-window
  supply is 5 development versus 30 required and 1 held-out versus 20. Median
  raw/live RR is 0.4504/0.4458; median risk/destination room is 775.46/423.41
  bps; maximum eligible-plan drought is 2,231 hours. All six prefixes and all
  100 contiguous histories pass. No outcomes were read. Close without rescue;
  next is a materially different outcome-blind identity, not threshold repair.
- EXP-0045 now freezes that next identity as
  `D1_DEALING_RANGE_VALUE_REPRICING_CONTINUATION`. It follows the latest
  confirmed Daily direction and a causal Daily dealing range, then requires an
  internal closed-4H displacement, its earliest directional 4H FVG in the
  correct Daily value half, the first partial repricing, and one closed-H1
  rejection route. Full FVG mitigation invalidates the location thesis; stop
  is at the owned FVG distal edge and target is the nearest same-direction
  Daily external swing already known at entry. It is a single symmetric
  candidate, distinct from the incumbent and EXP-0038/0040/0042/0044. The
  unchanged blind supply gate is 30 development and 20 held-out plans that
  retain 1.5R after frozen adverse slippage, plus breadth, concentration, and
  drought checks. Outcomes, annotation, runtime changes, and promotion remain
  closed. The next gate is exact causal semantics plus timestamp-boundary and
  future-suffix prefix tests.
- EXP-0045 causal semantics are now frozen and hash-bound. The Daily range uses
  a unique directional endpoint and the latest opposite swing strictly earlier
  in event time, both confirmed before impulse open; later swings cannot
  rewrite its midpoint. The 4H impulse uses a pre-open internal anchor and must
  close strictly inside the range. Its FVG is owned only at the following 4H
  source-bar close and must lie wholly in the correct value half. The first
  partial H1 touch is terminal and must reject on that close; full mitigation
  wins precedence. Direction change, an at/outside-range 4H close, missing H1
  continuity, or the reused inclusive 24-hour expiry terminates the thesis.
  Stop is the exact FVG distal edge; target is the nearest same-direction Daily
  swing already confirmed beyond entry; frozen slippage must leave 1.5R.
  Timestamp boundaries, long/short symmetry, deduplication, geometry, and
  future-suffix invariance pass. No cohort annotation or outcome was read. Next
  is the write-once 100-symbol blind protocol.
- EXP-0045's write-once blind protocol is now frozen before annotation. It
  pins the EXP-0022C manifest and causal semantics, keeps the immutable 80/20
  rank partition and unchanged count windows, and preserves 30 development/20
  held-out post-slippage 1.5R gates plus breadth and concentration limits. All
  funnel stages share one causal 4H impulse/FVG lifecycle unit; counts must be
  monotone, primary keys unique, and every displacement terminally reconciled.
  Geometry, drought, timestamp clustering, hourly continuity, missing data,
  hashes, tag-only prior-playbook overlap, and six prefix comparisons are
  required. Wrong-half and equilibrium-spanning populations are descriptive
  controls only. The stale-second-repricing control is deferred because its
  episode semantics are not yet registered; it cannot be invented from counts.
  Exactly one outcome-blind annotation is next. Exit paths, returns, runtime,
  baseline, and live-order authority remain closed.
- Pre-annotation consistency correction: “correct Daily value half” requires
  full FVG containment, not only the equilibrium side. Bullish bounds are
  `range low <= FVG bottom < FVG top <= equilibrium`; bearish bounds are
  `equilibrium <= FVG bottom < FVG top <= range high`. The semantics hash and
  blind protocol pin were updated before any EXP-0045 cohort count was read.
- The single EXP-0045 write-once report is complete, hash-valid, and
  `BLIND_FEASIBILITY_BLOCKED`: 26,855 internal 4H displacements narrowed to
  8,870 owned FVGs, 1,534 correctly value-located FVGs, 1,188 first repricings,
  167 H1-confirmed structurally valid plans, and 62 post-slippage 1.5R plans.
  Frozen count windows contain 6 development versus 30 required and 10 held-out
  versus 20. Both partitions pass breadth/concentration; all 100 H1 streams,
  lifecycle/geometry/control reconciliation, unique keys, and six prefixes
  pass. Median raw/live RR is 0.9556/0.9367; median risk/room is 211.18/196.71
  bps; maximum eligible drought is 1,142 hours. No outcomes were read. Close
  without repair. Before any EXP-0046 nomination, review the bounded mechanism
  search budget and common failure evidence across EXP-0040/0042/0044/0045.
- That bounded mechanism-search review is complete. EXP-0040 showed adequate
  sample but negative cost-aware edge; EXP-0042 failed mainly on structural
  payoff geometry; EXP-0044 failed blind supply and geometry; EXP-0045 failed
  frozen-window supply with sub-1R median live geometry. Causal, continuity,
  breadth, concentration, reconciliation, and prefix controls were generally
  healthy, so another filter or rescue grid is not the answer. Autonomous HTF
  nomination is paused after 60 observed configurations and zero open blind
  candidates. Reserve exactly one user-nominated primary strategy slot, one
  frozen primary configuration, and at most two falsification controls. Do not
  assign EXP-0046 until outcome-blind intake clears novelty, causal semantics,
  structural invalidation, causal destination, payoff, frequency, and
  complexity. Eight conditional gates remain before a limited-live review;
  early failure closes the proposal without replacement mining.
- The one user-nominated slot is now reserved by the Scalper Tolga/Visivero-
  inspired `DERIVATIVE_SQUEEZE_VOLUME_CONTINUATION` submission. Research found
  genuine novelty but two incompatible mechanisms. Recommend
  `ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL` as the single primary branch;
  defer squeeze continuation and forbid their union. Do not assign EXP-0046
  until the exact exhaustion transition and reproducible point-in-time FR,
  basis, OI, spot/perp volume, taker-flow, ratio, listing, and trading-rule
  contract pass a no-outcome audit. Visivero is not a canonical dependency
  without testable field/timestamp/history/latency semantics. Existing funding
  capture occurs at HTF confirmation only and is insufficient for this lead/lag
  question. The active baseline/shadow remain unchanged.
- The single exhaustion-reversal semantics are now frozen for collection and
  causal tests. Funding uses 90 settled interval-normalized baseline values,
  which require 91 raw settlements because each value owns the interval from
  its immediately preceding event. Empirical nearest-rank 5%/95% thresholds
  are ranks 5/86. The current indicative interval runs from the latest
  settlement to the next scheduled settlement. Contract OI requires
  a positive one-hour change above its
  past-only 30-day 75th percentile; the first preconfirmed 4H swing raid/reclaim
  needs raid-to-MSS 5m quote volume above its prior seven-day 90th percentile.
  A closed 5m MSS within six bars, first causal FVG retrace/rejection, next
  contiguous 5m open, stop beyond the raid extreme, causal 1H/4H destination,
  12 bps reference friction, and 1.5R net-room gate form the only route. One
  funding episode can produce one plan. Outcomes and EXP-0046 remain closed.
- The no-outcome data audit blocks historical full-cohort replay. Binance old
  funding/candles are available, but 5m OI probes pass at 29 days and reject at
  31/40 days; existing 100-symbol data are 1H and the 1m cohort has ten symbols.
  Bybit returned BTC OI/funding back to 2023 but currently matches only 92/100
  cohort symbols and is not a Binance substitute. Binance currently matches
  99/100 (`STGUSDT` missing). The separate observation-only derivatives
  sidecar is now implemented and clean-smoke validated with weighted request
  control, append-only provenance, family freshness, separate storage/lock,
  verified backup, and no changes to active HTF Shadow. The accepted smoke had
  coherent 99-symbol kline/OI panels, all-family eligible-symbol coverage, 297
  funding facts, and zero unresolved gaps. An earlier cross-boundary OI skew
  was caught, corrected through exact timestamp requests, and quarantined.
  Next is isolated persistent supervision and natural-boundary/restart proof;
  the 8,653-panel/91-raw-settlement evidence clock is not yet operationally
  certified.
- The first outcome-free causal feature increment now implements funding-tail
  context as a pure feature module. It enforces point-in-time availability,
  adjacent variable settlement intervals, the 91-to-90 warm-up, empirical
  nearest-rank ties, explicit data-status reasons, and future-suffix invariance.
  It is not connected to strategy/runtime code and opens no EXP-0046 authority.
- The second outcome-free causal feature increment implements contract-OI
  buildup as a pure feature module. The comparison has exactly 8,640 one-hour
  log changes ending from `t-30d` through `t-5m`; their lag sources plus current
  endpoint require 8,653 consecutive 5m contract-OI observations. It requires
  a positive change at or above empirical nearest-rank 75%, fails closed on
  missing/late/non-positive facts, ignores quote-value OI, and is future-suffix
  invariant. The readiness denominator was corrected before annotation. It is
  not connected to strategy/runtime and opens no EXP-0046 authority.
- The third outcome-free causal feature increment implements quote-volume
  participation as a pure feature. Each closed candidate is excluded from its
  2,016 strictly prior contiguous 5m-bar baseline, requiring 2,017 total bars.
  It uses empirical nearest-rank 90%, includes boundary ties, fails closed on
  missing/late facts, and is invariant to future suffixes and unrelated kline
  fields. Raid-through-MSS aggregation is intentionally not yet implemented.
  The feature has no runtime, outcome, EXP-0046, or order authority.
- The fourth outcome-free causal increment reuses the existing strict
  2-left/2-right `SwingDetector` and implements deterministic 4H target
  selection plus first-5m-trade-through ownership. Targets must be known at
  episode start and directionally beyond reference price. The first attempt
  either reclaims on its close or terminates; later reclaims cannot repair it.
  Complete 5m continuity, missing/late status, long/short symmetry, confirmation
  boundaries, and future suffixes are tested. It has no runtime, outcome,
  EXP-0046, or order authority.
- The fifth outcome-free causal increment implements post-raid closed-5m MSS.
  At each of the six candidate bars it uses the latest matching internal swing
  confirmed by that bar's open: swing low for bearish reversal after bullish
  squeeze, swing high for the symmetric case. Only strict close-through
  qualifies; wick/equal close cannot. The raid bar is excluded, continuity is
  mandatory, and expiry/no-anchor/missing-data remain separate. Anchor timing,
  recency, symmetry, exact deadline, missing/late data, and future suffixes are
  tested. It has no runtime, entry, outcome, EXP-0046, or order authority.
- The sixth outcome-free causal increment implements earliest reversal-
  direction three-candle 5m FVG ownership. It reuses `FVGDetector`, restricts
  all three source bars to the inclusive raid-through-MSS window, publishes at
  the third source close, requires full continuity, and owns at most one gap.
  Earliest creation wins; later/pre-raid/post-MSS gaps cannot replace it. No-gap,
  missing/late data, symmetry, duplicates, multiple candidates, and future
  suffixes are tested. Retrace/entry, outcomes, EXP-0046, runtime, and orders
  remain closed.
- The seventh outcome-free causal increment implements the owned FVG's first
  post-availability retrace/rejection lifecycle. It observes at most six closed
  5m bars, gives close-based raid-extreme invalidation and full mitigation
  precedence, owns only the first partial touch, and requires a strict close
  back beyond the proximal FVG edge. A non-rejecting first touch is terminal;
  later touches cannot repair it. Symmetry, exact expiry, missing/late data,
  preserved MSS facts, and future suffixes are tested. It has no entry, outcome,
  EXP-0046, runtime, or order authority.
- The eighth outcome-free causal increment owns the next exactly contiguous 5m
  open after confirmed rejection. It binds reference event time to rejection
  availability and closed-bar evidence to the exact next bar close. Missing or
  late exact bars fail terminally with no later substitute. The output retains
  only open price and timing, so same-bar high/low/close/volume and future
  suffixes cannot leak path outcomes. It is observation-only, not a live-fill
  claim, and has no EXP-0046/runtime/order authority.
- The ninth outcome-free causal increment implements the structural stop using
  the latest instrument snapshot available by entry event time, which must
  itself be eligible, `TRADING`, and chronologically valid. Decimal-only
  rounding floors bullish raid low then subtracts one tick,
  while bearish rounding ceils raid high then adds one tick. Missing/invalid
  tick metadata and non-positive stop geometry fail closed; future metadata
  cannot rewrite the result. It remains observation-only with no ATR/bps stop,
  EXP-0046, runtime, order, payoff, or outcome authority.
- The tenth outcome-free causal increment implements target ownership. It uses
  strict 1H-first priority and falls back to 4H only if no valid 1H target
  exists. Bullish requires a confirmed swing high strictly above entry; bearish
  requires a swing low strictly below. Entry-time availability, latest
  confirmation/event/index ties, missing/wrong-side/equal-price states, and
  future-suffix invariance are tested. It has no payoff, path outcome, EXP-0046,
  runtime, or order authority.
- The eleventh outcome-free causal increment implements Decimal 1x payoff
  geometry. Raw entry-to-stop risk and entry-to-target reward produce gross R;
  each 2 bps adverse-slippage and 4 bps fee leg is applied to its own entry or
  target execution price. Twelve bps remains the flat-price reference total,
  not an entry-notional shortcut. Net target-path reward divided by raw risk
  must be at least 1.5R inclusively. Invalid geometry and insufficient room are
  explicit; funding and holding path remain unread. No EXP-0046/runtime/order or
  profitability authority is created.
- The twelfth outcome-free causal increment implements 1x/2x/3x cost stress on
  identical entry/stop/target geometry. Both fee and adverse-slippage legs scale;
  1x reconciles exactly, total costs cannot decrease, and net R cannot increase.
  Each point reports 1.5R survival, but 2x/3x do not alter the frozen 1x
  eligibility status. Funding/path/outcomes, EXP-0046, runtime, and orders remain
  closed.
- The thirteenth outcome-free causal increment assembles all primitives into one
  immutable symbol/crowding-episode record. It requires an explicit prior
  central funding state, treats a complete central settlement as reset only at
  availability, selects the earliest terminal event and frozen equal-time
  precedence, and adds explicit unreclaimed-raid and unconfirmed-participation
  reasons. Exact terminal-record redelivery collapses; conflicting same-key
  facts fail closed;
  one episode emits at most one reference plan. Complete-chain, expiry,
  terminal, broken-chain, deduplication, and future-suffix tests are synthetic.
  No real cohort, outcomes, EXP-0046, runtime, or order authority was opened.
- The fourteenth outcome-free causal increment now implements that machine.
  Funding-tail facts preserve separate 5m event and availability times. Only a
  contiguous ready central-to-tail transition starts an episode; persistent
  tails, gaps, late/reordered facts, and future suffixes cannot duplicate it.
  Terminal/expiry events disarm the symbol, and only a complete central
  settlement available strictly afterward can rearm it; expiry precedes a
  same-time reset. Exact redelivery collapses, conflicts fail closed, input
  order is deterministic, and the canonical start is the assembler's only
  accepted start contract. Tests are synthetic; no real cohort or outcomes were
  opened and runtime/orders remain unchanged.
- The fifteenth outcome-free increment freezes the readiness-locked 100-symbol
  blind preflight without assigning EXP-0046. It pins semantics, data audit,
  cohort, and lifecycle code; preserves the rank-based 80/20 partition; freezes
  all 13 terminal states and a ten-stage exact-prefix funnel; requires unique
  episodes, one plan, 30/20 supply, breadth/concentration, 1x/2x/3x payoff, and
  six prefix checks. Its pure evaluator collapses exact redelivery and rejects
  conflicts, future-leak flags, broken stage prefixes, incomplete/inverted cost
  geometry, or immature readiness attestations. Only synthetic records ran.
- The sixteenth outcome-free increment seals that adapter boundary. Terminal
  lifecycle facts alone become frozen preflight rows; active, outcome-tainted,
  conflicting, incomplete-cost, or broken-prefix facts fail closed. Six exact
  terminal-signature comparisons detect future-suffix mutation. The canonical
  contract and source pins are revalidated before either loader runs; real
  readiness is checked before a sidecar loader can be invoked. All 13 terminal
  states and a 100-symbol write-once run pass synthetically; no real rows,
  outcomes, EXP-0046, runtime, or order authority were opened.
- The seventeenth outcome-free increment seals a read-only, cutoff-bound
  sidecar snapshot projection. Only a closed immutable backup is accepted;
  schema/tables/quick-check, semantic fact hashes, cohort scope, deterministic
  order, and event/availability/receipt cutoffs are enforced. Late recovered
  facts cannot appear early, missing instrument membership is retained, and
  the loaded database hash/cutoff must equal the readiness attestation before
  prefix work or report creation. Synthetic SQLite tests pass; real annotation
  and outcomes remain closed.
- The eighteenth outcome-free increment completes the pure one-symbol
  snapshot-to-lifecycle orchestrator. A structural snapshot port keeps the
  feature layer independent of the SQLite adapter; cutoff-visible typed facts
  produce causal 5m/1H/4H structure on contiguous segments and then pass
  through every frozen funding-to-cost-stress primitive. Terminal and
  right-censored ACTIVE episodes remain explicit. Synthetic complete,
  first-raid failure, missing-OI, future-suffix, and active-path tests pass; no
  real warm-up rows or outcomes were opened.
- The nineteenth outcome-free increment completes the pure cohort orchestration
  boundary. Canonical ordering, exact membership/cutoff/symbol identity,
  globally unique episode keys, and terminal/ACTIVE reconciliation are atomic.
  Only terminal lifecycles enter the blind rows while ACTIVE keys remain in the
  batch audit. A synthetic 100-symbol run with 103 terminal plus one ACTIVE
  episode passed six independently recomputed prefix cutoffs and the write-once
  preflight; an injected third-symbol fault produced no partial report. No real
  sidecar rows were opened.
- The twentieth outcome-free increment completes the readiness-locked
  end-to-end runner. It validates the exact frozen cohort hash and registration
  order, projects a closed immutable snapshot under pre-materialization row and
  database ceilings, orchestrates the full cohort, and recomputes six serial
  terminal-nearest-rank prefixes before one exclusive atomic report write.
  Prefix rank is `ceil(fraction * terminal-symbol-count)` and the selected
  terminal timestamp is inclusive. Full and prefix database identities must
  reconcile; any readiness, cutoff, cohort, resource, prefix, or write failure
  leaves no report. The same increment closes a latent multi-episode gap by
  deriving past-only settled-central funding resets and proving that a symbol
  can rearm for a second canonical episode. All runner tests use injected or
  synthetic closed snapshots; the real warm-up database and outcomes remain
  unopened.
- The twenty-first outcome-free increment completes the sealed launch-manifest
  dry run. Its pure evaluator and metadata-only CLI validate a fresh canonical
  readiness checkpoint, frozen policy/cohort/code hashes, exact closed-backup
  hash and size, backup scope and absent sidecars, planned cutoff identity,
  write-once output absence, database ceiling, and disk headroom. It never
  invokes the snapshot/annotation loader, reads annotation rows or outcomes, or
  grants authority. The first real metadata-only run correctly returned
  `BLOCKED`: OI/volume panels 356/8653 and 356/2017, funding 9/91, LIVE
  continuity 11.67/24 hours, plus a missing exact backup cutoff attestation.
  Source identity, backup hash/size/closure, and resource headroom passed.
- The twenty-second outcome-free increment seals exact cutoff provenance into
  newly verified immutable backups. Schema-v2 backup status derives its latest
  contiguous complete eligible-symbol panel, warm-up counters, LIVE suffix,
  funding minimum, unresolved gaps, and causal input cutoff from the closed
  backup itself. `panel_target_at` remains market event time; `input_cutoff` is
  the maximum event/availability/receipt time required to expose that panel
  and its instrument membership. Live-checkpoint values cannot make an older
  backup appear ready. The committed producer was deployed only to the
  derivatives task and created a hash-valid closed backup with panel target
  `2026-09-27T20:25Z`, cutoff `20:31:46Z`, 366 panels, 12.5 LIVE hours, and
  funding minimum 9. A later one-symbol DNS failure was durably marked
  degraded and automatically recovered on the next cycle; final continuity was
  368/368 with zero gaps. Existing schema-v1 backups remain untouched.
- The twenty-second outcome-free increment completes observation-only launch-
  status automation. After each successful periodic readiness checkpoint, the
  existing supervisor atomically refreshes only the ignored latest dry-run
  report. It journals only real status transitions or evaluation failures,
  restores the previous status across supervisor restarts, and never invokes
  annotation, restarts a healthy worker, creates the write-once result, or
  grants authority. The report builder and supervisor identities are now
  frozen source pins. Natural OI, volume, funding, and 24-hour LIVE evidence
  remain the only launch blockers.
- Deployment commit `049bb2d` was pushed and only the existing derivatives
  scheduled task was restarted. Its first deployed supervisor loop refreshed
  the dry-run report at `2026-09-27T22:13:11Z` after a successful readiness
  checkpoint. The worker/supervisor were fresh, the last run was complete,
  386/386 panels were present, unresolved gaps were zero, and order authority
  remained false. Because the prior persisted status was already `BLOCKED`, no
  duplicate launch-status transition event was written. Continue natural
  collection and verified backups; do not synthesize warm-up or open rows.
- The unified read-only forward checkpoint now includes the latest sealed-
  launch status, freshness, blocker codes, planned input identity, and explicit
  false authority fields. A valid `BLOCKED` result remains evidence collection,
  not an edge failure; only a missing, stale, malformed, or authority-unsafe
  launch report can add operational attention. The bundle never re-evaluates
  the launch, opens annotation, or changes a decision.
- The same compact sealed-launch projection is now shared by the Forward Shadow
  API and dashboard through one read-only adapter. The page displays status,
  freshness, planned cutoff, blocker codes, and explicitly closed annotation/
  order authority. It reads the persisted dry-run only; it does not invoke the
  evaluator, touch the write-once output, or interrupt either shadow motor.
- The Forward Shadow API/dashboard now also reads the latest persisted
  derivatives readiness checkpoint without rebuilding it on HTTP requests. It
  displays genuine LIVE 24h progress, 30-day OI, volume baseline, funding,
  complete/missing panels, gaps, database, worker/supervisor, backup, freshness,
  and closed authority. Recovered panels remain excluded from LIVE time.
- Evidence-clock estimate at the 2026-09-28 checkpoint: about 22 hours remained
  for genuine 24h LIVE, 5.7 days for volume, 27.3 days for funding, and 28.7
  days for OI if collection stays uninterrupted. OI controls the earliest blind
  research window in late October 2026. This is not a profitability date.
- Deployment check at `2026-09-27T07:59Z`: the derivatives task was restarted
  in isolation so its long-running readiness process loaded the corrected
  8,653-panel policy. It returned `FRESH`, `OBSERVATION_ONLY`, and real-order
  submission false. The read-only checkpoint saw 99 complete panels, an
  85-panel contiguous prefix, a 12-panel LIVE suffix, 116 outage-backlog panels
  still missing, minimum funding 7/91, and `quick_check=ok`. `DEGRADED` remains
  attributable to historical attestation gaps/backlog, not a current silent
  process failure. HTF was not restarted.
- Post-volume checkpoint at `2026-09-27T08:20Z`: HTF remained `FRESH/MONITOR`;
  the derivatives worker was `FRESH`, SQLite was `ok`, and both real-order
  authorities were false. Automated recovery advanced complete panels from 99
  to 106, the contiguous prefix from 85 to 89, and reduced missing outage
  panels from 116 to 113. The LIVE suffix was 3 after the controlled restart
  and recovery activity, so its genuine 24-hour clock is still accumulating.
- Post-raid checkpoint at `2026-09-27T08:45Z`: HTF remained `FRESH/MONITOR`;
  the derivatives worker was `FRESH`, SQLite was `ok`, and real orders were
  false. Automated recovery advanced complete panels 106 -> 116 and contiguous
  prefix 89 -> 94, reduced missing outage panels 113 -> 108, and rebuilt the
  LIVE suffix from 3 -> 8. Aggregate `DEGRADED` still reflects historical
  attestation/backlog evidence, not current worker failure.
- Post-MSS checkpoint at `2026-09-27T09:43Z`: HTF remained `FRESH/MONITOR`;
  the derivatives worker was `FRESH`, SQLite was `ok`, and real orders were
  false. Complete panels reached 140, contiguous prefix 106, missing outage
  panels 96, LIVE suffix 20, and minimum funding 8/91. Aggregate `DEGRADED`
  remains attributable to historical attestation/backlog evidence.
- Post-FVG checkpoint at `2026-09-27T10:25Z`: HTF remained `FRESH/MONITOR`;
  the derivatives worker and supervisor were `FRESH`, SQLite was `ok`, and
  real orders were false. Complete panels reached 156, contiguous prefix 114,
  missing outage panels fell to 88, LIVE suffix reached 28, and minimum funding
  remained 8/91. Aggregate `DEGRADED` remains historical attestation/warm-up
  evidence rather than a current collector failure.
- Post-retrace checkpoint at `2026-09-27T10:54Z`: HTF remained
  `FRESH/MONITOR`; derivatives worker/supervisor were `FRESH`, SQLite was `ok`,
  unresolved gaps were zero, and real orders were false. Complete panels reached
  168, contiguous prefix 120, missing outage panels fell to 82, LIVE suffix
  reached 34, and minimum funding remained 8/91. Aggregate `DEGRADED` still
  reflects historical attestation and unfinished warm-up evidence.
- Post-entry-reference checkpoint at `2026-09-27T10:59Z`: HTF remained
  `FRESH/MONITOR`; derivatives worker/supervisor were `FRESH`, SQLite was `ok`,
  unresolved gaps were zero, and real orders were false. Complete panels reached
  170, contiguous prefix 121, missing outage panels fell to 81, LIVE suffix
  reached 35, and minimum funding remained 8/91. Aggregate `DEGRADED` remains
  historical attestation/unfinished warm-up evidence.
- Post-structural-stop checkpoint at `2026-09-27T11:13Z`: HTF remained
  `FRESH/MONITOR`; derivatives worker/supervisor were `FRESH`, SQLite was `ok`,
  unresolved gaps were zero, and real orders were false. Complete panels reached
  176, contiguous prefix 124, missing outage panels fell to 78, LIVE suffix
  reached 38, and minimum funding remained 8/91. Aggregate `DEGRADED` remains
  historical attestation/unfinished warm-up evidence.
- Post-causal-target checkpoint at `2026-09-27T11:22Z`: HTF remained
  `FRESH/MONITOR`; derivatives worker/supervisor were `FRESH`, SQLite was `ok`,
  unresolved gaps were zero, and real orders were false. Complete panels reached
  179, contiguous prefix 126, missing outage panels fell to 76, LIVE suffix
  reached 39, and minimum funding remained 8/91. Aggregate `DEGRADED` remains
  historical attestation/unfinished warm-up evidence.
- Post-payoff-geometry checkpoint at `2026-09-27T11:52Z`: HTF remained
  `FRESH/MONITOR`; derivatives worker/supervisor were `FRESH`, SQLite was `ok`,
  unresolved gaps were zero, and real orders were false. Complete panels reached
  191, contiguous prefix 132, missing outage panels fell to 70, LIVE suffix
  reached 45, and minimum funding remained 8/91. Aggregate `DEGRADED` remains
  historical attestation/unfinished warm-up evidence.
- Post-cost-stress checkpoint at `2026-09-27T12:51Z`: HTF remained
  `FRESH/MONITOR`; derivatives worker/supervisor were `FRESH`, SQLite was `ok`,
  unresolved gaps were zero, and real orders were false. Complete panels reached
  214, contiguous prefix 143, missing outage panels fell to 59, LIVE suffix
  reached 57, and minimum funding remained 8/91. Aggregate `DEGRADED` remains
  historical attestation/unfinished warm-up evidence, not a current crash.
- Post-lifecycle-assembler checkpoint at `2026-09-27T13:19Z`: HTF remained
  `FRESH/MONITOR` with 100/100 symbols; derivatives worker/supervisor were
  `FRESH`, SQLite was `ok`, unresolved gaps were zero, and real orders were
  false. Complete panels reached 226, contiguous prefix 149, missing outage
  panels fell to 53, LIVE suffix reached 63, and minimum funding remained 8/91.
  Aggregate `DEGRADED` remains historical/warm-up evidence, not a current crash.
- Post-funding-state-machine checkpoint at `2026-09-27T13:41Z`: HTF remained
  `FRESH/MONITOR` with 100/100 symbols; derivatives worker/supervisor were
  `FRESH`, SQLite was `ok`, unresolved gaps were zero, and real orders were
  false. Complete panels reached 234, contiguous prefix 153, missing outage
  panels fell to 49, LIVE suffix reached 67, and minimum funding remained 8/91.
  Aggregate `DEGRADED` remains historical/warm-up evidence, not a current crash.
- Post-blind-preflight checkpoint at `2026-09-27T13:59Z`: HTF remained
  `FRESH/MONITOR` with 100/100 symbols, one genuine LIVE confirmation, and zero
  unresolved gaps; both real-order authorities remained false. Derivatives
  worker/supervisor and SQLite were fresh/`ok`. The recovery backlog fell to 45
  missing panels, complete/contiguous panels reached 242/157, the LIVE suffix
  reached 71/288, and funding remained 8/91. `DEGRADED` still reflects
  historical attestation gaps and unfinished warm-up, not a current crash.
- Post-adapter checkpoint at `2026-09-27T17:31Z`: HTF remained `FRESH/MONITOR`
  with 100/100 symbols, one genuine LIVE confirmation, and zero unresolved
  gaps; real orders remained false. Derivatives worker/supervisor and SQLite
  were fresh/`ok`. Backlog recovery reached 326/329 complete panels with three
  historical panels left, contiguous history reached 199/8653, the genuine
  LIVE suffix reached 113/288, and minimum funding reached 9/91. The remaining
  `DEGRADED` classification is historical attestation/warm-up evidence, not a
  current process failure.
- Post-snapshot checkpoint at `2026-09-27T17:44Z`: HTF remained
  `FRESH/MONITOR` at 100/100 with one genuine LIVE confirmation and zero
  unresolved gaps; all order authority remained false. Derivatives worker,
  supervisor, backup, and SQLite were fresh/verified/`ok`. Historical backlog
  recovery completed at 332/332 panels with zero missing panels; contiguous
  warm-up reached 332/8653, the genuine LIVE suffix reached 116/288, and
  minimum funding stayed 9/91. `DEGRADED` now reflects historical attestation
  gaps and incomplete forward warm-up, not backlog or a current crash.
- Post-orchestrator checkpoint at `2026-09-27T18:36Z`: HTF remained
  `FRESH/MONITOR` at 100/100 with one genuine LIVE confirmation, complete quote/
  L1/depth capture for that single-event denominator, zero unresolved gaps,
  and no order authority. Derivatives worker/supervisor, backup, and SQLite
  were fresh/verified/`ok`; all 343 expected panels were complete with zero
  missing, the genuine LIVE suffix reached 127/288, warm-up reached 343/8653,
  and funding remained 9/91. Historical attestation gaps and immature warm-up
  explain `DEGRADED`; there is no evidence of a current collector crash.
- Post-cohort checkpoint at `2026-09-27T19:11Z`: HTF remained `FRESH/MONITOR`
  at 100/100 with one genuine LIVE confirmation, complete quote/L1/depth
  capture on the one-event denominator, and zero unresolved gaps. Derivatives
  worker/supervisor, backup, and SQLite were fresh/verified/`ok`; 349/349
  expected panels were complete, the genuine LIVE suffix reached 133/288,
  warm-up reached 349/8653, and funding remained 9/91. Real orders remained
  false; historical attestation gaps and incomplete warm-up explain
  `DEGRADED`.
- The independent `ICT Derivatives Sidecar Supervisor` scheduled task is now
  installed and running. Two natural targets (`13:45Z`, `13:50Z`) completed at
  99/99 kline/OI coverage with zero failures/gaps; a second collector was
  rejected by the singleton lock. Exact-scoped controlled restart created new
  supervisor/child processes and a post-restart `14:00Z` cycle completed with
  99/99 coverage, zero failures/gaps, and verified backup. Restart testing
  exposed funding redelivery falsely conflicting on receipt metadata. Schema
  V2 excludes receipt/availability/raw hash/quality from semantic fact identity,
  preserves first provenance, still rejects changed economics, migrated the
  existing hashes deterministically, and passed `quick_check=ok`. Persistent
  warm-up is provisionally active; the genuine first 24-hour continuity and
  daily-backup attestation remains the exact next gate.
- A versioned read-only sidecar readiness policy/checkpoint now audits the
  post-V2 epoch from `2026-09-26T14:00:00Z`: exact 5m kline/OI alignment,
  contiguous-prefix integrity, inventory, funding minimum, current heartbeat
  authority, backup hash/restore status, schema health, gaps, failed runs, and
  disk headroom. It is embedded in the unified forward bundle but is not an
  edge gate. The first integrated reading at `15:01:28Z` was healthy with
  11/288 24h panels, a retrospectively corrected 11/8653 OI warm-up, and a
  corrected 3/91 raw-funding minimum; all research
  and order authorities remain false. The early disk-growth estimate is
  provisional until the real 24-hour sample removes startup/page overhead.
- Sidecar supervision now separates process liveness from operational data
  quality. Fresh heartbeat states with a degraded run, failures, unresolved
  gaps, unverified backup, failed quick-check, or schema mismatch publish
  `DEGRADED` plus reason codes and a durable health transition, but do not
  trigger a futile restart loop. Stale/unsafe/non-terminal states retain the
  existing bounded restart policy. `paper_orders=false` is now part of the
  supervisor's authority check.
- The readiness gate now reconciles the append-only derivatives supervisor
  journal: sessions, child starts, restart requests, health transitions,
  six-hour attestation gaps, invalid lines, and authority violations. A current
  heartbeat alone is insufficient evidence.
- Deployment restart exposed an unrecorded skipped 5m target. The initial
  12-interval catch-up recovered only older missing kline/OI targets with
  exact timestamps, late availability, append-only gap/recovery events, and
  `quality=RECOVERED`. Catch-up is capped at one full target per cycle. OI gap
  identity uses the true OI timestamp. The newest
  target is excluded from catch-up and remains the normal LIVE cycle. Targets
  `15:25Z`, `15:40Z`, and `15:45Z` are immutably recovered; none counts toward
  operational uptime. The 24h gate is now based on the contiguous all-LIVE
  suffix after the last recovered panel, while 30d completeness reports both.
- The existing derivatives supervisor now runs the same read-only readiness
  checkpoint every 15 minutes, refreshes the ignored latest report, and appends
  a compact `READINESS_ATTESTATION` to its durable event journal. Exceptions
  become `READINESS_ATTESTATION_FAILED`; they do not crash/restart the collector
  or change strategy/order state. No second watchdog or Windows task was added.
- The first overnight sleep/resume audit on `2026-09-27` proved that both
  supervisors detect stale children and request scoped restarts, and the HTF
  collector recovered ten missed hourly bars per symbol with explicit
  `RECOVERED` provenance. It also falsified the derivatives collector's original
  12-interval recovery assumption: a roughly ten-hour outage exceeded it. The
  sidecar recovery scan is therefore UTC-floored at the frozen `14:00Z` forward
  epoch, capped at the 30-day OI horizon, oldest-first, and still limited to one
  complete target per cycle. It never relabels recovery as LIVE or touches
  strategy/order authority.
- Deployment proof at `2026-09-27T06:56:32Z`: the first expanded-recovery run
  reported the frozen `14:00Z` floor, 8,640-interval horizon, zero failures, and
  198 recovered facts for the oldest missing target (`99` kline plus `99` OI).
  The same run separately stored the newest panel as `99/99 LIVE`. The unified
  checkpoint then showed fresh supervisor/sidecar heartbeats, `quick_check=ok`,
  no unresolved recorded gaps, and 127 still-missing historical panels. That
  backlog intentionally keeps the derivatives readiness state `DEGRADED` while
  it drains; this is operational attention, not an order or strategy failure.

- Extended-soak operations telemetry V1 is implemented outcome-free. Both
  supervisors now evaluate child RSS/handle counts and availability-based
  stream age without changing restart decisions. The derivatives client also
  exposes attempts, successes, HTTP 418/429, other HTTP errors, network retries,
  terminal failures, weighted-budget waits, and a coarse HTTP-Date clock
  offset. Missing HTF request/clock sources and the absent off-host observer are
  explicit gaps; local heartbeats cannot claim host-wide outage coverage. The
  three affected sealed-launch operational sources were re-hashed after the
  full test run without changing research semantics or opening annotation.
  Current samples live in the atomic heartbeat and full compact samples are
  retained in the existing six-hour append-only health attestation, allowing
  long-run resource/request trends to survive restarts.
- Operational-soak trend V1 is now frozen and executable. It requires 24 real
  hours, five samples per collector, bounded six-hour cadence, three same-PID/
  session deltas, and restart evidence before local readiness. It distinguishes
  legitimate counter resets across process changes from same-process regression
  and checks RSS/handle daily growth, clock offset, and request error increments.
  The first real report is honestly `COLLECTING` with 1/5 samples and zero span
  for each collector. It is attached to the unified checkpoint, but does not
  become an edge gate or acquire restart/order authority.
- The provider-neutral off-host dead-man V1 contract is now frozen without
  infrastructure deployment. Its pure reference implementation uses an exact-
  field HMAC-SHA256 payload, strict UTC age/future-skew checks, durable monotonic
  sequence/replay rejection, stable incident deduplication, two consecutive
  healthy recovery deliveries, and explicit matching acknowledgment. The
  checked-in policy is `UNPROVISIONED`: endpoint, key ID, and secret reference
  are null, runtime remains truthfully `LOCAL_ONLY`, and no strategy, restart,
  paper-order, or real-order authority exists. Deployment requires explicit
  user approval of an independent receiver, secret store, notification owner,
  cost, and real failure drills.
- HTF public REST request/clock telemetry is implemented and deployed without
  changing request behavior. Every active REST route shares an atomic
  process-local recorder for attempts, successes, 418/429/other HTTP errors,
  network/parse/terminal failures, and explicit `NONE` retry plus
  `NOT_CONFIGURED` rate-budget facts. Each supervisor spawn carries a unique
  non-secret identity so Windows venv launcher/worker PID chains validate
  fail-closed while retaining the actual worker PID. HTTP-Date offset keeps raw
  value, RTT, whole-second/half-RTT uncertainty, age, and effective guaranteed
  deviation. The deployed proof recorded 200/200 successful requests, zero
  errors/retries, raw -1.508-second offset, 1.203-second uncertainty, and only
  0.305-second effective deviation (`WITHIN_LIMIT`). HTF remained 100/100
  `FRESH`, zero-gap, observation-only, with real orders false. No weighted HTF
  rate budget or retry behavior has been fabricated; that is the next bounded
  operations design gate.
- That bounded design gate is now complete and deployed.
  `htf-public-request-resilience-v1` freezes a conservative 600-weight/minute
  HTF public-data share (beside the derivatives collector's independent 600),
  three-attempt idempotent-GET retry with bounded injected jitter, 429
  `Retry-After` as a floor, non-retrying 418 circuit breaking, documented kline
  weights, and a bounded/deduplicated serial 100-symbol recovery FIFO. Seventeen
  deterministic tests cover normal warm-up weight, budget boundary, 429, 418,
  network storms, excessive Retry-After, deduplication, overflow, and config
  authority. Adapter integration now assigns route weights, keeps retry and
  terminal counts separate, and emits schema-v2 budget/circuit telemetry.
  Startup recovery is a serial deduplicated FIFO. Forty-five focused and 776
  full-suite tests pass. Controlled deployment completed every one of 200
  startup requests, all 100 serial history bridges, 100/100 warm-up with 10,000
  recent candles, and the 100-symbol WebSocket connection with zero rejection,
  retry, wait, circuit, or terminal failure. Runtime now truthfully reports the
  active policy and `CONFIGURED` budget. The first natural post-deployment H1
  close then produced complete 100/100 market and 100/100 strategy panels with
  no missing or bad status. Public-data behavior changed; strategy, restart,
  account/order, Telegram, and real-order authority did not. Public-data
  `OPS-03` is operationally accepted; account/order budgets remain a later
  mandatory demo/live gate.
- The breadth-acceleration checkpoint now preserves Core-100 and adds a pure,
  observation-only `reliable-altcoin-discovery-v1` census instead of rewriting
  the active cohort. The first real snapshot found 525 active non-stable USDT
  perpetuals: 99 currently active Core-100 members, 137 non-core contracts that
  pass only the provisional 180-day/$5m screen, and 289 observe-only contracts.
  `STGUSDT` is absent from current active inventory and remains visible rather
  than being silently replaced. No provisional symbol is called reliable until
  12 of 14 daily snapshots plus H1 continuity, quote/L1/depth, spread, and $10k
  depth gates pass. A 236-symbol provisional population requires at least three
  proven-size stream shards and 944 nominal/2,832 conservative startup weight,
  so deployment is blocked on an isolated capacity/sharding proof. Core-100,
  strategy decisions, forward gates, portfolio limits, and orders are unchanged.
  The first concurrent read-only probe passed: the 100/36-symbol provisional
  shards connected in 0.92/1.14 seconds, received 820/113 messages from 97/27
  distinct configured symbols in 20 seconds, and saw no unexpected symbol.
  This is a smoke, not a 24-hour stability proof. The observation-only daily
  census task is installed for 03:10 Europe/Istanbul with start-when-available;
  its first run completed in 2.39 seconds with result zero and orders false.
  The longitudinal evaluator is now implemented and chained to each successful
  daily census. It rejects duplicate UTC days, never backfills powered-off
  dates, separates the 12-of-14 liquidity gate from execution-quality evidence,
  and can only request a fixed-epoch review. Its first real state is
  `COLLECTING_LONGITUDINAL_CENSUS` at 1/14 days across 426 non-core symbols with
  zero admissions and all order/deployment authority false. The full suite
  passes 798 tests. Next is the extended isolated shard soak, not active-
  strategy expansion.
  That soak is now implemented as a hash-frozen, two-shard, no-REST/no-order
  harness with per-symbol silence, reconnect, RSS/handle, and closed-H1 SQLite
  growth evidence. The first 20-second smoke saw 639 messages, 133/135 symbols,
  zero unexpected symbols/errors, and correctly stayed `COLLECTING`. Discovery
  Shadow is now explicitly registered for after both admission and soak gates:
  separate journal, fixed epoch, 10/25/full canary, churn quarantine, clustered
  evidence, and no actionable alert/order authority.
  The limited-user `ICT Reliable Altcoin Shard Soak` task is installed and
  running with at-logon/start-when-available, ignore-new, and bounded restart
  semantics. Its Python launcher/child pair is expected venv behavior, not two
  independent soak instances.

## Continuous architectural oversight mandate

For every queued change, explicitly ask: what new question does it answer, what
could make it fail, what hidden dependency or interaction does it introduce,
what evidence would falsify it, and whether the result could be produced by
lookahead, subgroup mining, costs, concentration, missing data, or operational
failure. Record material blockers before implementation. Do not turn this
pre-mortem into speculative complexity or permission to bypass the active gate.

## Last known shadow evidence — must be revalidated

Snapshot time: `2026-09-25T22:45:14Z`.

- The supervisor detected a silent stale collector after the computer/network
  interruption and automatically restarted it after three stale checks. The
  replacement collector recovered ten closed hours for each of 100 symbols.
- Market-data and strategy panels are both fresh through
  `2026-09-26T13:00:00Z`, `100/100` symbols, with no latest bad status. The
  natural H1 close completed the post-restart liveness proof. Core-60 history
  has 151 complete hours and cohort-100 has 150.
- Recorded gaps: 774, all fully recovered; unresolved: 0.
- Funnel: 4 `ARMED`, 2 `CONFIRMED` (1 `LIVE`, 1 `RECOVERED`), 1
  `INVALIDATED`; live quote/L1/depth capture was 1/1 for each.
- The research readiness gate remains unready because forward sample targets,
  not runtime freshness, remain incomplete.
- Supervisor/collector PIDs observed were 14756/2652, current-session restart
  count was two, and real-order submission remained false.
- Verified backup: `quick_check=ok`, `restore_probe=PASS`.
- Current panels, heartbeat, and backup are fresh. The durable attestation audit
  remains `DEGRADED` because three historical attestation intervals and one
  historical backup interval exceeded their configured gaps; it is not a
  current collector, coverage, or backup failure.
- The earlier restart-gap seam fix remains effective: this restart recovered
  all ten missing hourly bars for every symbol, connected the 100-symbol
  WebSocket, and advanced strategy evaluation at the next natural H1 close.
- Live orders were and remain unauthorized.

PIDs are ephemeral. On restart, run the read-only forward checkpoint bundle and
inspect the current supervised process tree before reporting health or starting
anything. Never launch a duplicate collector.

## Key research findings remembered

- EXP-0024 retained causal H1 rejection; other entry variants did not clear all
  registered gates.
- EXP-0025/26 quality and participation findings are metadata, not production
  filters.
- EXP-0027 keeps trend continuation and HTF liquidity reversal separate.
- EXP-0035 tracks all research/search exposure; PBO remains deferred until a
  comparable return matrix exists. Its corrected inventory classifies all 48
  manifests and counts 60 observed and zero preregistered outcome-blind
  candidate configurations; negative and inconclusive trials remain counted.
  EXP-0043 is a non-selection diagnostic.
- EXP-0038 is a separate Yusuf Trades-inspired intraday ICT playbook, not a
  feature added to the HTF baseline.
- The frozen ten-symbol 1m cohort has 5,256,000 validated bars: development
  BTC/ETH/BNB/SOL/XRP/ADA; held-out DOGE/LINK/AVAX/LTC.
- EXP-0038 found 2,643 single-sided raid opportunities and 2,509 with an entry
  fact (94.93%). This is cross-symbol saturation, not a win rate or edge.
- The preregistered EXP-0038 development-OOS replay is complete and
  inconclusive. No route/target winner, clock selection, sizing, forward
  activation, production change, or held-out outcome access is authorized.
- EXP-0039 attributes the aggregate failure to weak base-cost behavior plus
  stop dominance, with insufficient N adding uncertainty. It authorizes no
  subgroup rescue, new filter, replay, or promotion.
- EXP-0040 is a question/identity charter only; it creates no third runtime
  playbook, no outcome claim, and no production authority.

## Strategy-development map

Read these authoritative documents rather than reconstructing plans from chat:

- `docs/ROADMAP.md` — active phase and ordered project roadmap.
- `docs/RESTART_HANDOFF.md` — latest exact work queue and runtime handoff.
- `docs/STRATEGY_RESEARCH_PROGRAM.md` — candidate and promotion program.
- `docs/MECHANISM_SEARCH_BUDGET_REVIEW.md` — bounded search decision and the
  single user-candidate allowance.
- `docs/DERIVATIVE_CROWDING_STRATEGY_INTAKE.md` — Scalper Tolga/Visivero source
  reconstruction, corrected FR/OI/volume semantics, candidate branch decision,
  data contract, proposal triage, and the next exact gate.
- `docs/DERIVATIVE_CROWDING_SEMANTICS_V1.md` — the frozen single-branch causal
  setup, lifecycle, geometry, and prefix-test requirements.
- `docs/DERIVATIVE_DATA_AVAILABILITY_AUDIT_V1.md` — the blocked historical-data
  finding and mandatory observation-only sidecar scope.
- `docs/DERIVATIVES_SIDECAR_CONTRACT_V1.md` — isolated collection authority,
  fact/provenance/storage contracts, operations policy, accepted smoke, and
  the persistent-supervision gate.
- `docs/DERIVATIVE_CROWDING_RUNNER_V1.json` — frozen end-to-end runner,
  prefix-cutoff, resource-ceiling, identity, and atomic-write policy.
- `docs/DERIVATIVE_CROWDING_LAUNCH_MANIFEST_V1.json` — sealed metadata-only
  launch-review policy, blockers, source pins, and non-authority boundary.
- `docs/STRATEGY_MATERIAL_IMPROVEMENT_PLAN.md` — MI-01 through MI-20 material
  mechanisms, anti-cosmetic gate, falsification, robustness, execution, and
  sequential evidence.
- `docs/STRATEGY_SCOUTING_CROSS_MARKET_V1.md` — keep the active FR/OI
  exhaustion candidate first; queue only the distinct broad-discovery versus
  perp-dislocation question. Current data lack synchronized spot flow, so even
  a 10-symbol observation-only pilot remains gated. OI integrity and flow
  toxicity are safeguards, not rescue signals.
- `docs/EXTERNAL_IDEA_TRIAGE_CVD_BASIS_EXECUTION.md` — saved external ideas
  with corrected semantics and no code: falling CVD plus a price floor is the
  buyer-absorption proxy (rising CVD plus a ceiling is seller absorption), and
  neither proves an iceberg; spot–perp carry is a separate non-zero-risk sleeve;
  bounded post-only repricing is a later execution ablation that cannot promise
  maker fills or zero slippage. Preserve the documented order.
  The first sustained discovery-soak attestation reached 135/135 current symbol
  coverage after 1,775 seconds with 14,279 messages, two live shard
  connections, zero connection errors/unexpected symbols/REST calls, and
  orders false. It remains `COLLECTING` because closed-H1, natural reconnect,
  and 24-hour gates are not complete.
- `docs/TARGET_AND_EXIT_RESEARCH.md` — structural target hierarchy and
  anti-trivial-trade exit research.
- `docs/THESIS_INTEGRITY_AND_ABSTENTION.md` — causal thesis graph, explicit
  abstention, rejected cohort, and recurring-review discipline.
- `docs/OPPORTUNITY_FREQUENCY_GOVERNANCE.md` — anti-dormancy/anti-spam funnel
  requirements and frequency diagnostics.
- `docs/FORWARD_SHADOW_OPERATIONS.md` — supervised shadow operations.
- `docs/PROJECT_EVIDENCE_OUTLOOK.md` — honest readiness and evidence ladder.
- `docs/RISK_REGISTER.md` — cross-cutting risk findings and the mandatory
  post-EXP-0038-feasibility roadmap-wide risk audit.
- `docs/ROADMAP_RISK_AUDIT.md` — completed initial phase/experiment risk audit
  and the four pre-outcome assurance packages.

- `docs/RISK_CONTROL_TRACEABILITY.md` — current roadmap-wide ownership map for
  all 22 registered risks: 6 implemented/monitored, 4 partial active, 12
  deferred to explicit later gates, and none unowned as of 2026-09-28. The
  highest active residuals are off-host dead-man alerting, extended resource/
  clock/ghost-socket telemetry, and order-era recovery throttling. This map is
  governance evidence, not strategy edge or live authorization.

## Permanent architectural judgment

The best route to a long-term system is not a giant composite score. Build a
small portfolio of independently evidenced ICT playbooks with explicit identity,
structural stops, causal target destinations, executable net edge, and portfolio
diversification. Keep the baseline champion frozen and every improvement a
versioned challenger.

Frequency must be created through breadth and complementary opportunity types,
not by loosening gates. Selectivity must arise from a coherent thesis, not a
pile of correlated votes. A robust but rare model can be a niche sleeve; it
cannot be the primary opportunity engine. A frequent model that fails costs,
deduplication, or concentration is spam, not progress.

## Restart protocol

1. Read `AGENTS.md`, this file, and `RESTART_HANDOFF.md` completely.
2. Verify Git cleanliness, branch, `HEAD`, and `origin/main`.
3. Run the read-only forward checkpoint; verify panel, strategy, supervisor,
   backup, and unresolved-gap health.
4. Preserve the journal and never reinterpret recovered facts as `LIVE`.
5. Resume the exact queued task; do not skip to later attractive research.
6. Run deterministic tests and future-leak/prefix checks proportional to risk.
7. Update `RESTART_HANDOFF.md` and this memory after material work.
8. Commit and push important verified changes; report evidence and limitations.

## Memory maintenance rule

Keep this document concise enough to read at every restart but complete enough
to recover role, constraints, current state, and the next action. Replace stale
runtime facts with timestamped evidence; never store secrets, API keys, or
credentials here. Do not delete prior architectural decisions merely because a
later backtest is attractive.

## Latest checkpoint — discovery-soak ghost-socket recovery

- On `2026-09-29`, the computer resumed after an overnight interruption with
  both shard sockets still counted as connected but no useful stream progress:
  symbol coverage was `0/135`, message count had nearly stopped, and neither a
  reconnect nor a connection error had been recorded. This was a genuine
  ghost-socket recovery defect, not evidence that the venue or strategy failed.
- `reliable-altcoin-shard-soak-v1` now forces a controlled reconnect after 60
  seconds without any stream message, before the 900-second symbol-staleness
  threshold. Such recoveries are separately visible as
  `silence_reconnect_count`; they do not masquerade as transport errors.
- Every runner start now emits a unique `run_id`. Readiness is evaluated only
  on the latest uninterrupted run suffix, while all older attestations, outage
  gaps, and restart counts remain append-only historical evidence.
- The scheduled observation-only soak was restarted with the corrected code at
  `2026-09-29T09:58:00Z`. Its first new-run attestation correctly has startup
  coverage zero, sample count one, zero REST calls, and real orders false. The
  next attestation at `10:03:00Z` proved recovery: `135/135` current coverage,
  20,555 messages, two connections, 135 stored closed-H1 rows, zero connection
  errors/silence recoveries/REST calls, and orders false. Allow this fresh run
  suffix to accumulate for the genuine 24-hour and reconnect gates.
- The full deterministic suite passes **802 tests** with four pre-existing
  FastAPI deprecation warnings. Hash-pinned
  `STRATEGY_MATERIAL_IMPROVEMENT_PLAN.md` was restored to its frozen content;
  later cross-market and CVD/basis/execution ideas remain preserved in their
  dedicated documents and in this memory rather than mutating frozen sources.

## Latest checkpoint — discovery execution-quality contract

- The daily census has progressed naturally to `2/14` UTC days. No symbol is
  admitted yet and no missing date has been fabricated.
- A real future blocker was found before day 14: the longitudinal evaluator
  required quote/L1/depth/spread/$10k-slippage evidence, but no producer existed
  for that artifact.
- `RELIABLE_ALTCOIN_EXECUTION_QUALITY_CONTRACT.md` and policy V1 now freeze the
  remedy over the existing 135-symbol plan: four UTC buckets/day, 56 expected
  samples/symbol over 14 days, missing-bucket penalties, 60 public request
  weight/minute, and separate depth-capture versus full-$10k-fillability rates.
- The pure aggregation contract and admission reason
  `DEPTH_FULL_FILL_RATE_INSUFFICIENT` are implemented and tested. The exact next
  step is the append-only sampler, deterministic H1 accounting, atomic report,
  bounded live smoke, and only then the limited-user four-bucket schedule.
- Verification after this checkpoint: **806 tests passed**, with the same four
  pre-existing FastAPI deprecation warnings and no failures.

## Latest checkpoint — execution-quality sampler deployed

- The append-only 135-symbol quote/L1/depth sampler, deterministic symbol-order
  rotation, closed-H1 window accounting, atomic aggregate, bounded request
  telemetry, and task status are implemented.
- A two-symbol live smoke at `2026-09-29T10:50:06Z` completed eight successful
  public requests. Both symbols captured quote/L1/depth; `FARTCOINUSDT` fully
  supported the two-sided $10k walk while `GRASSUSDT` correctly failed full
  fillability despite a valid depth response. Real orders remained false.
- The task `ICT Reliable Altcoin Execution Quality` is installed limited-user
  and `Ready`. It wakes every 15 minutes, evaluates aware UTC internally, and
  collects only inside the four registered buckets. Outside them it exits zero
  without overwriting the last meaningful status. `StartWhenAvailable` is
  false, so missed evidence cannot be backfilled.
- The next exact gate is the first full 135-symbol registered bucket and atomic
  quality report; do not manually force an off-schedule production bucket.
- Full verification is **810 passed**, four pre-existing FastAPI warnings, no
  failures.

## Latest checkpoint — first-bucket fail-closed preflight

- Before the first natural full-cohort bucket, the 15-minute dispatcher boundary
  was audited. An inclusive `+15m` edge could have selected the same registered
  bucket twice and discovered the immutable-file collision only after repeating
  all public requests.
- The registered interval is now `[bucket_start, bucket_start + 15m)`. Existing
  raw bucket paths are checked before request configuration or any venue call
  and return an idempotent zero-exit no-op without overwriting meaningful task
  status.
- Every production bucket is now validated before persistence and again during
  aggregation: exact plan/symbol set, aware timestamp, registered timing,
  observation-only authority, capture/slippage consistency, and a positive
  request budget no greater than 60 weight/minute all fail closed.
- Full regression verification after the preflight is **812 passed**, with the
  same four pre-existing FastAPI deprecation warnings and no failures.
- Exact next gate remains the first natural `135`-symbol registered bucket; do
  not force it off schedule.

## Latest checkpoint — per-bucket health attestation

- The first natural bucket is not due until `2026-09-29T12:30Z`; the scheduled
  dispatcher remains `Ready` and its off-window runs exit successfully without
  creating evidence.
- The aggregate now separates longitudinal admission penalties from the health
  of the latest actual collection. Its read-only `latest_bucket` attestation
  records duration, exact quote/L1/depth/full-$10k-fill counts and rates,
  attributed reason counts, request successes/failures, rate-budget waits, and
  observation-only authority.
- Quote/L1/depth capture and transport health determine bucket health. Shallow
  books remain visible as execution constraints and cannot masquerade as API
  failure; the attestation cannot change admission, strategy, portfolio, or
  order decisions.
- Full regression verification is **814 passed**, with the same four existing
  FastAPI deprecation warnings and no failures.
- Runtime recheck: Core-100 Shadow is fresh at 100/100; Discovery soak is
  collecting at 135/135 with 211,031 messages, 135 closed-H1 rows, zero
  connection errors, and orders false. Exact next gate remains inspection of
  the first natural full bucket and its new health attestation.

## Latest checkpoint — collection runtime fails visibly

- Pre-bucket capacity review calculated 810 request weight for one 135-symbol
  pass. At the frozen 60-weight/minute budget, a healthy run naturally occupies
  roughly 13–14 minutes; a venue/network outage could otherwise extend retries
  until the Windows task's 25-minute hard kill and leave stale status behind.
- The runner now enforces a 1,200-second monotonic collection deadline before
  starting each new symbol. Deadline exhaustion is handled by the existing
  atomic `FAILED` status path before the scheduler hard stop, and no partial raw
  bucket is written.
- The scheduled task reads code/config on every launch, so no reinstall or
  restart was required. Strategy, admission, portfolio, and order authority are
  unchanged; real orders remain false.
- Full regression verification is **815 passed**, with four existing FastAPI
  deprecation warnings and no failures. The exact next evidence gate remains
  the natural `12:30Z` full bucket.

## Latest checkpoint — missed-bucket coverage is explicit

- Every normal dispatcher wake now writes a separate atomic coverage status for
  registered windows that have actually closed. Missing immutable files are
  listed by UTC day/bucket, never synthesized, and cannot overwrite the task's
  concrete failure detail.
- Operational liveness begins at the frozen first eligible collection epoch,
  `2026-09-29T12:30:00Z`. The six earlier census-window buckets stay absent and
  continue to penalize longitudinal admission, but correctly do not create a
  false scheduler incident because the sampler was not active then.
- The real off-window proof at `2026-09-29T11:15:33Z` returned
  `COMPLETE_TO_CLOSED_WINDOW`, zero closed/expected operational buckets, zero
  missing incidents, observation-only authority, and orders false.
- Full regression verification is **816 passed**, with four existing FastAPI
  warnings and no failures. At/after `12:45Z`, the coverage report must show the
  `12:30Z` bucket captured or explicitly missing.

## Latest checkpoint — Reliable Altcoin unified observability

- Discovery soak, longitudinal census, execution-quality coverage/task state,
  and the optional latest bucket aggregate now have one fail-closed read-only
  projection shared by the Forward checkpoint bundle and `/forward` dashboard.
- Stale/missing/malformed/authority-unsafe artifacts, incomplete symbol
  coverage, connection errors, missed buckets, task failure, overdue first
  aggregate, or degraded latest-bucket health request operational attention.
  `COLLECTING` remains healthy evidence accumulation and cannot become an edge
  or admission claim.
- Real integrated proof: Reliable Altcoin is `COLLECTING`, `fresh=true`, soak is
  135/135 with 336,751 messages, census is 2/14, operational execution buckets
  are 0 closed / 0 captured / 0 missing before epoch, aggregate is not yet due,
  authority is read-only, and orders are false.
- Full regression verification is **819 passed**, with four existing FastAPI
  warnings and no failures. Exact next natural gate is unchanged: inspect the
  `12:30Z` bucket after collection and the closed-window coverage after
  `12:45Z`.

## Latest checkpoint — serial bucket timing provenance

- A 135-symbol pass is deliberately serial under the 60-weight/minute budget
  and therefore is not one simultaneous market snapshot. Each row now persists
  its deterministic collection index plus aware UTC capture start/completion.
- Validation fails closed on missing/duplicate/non-contiguous indexes, naive or
  out-of-sample timestamps, and overlap between serial rows. Latest-bucket
  health reports first/last symbol time, total symbol-capture span, and maximum
  single-symbol duration. Frozen per-bucket rotation distributes scan position
  rather than erasing the time difference.
- Full regression verification is **820 passed**, with four existing FastAPI
  warnings and no failures. No smoke or off-schedule collection was run; the
  exact next gate remains the first natural `12:30Z` bucket.

## Latest checkpoint — first full execution-quality bucket

- The natural `2026-09-29T12:30Z` bucket completed at `12:43:15Z` and validates
  against the frozen 135-symbol contract. Quote/L1/depth were 135/135;
  two-sided $10k full fillability was 85/135, with 50 shallow books attributed.
  Median/p90 spread was 3.30/6.59 bps and fully-fillable p90 slippage was 23.29
  bps. All 540 requests succeeded: zero retries, 418, 429, network, or terminal
  failures. Runtime was 793.66 seconds; coverage is 1 closed / 1 captured / 0
  missing; orders are false.
- Discovery soak recovered one transport reconnect without a silence event and
  remains 135/135 with growing messages; the historical connection-error count
  is one, not a current coverage failure.
- The real aggregate exposed an impossible-denominator defect: six pre-epoch
  missing buckets in a 56-sample window cap maximum capture at 89.29%, below
  the 90% gate. The gate was not lowered and no evidence was erased. Execution
  admission now uses the first 56 registered buckets from the frozen collection
  epoch; closed missing buckets enter on every dispatcher rebuild. H1
  completeness uses unique hourly closes strictly after that same epoch through
  the aggregate timestamp, not calendar-day padding.
- Real post-repair proof is 1 expected / 1 observed bucket, minimum quote/L1/
  depth capture 100%, minimum exact-interval H1 completeness 100%, latest
  bucket `HEALTHY`, and orders false. Full regression verification is **823
  passed**, with four existing FastAPI warnings and no failures.
- Exact next gate is continued natural collection toward 56 samples while
  monitoring the current 85/135 full-$10k-fill population; one bucket is not
  sufficient for admission or liquidity conclusions.
- Unified-status classification was corrected in the same checkpoint: a
  cumulative, already-recovered soak reconnect remains visible but no longer
  permanently poisons current health when the latest attestation is fresh,
  `COLLECTING`, and 135/135. Active degraded status, stale artifacts, incomplete
  current coverage, missed buckets, or unsafe authority still request attention.
  Final full-suite verification after this correction is **824 passed**, with
  four existing FastAPI warnings and no failures.

## Latest handoff — serial-scan position diagnostic

- Execution-quality aggregation now exposes equal `EARLY`/`MIDDLE`/`LATE`
  collection-index cohorts with capture, full-$10k-fill, spread, slippage, and
  timing summaries. The diagnostic is observation-only and carries no
  admission, strategy, portfolio, or order authority.
- First-bucket full-fill rates are 57.78%/62.22%/68.89% across the three 45-row
  cohorts, but status correctly remains `COLLECTING`: one bucket cannot separate
  symbol identity from serial scan position.
- Prospective verification of the frozen 56-bucket hash rotation shows all 135
  symbols reach all three thirds. Review is withheld until the complete window
  and full rotation exposure exist. Current execution coverage is 1/1 with zero
  missing; census is 2/14; Discovery Shadow is undeployed; orders are false.
- Verification is **827 passed**, four existing FastAPI warnings, no failures.
  Continue natural collection; do not tune the sampler or infer execution edge
  from the initial cross-section.

## Latest handoff — scan-position diagnostic is dashboard-visible

- Reliable Altcoin unified status and the `/forward` dashboard now show scan
  rotation progress plus early/middle/late full-$10k-fill rates. `COLLECTING`
  remains informational and cannot become an alarm or admission decision.
- Nested diagnostic authority is validated fail-closed. Real proof is fresh
  `COLLECTING`, coverage 1/1 with zero missing, rotation 1/56, and orders false.
- Verification is **829 passed**, four existing FastAPI warnings, no failures.
  Continue natural execution buckets, 24-hour soak, 14-day census, and
  derivative warm-up in parallel.

## Latest handoff — altcoin admission bottlenecks are attributable

- Unified status and `/forward` now expose longitudinal reason counts and the
  liquidity-ready, execution-pending, and admission-ready populations. Invalid
  reason attribution fails closed; the view cannot make or change decisions.
- Current real state is 426 observed non-core symbols at 2/14 days. Every row
  has only `LONGITUDINAL_WINDOW_INCOMPLETE`; all downstream-ready counts remain
  zero. Do not reinterpret this as a liquidity or execution rejection.
- Verification is **830 passed**, four existing FastAPI warnings, no failures;
  orders remain false. Continue natural accumulation so the prebuilt view can
  expose the true blockers when the window closes.

## Latest handoff — provisional 12-of-14 feasibility is visible

- The longitudinal contract and `/forward` now show whether each symbol can
  still mathematically reach the frozen 12-of-14 liquidity-pass requirement in
  the current window. This projection cannot reject/admit symbols, predict
  median volume or execution, alter thresholds, deploy collectors, or submit
  orders.
- Real state at 2/14 days is 249 symbols at 2/2 passing days, 45 at 1/2, and
  132 at 0/2. Because 12 days remain, all 426 are still possible and zero are
  mathematically impossible; status is `PROVISIONAL`.
- The production artifact was regenerated and reconciled. Verification is
  **832 passed**, four existing FastAPI warnings, no failures; orders are false.
  Continue the natural census without early exclusion.

## Latest handoff — non-core universe churn is observable

- Longitudinal output, unified status, and `/forward` now expose daily non-core
  population plus exact appearance, disappearance, and provisional/observe-only
  bucket changes. The stability contract is observation-only and reconciles
  fail-closed.
- Real two-day evidence: 426 distinct non-core symbols, 426 present on every
  observed day, zero intermittent, zero appeared, zero disappeared, and 39
  bucket changes. Treat this as boundary churn, not membership authority or
  survivorship attrition.
- Verification is **834 passed**, four existing FastAPI warnings, no failures;
  orders remain false.
- Work proceeds in four bounded parallel lanes: natural evidence; derivative
  warm-up/recovery; outcome-blind research preparation; and operational
  reliability/observability. None may bypass frozen gates or alter the active
  strategy. Continue toward the 14-day fixed-epoch review without chasing daily
  ranks.

## Latest handoff — census calendar gaps cannot stay silent

- Longitudinal output now distinguishes snapshot count from UTC calendar
  continuity: first/last day, span, exact missing dates, and latest consecutive
  suffix are persisted and shown on `/forward`. Missing days are never created
  or backfilled.
- This is observation-only and does not silently change the frozen admission
  rule; a non-consecutive 14-snapshot set must be visible for explicit
  fixed-epoch review rather than masquerading as uninterrupted evidence.
- Real proof is two observed days over a two-day span, zero missing, consecutive
  suffix two, status `COMPLETE_TO_OBSERVED_SPAN`, and orders false.
- Verification is **836 passed**, four existing FastAPI warnings, no failures.
  Keep all four bounded parallel lanes running without borrowing evidence or
  weakening gates.

## Latest handoff — derivatives recovery trend collection deployed

- Readiness attestations now append compact fsynced trend rows for expected,
  complete, missing, prefix, live-suffix, and minimum-funding counters. The
  runtime JSONL is Git-ignored; rows are observation-only and idempotent.
- Dashboard trend/linear ETA requires at least two samples spanning 15 minutes
  and is never a readiness guarantee. The first two deployed rows are only
  26.88 seconds apart, so the real status is correctly
  `INSUFFICIENT_HISTORY`.
- Current checkpoint is 881 expected, 801 complete, 80 missing, prefix 725,
  live suffix 76, and funding minimum 14. A controlled supervisor restart
  returned Running/FRESH with observation-only authority and orders false.
- Verification is **839 passed**, four existing FastAPI warnings, no failures.
  Inspect trend only after a natural 15-minute interval; do not infer ETA from
  anecdotal or sub-interval deltas.

## Latest handoff — first natural derivatives trend interval audited

- The first valid natural interval spans 15.46 minutes and shows the historical
  continuity backlog shrinking from 80 to 78 panels (about 7.76 panels/hour).
  Its linear 10.05-hour zero-backlog estimate is descriptive only, not a
  readiness date or guarantee.
- Complete panels advanced from 801/881 to 806/884; contiguous prefix advanced
  from 725 to 728. Funding remains 14/91, so no evidence gate changed.
- The live suffix reset from 76 to 1 because the controlled supervisor restart
  intersected the 15:30 UTC target: that kline and corresponding OI target are
  absent. Direct database inspection shows all 99 symbols are `LIVE` again at
  the subsequent complete targets. Treat this as a bounded restart gap pending
  normal backfill, not as a silent-engine failure.
- Current checkpoint, supervisor, sidecar, and verified backup are fresh;
  database quick-check is `ok`, HTTP 418/429 counts are zero, and order and
  annotation authority remain false.

## Latest handoff — derivatives recovery and live growth are separated

- The 24-hour compact trend projection now validates and exposes deltas for
  expected panels, complete panels, contiguous recovery prefix, contiguous
  LIVE suffix, and minimum funding count. Dashboard users can no longer infer
  continuous live collection from backlog burn alone.
- Five real samples over 46 minutes show expected `+10`, complete `+18`, prefix
  `+9`, and funding `+1`; missing panels fell `80 -> 72`. The total-window LIVE
  suffix delta is `-68` because the controlled restart broke the prior 76-panel
  suffix; the new post-restart suffix has since grown `1 -> 8`.
- Trend rows now fail closed if panel arithmetic is inconsistent, a prefix or
  suffix exceeds complete panels, counters are negative, authority changes, or
  timestamps are unordered. This remains observation-only and cannot alter
  collection, strategy, annotation, or orders.
- Full verification is **839 passed**, with four existing FastAPI deprecation
  warnings and no failures. Continue natural recovery and require the new LIVE
  suffix to grow independently of historical backfill.

## Latest handoff — post-reset LIVE continuity is independently visible

- The derivatives trend projection now detects every decrease in the contiguous
  LIVE suffix as a reset boundary and reports only the latest monotonic segment
  as the current continuity run. The full-window delta remains visible for
  audit, so restart damage is neither hidden nor confused with present health.
- Real evidence contains one reset. Four post-reset attestations span about 46
  minutes and show `GROWING`, from 1 to 11 contiguous LIVE panels (`+10`). In
  the same full window, missing panels fell `80 -> 69`, prefix advanced `+12`,
  and minimum funding advanced `14 -> 15`.
- The genuine 24-hour requirement remains exactly 288 contiguous LIVE panels;
  segmentation cannot waive, backfill, or accelerate it. Dashboard output is
  observation-only and retains closed annotation/order authority.
- Verification is **840 passed**, four existing FastAPI warnings, no failures.
  Continue the post-reset suffix naturally; any later decrease starts a new
  visible segment rather than being averaged away.

## Latest handoff — LIVE panel pace reconciles exactly

- The latest post-reset LIVE segment now reconciles market-time panel growth
  against contiguous LIVE-suffix growth. Status is `MATCHED`, `LAGGING`,
  `RECOVERY_ASSISTED`, or `INSUFFICIENT_HISTORY`; it is observation-only and
  does not restart, promote, annotate, or trade.
- Current real segment is exactly matched: 10 new expected 5m panels and 10
  additional contiguous LIVE panels, with zero deficit. This is stronger
  evidence against a silent collector gap than suffix growth alone, while the
  genuine 288-panel gate remains unchanged.
- Expected, complete, prefix, and minimum-funding counters must now be
  monotonic across the trend history. Any regression or inconsistent panel
  arithmetic invalidates the read-only projection fail-closed.
- Verification is **841 passed**, four existing FastAPI warnings, no failures.
  Continue natural collection; a nonzero future pace deficit must remain
  visible and must not be averaged away by historical recovery.

## Latest handoff — reliable-altcoin soak duration is explicit

- Unified status and `/forward` now show actual uninterrupted soak span,
  required span, progress, remaining seconds, historical restart/gap counts,
  and the earliest projected 24-hour boundary. The projection is explicitly
  not a readiness guarantee and cannot deploy Discovery Shadow.
- Current real soak is fresh at 135/135 coverage, 1,755,007 messages, 945
  closed-H1 rows, 84 current-run samples, one historical restart/gap, and
  24,901.51 / 86,400 seconds (28.82%). If continuity holds, the minimum-span
  boundary is projected at `2026-09-30T09:58:00Z` (12:58 Europe/Istanbul).
- Every non-time soak gate currently passes, including attestation continuity,
  symbol coverage, reconnect observation, resources, H1 storage, no unexpected
  symbols, and zero REST-budget use. The 14-day census remains 2/14 and the
  execution scan-position diagnostic remains one bucket, so no admission or
  deployment gate changed.
- Soak duration evidence now fails closed if span/sample/history counts are
  invalid, policy authority is unsafe, or the persisted minimum-span gate does
  not reconcile. Verification remains **841 passed**, with four existing
  FastAPI warnings and no failures; orders remain false.

## Latest handoff — execution bucket deadlines are visible

- Reliable-altcoin status and `/forward` now project the current-or-next
  registered execution-quality bucket, its phase, scheduled UTC time, 15-minute
  start-window close, and bounded hard-completion deadline. Projection is not
  capture evidence and cannot hide a missed bucket.
- Current real phase is `UPCOMING` for the `18:30Z` bucket on 2026-09-29
  (21:30 Europe/Istanbul); start window closes `18:45Z` and the hard completion
  deadline is `19:05Z`. The prior `12:30Z` bucket remains captured/healthy and
  closed-window coverage is 1/1 with zero missing.
- Schedule parsing fails closed unless UTC bucket labels are valid, unique, and
  ordered and timing bounds are positive. During a start window, the same
  bucket remains visible rather than prematurely advancing to the next one.
- Current soak independently advanced to 26,701.63/86,400 seconds (30.90%),
  1,875,358 messages, and 1,080 closed-H1 rows at 135/135 coverage. Verification
  is **842 passed**, four existing FastAPI warnings, no failures; orders false.

## Latest handoff — derivatives 24h LIVE boundary is projected safely

- The post-reset LIVE segment now reports remaining panels and an earliest
  perfect-future-pace time for the unchanged 288-panel gate. The projection is
  explicitly not readiness evidence and does not cover OI, volume, or funding.
- Current segment remains `GROWING/MATCHED`: 26/288 LIVE panels, 262 remaining,
  with expected `+25` exactly matching LIVE suffix `+25` and zero deficit. At
  perfect future pace the earliest 24h boundary is approximately
  `2026-09-30T15:39:11Z` (18:39 Europe/Istanbul).
- Overall preflight remains blocked independently: OI prefix is 752/8,653,
  volume is 726/2,017, and minimum funding is 15/91. Reaching the projected
  LIVE time therefore cannot authorize annotation, outcomes, or orders.
- Policy interval and required-panel values must be positive or the projection
  fails closed. Verification remains **842 passed**, four existing FastAPI
  warnings, no failures; supervisor/sidecar/database/backup are healthy.

## Latest handoff — execution fillability stability is observable

- The second natural execution bucket completed healthy: 135/135 quote/L1/
  depth capture, 87/135 two-sided $10k full fillability, 540/540 requests, zero
  request failures, and 2/2 closed-window coverage with zero missing buckets.
- A new observation-only bucket-stability diagnostic preserves every bucket
  rate and compares the latest two symbols directly. Current full-fill rate is
  62.96% -> 64.44% (range/change 1.48 percentage points), but symbol turnover
  is material: 77 persistently fillable, 10 became fillable, 8 became
  unfillable, and 40 remained unfillable.
- Therefore a stable aggregate percentage is not treated as stable symbol-level
  liquidity. Status remains `COLLECTING` at 2/56 buckets; the diagnostic
  explicitly cannot establish symbol reliability or change admission/orders.
- The aggregate was rebuilt locally outside a registered bucket window from
  the two existing immutable samples; no venue scan or synthetic bucket was
  created. Verification is **843 passed**, four existing FastAPI warnings, no
  failures.

## Latest handoff — cross-bucket symbol persistence is provisional and visible

- Bucket stability now classifies the full fixed 135-symbol cohort across all
  observed immutable buckets as fillable in every bucket, intermittently
  fillable, or never fillable. Counts must reconcile exactly to the cohort or
  unified status fails closed.
- At 2/56 buckets the real provisional distribution is 77 every-bucket, 18
  intermittent, and 40 never observed fully fillable at two-sided $10k. This
  agrees with the latest-pair transition accounting but answers a different
  question: accumulated persistence rather than only the latest change.
- `Every bucket` means only every bucket observed so far; it is explicitly not
  a reliable-symbol label or admission decision before the frozen window.
  Discovery Shadow, strategy, portfolio, and order authority remain unchanged.
- The aggregate was rebuilt off-window from existing immutable evidence with
  no venue requests or synthetic sample. Verification is **844 passed**, four
  existing FastAPI warnings, no failures.

## Latest handoff — execution-gate feasibility prevents early exclusion

- The bucket-stability report now computes prospective feasibility for the
  frozen 56-bucket, 90% execution gate across quote, L1, depth, and full-fill.
  Exactly 51 successful buckets are required; elapsed missing buckets count as
  failures and are never assumed recoverable.
- At 2/56 captured buckets, 54 remain. All 135 symbols are still
  mathematically capable of reaching every required rate, zero are impossible,
  and zero have already locked a pass. Thus the 40 symbols with no full-fill in
  the first two buckets are not prematurely excluded.
- This is a feasibility bound, not a fillability forecast or admission result.
  It preserves exact impossible/locked symbol attribution and explicit false
  admission/order authority; counts must reconcile to all 135 symbols.
- The aggregate was refreshed off-window from immutable samples with no venue
  requests. Verification is **845 passed**, four existing FastAPI warnings, no
  failures.

## Latest handoff — execution failure budget is attributable

- The 56-bucket/90% feasibility report now exposes each symbol's minimum
  remaining failure budget across quote, L1, depth, and full-fill. With 51
  required successes, at most five failures are allowed; elapsed missing
  buckets consume budget for every gate.
- Current real histogram is: 77 symbols retain five failures, 18 retain four,
  and 40 retain three. Zero symbols are at risk with only 0-1 failures left,
  zero are mathematically impossible, and no gate-specific blocker exists yet.
- Future impossibility is attributed independently to quote, L1, depth, and
  full-fill symbol lists. This prevents a generic execution rejection from
  hiding its failing information family, while overlapping failures remain
  visible rather than double-counted as cohort totals.
- Aggregate refresh was off-window from immutable evidence and made no venue
  request. Verification remains **845 passed**, four existing FastAPI warnings,
  no failures; admission and orders remain false.

## Latest handoff - limited-live critical path is explicit

- The read-only Forward API, dashboard, and checkpoint bundle now expose a
  fail-closed `live_readiness` projection. It keeps four independent lanes:
  active HTF forward evidence, the derivative research candidate, reliable-
  altcoin discovery breadth, and final demo/user-approval controls. Completion
  in one lane cannot substitute for another.
- Current HTF evidence is **2/30** genuine LIVE confirmations with 2/2 quote,
  L1, and depth capture, and **0/50** closed prospective trades. No calendar ETA
  is claimed for opportunity-driven 30/50 gates.
- Current derivative evidence is LIVE 53/288, OI 779/8,653, volume 726/2,017,
  and funding 15/91. A real audit found three launch-seal hash mismatches caused
  by already-reviewed operational readiness/trend telemetry changes. The three
  current source hashes were deliberately re-pinned without changing strategy
  semantics or thresholds; the sealed dry run now has zero source-hash blocker
  and remains blocked only by the four natural data gates.
- Reliable-altcoin evidence is about 10.17/24 soak hours, 2/14 census days, and
  2/56 execution buckets. The soak's earliest uninterrupted boundary remains
  near `2026-09-30T09:58:00Z`; the full 56-bucket rotation is approximately
  `2026-10-13` if uninterrupted. These are projections, not readiness promises.
- `docs/LIMITED_LIVE_CRITICAL_PATH.md` records the ordered process through blind
  preflight, cost-aware chronological OOS, isolated forward 30/50 evidence,
  demo reconciliation, and explicit minimum-risk/kill-switch approval. There is
  no automatic promotion and real-order authority remains false.
- Full verification is **849 passed**, with four existing FastAPI deprecation
  warnings and no failures. Exact next action is natural evidence collection
  plus monitoring; when a frozen gate closes, review it exactly once rather
  than weakening it or forcing trades.

## Latest handoff - prospective lifecycle observation is fail-closed

- The first two genuine actionable forward plans completed their entire
  lifecycle. `SKLUSDT` SHORT closed at its structural stop on
  `2026-09-30T09:00:00Z` for `-1.0234R`; `AVAXUSDT` SHORT opened at
  `2026-09-30T12:00:07Z` and closed at its structural stop on the next eligible
  H1 bar for `-1.0627R`. These outcomes are descriptive only: current genuine
  confirmation/closed-trade progress is **3/30** and **2/50**.
- Forward report schema v3 now reconciles each open plan against its symbol's
  latest eligible closed-H1 strategy evaluation. It distinguishes
  `WAITING_FIRST_ELIGIBLE_CLOSED_BAR`, `CURRENT`, and
  `OVERDUE_OBSERVATION`. An overdue row adds
  `OPEN_TRADE_OBSERVATION_OVERDUE` to data quality and makes the checkpoint
  bundle request operational attention.
- The dashboard exposes lifecycle status plus current/waiting/overdue counts.
  This is observation-only: it adds no time exit, does not close or modify a
  trade, and cannot submit an order or change strategy decisions.
- Real proof is now `NO_OPEN_TRADES`: both plans have terminal observations,
  zero trades are waiting or overdue, and there are zero active data-quality
  issues. The two-trade net result is `-2.0861R`, but it is far below the frozen
  evidence threshold and cannot justify strategy modification or rejection.
  HTF supervisor and strategy pipeline are fresh; real-order authority is false.
- Full verification is **851 passed**, with four existing FastAPI deprecation
  warnings and no failures. Continue natural observation toward 30 genuine
  confirmations and 50 closures; never tune from these first two outcomes.

## Latest handoff - completed discovery soak no longer raises a false alarm

- The reliable-altcoin isolated soak has crossed its frozen 24-hour gate with
  every soak gate true. The current uninterrupted evidence is about 30.5 hours
  over 135 symbols; this completes only the infrastructure soak and grants no
  symbol admission, strategy change, Discovery Shadow deployment, or order
  authority.
- A status-contract mismatch was found after the natural transition: the soak
  producer emits `LOCAL_SOAK_READY_FOR_REVIEW`, while the unified projection
  still recognized only its older collecting/ready vocabulary. This made a
  healthy completed sub-gate appear as `OPERATIONAL_ATTENTION_REQUIRED`.
- The projection now treats exactly `COLLECTING` and
  `LOCAL_SOAK_READY_FOR_REVIEW` as healthy soak states. Unknown/warning states,
  stale evidence, incomplete coverage, missing execution buckets, failed tasks,
  and degraded latest buckets still fail visible. Tests cover both the healthy
  transition and an unknown-state alarm.
- Real post-fix proof is reliable-altcoin `COLLECTING`, `fresh=true`, soak
  complete, census **3/14**, execution rotation **5/56**, zero missing closed
  buckets, and `real_order_submission=false`. The overall forward bundle can
  still request attention for independent derivative/operational-soak warnings;
  the fix does not suppress those signals.
- Full verification is **853 passed**, with four existing FastAPI deprecation
  warnings and no failures. Continue the frozen census and execution rotation;
  do not promote symbols before those independent gates close.

## Latest handoff - current health is separated from immutable incident history

- The user correctly reported that the computer had remained on for more than
  one day. Direct process and event-journal evidence confirms the derivatives
  supervisors/workers have been continuously present since `2026-09-29`, and
  the last four six-hour attestations are all `FRESH`; their maximum interval
  is 21,646.77 seconds versus the 21,780-second bound.
- The former top-level attention state mixed current health with immutable
  history: an older 55,618.92-second attestation gap and two post-epoch degraded
  collection runs (including a transient empty OI response) remained visible
  after recovery and zero unresolved gaps. No evidence was deleted.
- Derivatives readiness now exposes current supervisor-event health separately
  from `historical_status=INCIDENTS_RECORDED`, and current/latest collection-run
  health separately from the historical non-complete count. Current health
  requires the latest run to be complete and unresolved gaps to be zero; a
  latest failure still fails closed. Historical gaps still reset and cannot
  contribute to the genuine 288-panel LIVE suffix.
- Operational-soak acceptance warnings likewise remain visible, while an
  additive current-health projection checks latest attestation freshness,
  current telemetry warning state, and invalid event evidence. Historical soak
  warnings no longer masquerade as a present outage in the bundle.
- Real post-change state is `COLLECTING_FORWARD_EVIDENCE`: HTF fresh,
  derivatives `COLLECTING_24H_ATTESTATION` with `health_ok=true`, LIVE suffix
  113/288 at proof time, operational-soak history still `WARNING` but both
  collectors currently healthy, and real orders false.
- Strategy evidence is unchanged: 3/30 genuine confirmations, 2/50 closures,
  both initial closed trades stopped for combined `-2.0861R`, and capture is
  100%. This sample cannot estimate win rate or justify tuning. Full verification
  is **859 passed**, four existing FastAPI warnings, no failures.

## Latest handoff - post-forward strategy evolution is bounded and reusable

- `STRATEGY_EVOLUTION_PROTOCOL.md` now answers what happens after an adequate
  forward review. The project is not restarted after every weak strategy, but
  no material candidate inherits another strategy's edge evidence.
- Shared causal data, feature implementations, adapters, execution/cost engine,
  risk, portfolio, journal, operations, and trial ledger may be reused when
  their provenance remains valid. Materially changed entries, invalidations,
  targets, regimes, or FR/OI/volume decisions must re-earn outcome-blind supply,
  untouched OOS, and genuine forward evidence.
- The decision tree distinguishes `INCONCLUSIVE`, operations/data failure,
  execution failure, risk/portfolio overlay, attributable strategy-mechanism
  failure, broad negative edge, specialist regime edge, and robust positive
  evidence. Win rate alone cannot select a branch.
- One causal material revision and at most two frozen falsification controls
  are allowed after an adequate review. Same-outcome threshold grids, symbol or
  session rescue, repeated stop/target movement, and post-hoc unions remain
  forbidden. A failed revision retires the family until genuinely new evidence.
- The target architecture is a small champion–challenger portfolio of
  independently validated ICT sleeves, not a single overfitted perfect score.
  Current HTF 30/50 collection and derivative/discovery lanes are unchanged;
  this governance contract grants no experiment, baseline, or order authority.

## Latest memory - strategy portfolio registry is machine-readable

- The strategy-evolution contract is enforced by a versioned, observation-only
  portfolio registry. `HTF_FROZEN_BASELINE_V1` is the sole `CHAMPION` but
  remains explicitly `UNPROVEN`; this role is not a profitability claim.
- `ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL_V1` is the sole active
  challenger, still `UNTESTED` and in data warmup. Five prior families remain
  attributable as retired instead of disappearing from the research history.
- The pure validator rejects duplicate champions, multiple active challengers
  in one family, excess revision budgets, edge transfer, win-rate-only
  promotion, negative-edge rescue by risk, retired-active contradictions, and
  any strategy/order authority. The forward bundle exposes the ledger without
  changing decisions.
- Latest real proof: overall `COLLECTING_FORWARD_EVIDENCE`; HTF and strategy
  pipeline fresh; 3/30 genuine confirmations, 2/50 closures, 100% eligible
  quote/L1/depth capture, no open trades, and real orders false. The derivative
  source-hash blocker is cleared after re-pinning only the already-reviewed
  readiness-checkpoint builder; remaining launch blockers are the frozen OI,
  funding, volume, and 24-hour LIVE gates (LIVE suffix 163/288 at proof time).
- Historical experiment artifacts remain byte-identical. The evolution link
  lives in roadmap/memory/handoff governance rather than the hash-pinned
  material-plan evidence document. Verification is **865 passed**, four
  existing FastAPI deprecation warnings, no failures.

## Latest memory - derivative crowding V2 ideas triaged without filter stacking

- `EXTERNAL_IDEA_TRIAGE_DERIVATIVE_CROWDING_V2.md` records the external
  suggestions without changing the active sequence or frozen V1.
- V1 already has stronger causal forms of the proposed core rules: funding-tail
  transition, positive past-only 30-day OI-change percentile, past-only
  seven-day 90th-percentile participation, structural raid-extreme stop, and a
  1.5R net-room gate with 1x/2x/3x reporting.
- Robust z-score, volume/SMA ratio, price/OI quadrant, BTC 4H/D1 state, and
  same-window cluster size may be frozen as descriptive fields before blind
  annotation. None becomes a hard gate or favorable subgroup from the same
  outcomes. BTC and beta vetoes require later separate ablation.
- The 56-bucket study is a 135-symbol admission/capacity audit, not HFT churn;
  $10k is a reference tier, not intended live size. TWAP remains behind
  EXP-0030 because slicing cannot invent book replenishment or erase adverse
  selection.
- The official Binance limit on recent derivatives history validates the
  already-running append-only sidecar. Do not synthesize missing old OI/taker
  data or migrate storage merely for novelty. Parallel work is limited to
  outcome-blind candidate cards; one outcome-bearing challenger per family.

## Latest handoff - derivative descriptive context frozen without authority

- After the 2026-10-01 computer restart, fresh runtime evidence confirmed both
  HTF and derivatives supervisors/workers resumed and their data advanced.
  HTF remains 3/30 genuine confirmations and 2/50 closures with no open trade;
  the derivatives contiguous LIVE suffix was 167/288. Orders remain false.
- The general operational-attention label still reflects preserved historical
  soak warnings, not a current collector outage; current health is true for
  both lanes and no lifecycle observation is overdue.
- `DERIVATIVE_CROWDING_DESCRIPTIVE_CONTEXT_V1.md` freezes five causal,
  observation-only measurements: robust past-only funding z-score, exact
  prior-20-bar volume/SMA ratio, exact one-hour price/OI quadrant, latest
  available BTC 4H/D1 context, and trailing five-minute candidate clustering.
- There is no fixed z/volume gate, BTC veto, portfolio cap, strategy mutation,
  experiment ID, outcome access, or order authority. The module is deliberately
  disconnected from runtime and candidate decisions.
- Verification is 870 passed with four existing FastAPI deprecation warnings
  and no failures. Afterwards continue natural collection; the annotation
  adapter is conditional on the frozen OI/funding/volume/LIVE gates.

## Latest handoff - institutional backlog triaged and maturity review frozen

- `INSTITUTIONAL_IDEA_TRIAGE_V3.md` maps the large proposal batch against
  existing controls so funding, gaps, lookahead, survivorship, latency,
  partial fills, beta, capacity, decay, rate limits, and kill switches are not
  rebuilt or double-counted as new alpha features.
- Immediate addition: an outcome-blind data-maturity/regime-representation
  review before derivative annotation. Calendar completion, data integrity,
  candidate supply, regime scope, and research authority remain independent.
- Later retained work is bounded: sweep/funding timing metadata; one continuous
  ten-symbol microstructure feasibility pilot; then execution, portfolio,
  cross-venue, options, or routing ablations only after base OOS evidence.
- Rejected/deferred for V1: multiplied squeeze score, automatic Kelly risk
  step-up, dynamic CVD exit fitted now, pre-sweep contagion front-running,
  opaque liquidation maps, and selection-triggered L2 capture.
- `DERIVATIVE_DATA_MATURITY_REVIEW_V1.md` labels regime breadth without reading
  outcomes. A narrow valid month limits the claim and requires later unseen-
  regime forward evidence; it does not authorize threshold tuning or block
  forever waiting for every possible regime.
- No strategy/runtime/order code changed. Next is to preserve natural
  collection and later implement the review projection without altering the
  sealed launch manifest or reading annotation outcomes.
- Fresh post-plan checkpoint proof: health is true, SQLite is `ok`, backup is
  verified/fresh, unresolved gaps are zero, latest collection is complete, and
  request telemetry shows 0 HTTP 418/429 and 0 terminal failures. Progress is
  LIVE 169/288, contiguous OI 1,241/8,653, candidate-volume minimum
  1,239/2,017, and funding minimum 18/91. Historical incidents remain visible;
  they do not describe the current collector as failed.

## Latest handoff - executable data-maturity projection is fail-closed

- Added a pure `DERIVATIVE_DATA_MATURITY_REVIEW_V1` evaluator, versioned
  operation config, runner, and deterministic tests. It reads the existing
  readiness checkpoint and metadata-only launch dry run; it does not load
  annotation rows, outcomes, or strategy decisions.
- Collection maturity, data integrity, regime representation, and research
  authority are independent lanes with precedence: integrity, research freeze,
  natural collection, regime availability, then explicit review readiness.
- The projection config cannot bypass the sealed launch contract. Any natural
  OI/funding/volume/LIVE blocker keeps collection incomplete even if projection
  thresholds were accidentally lowered; any other launch blocker becomes a
  research-freeze failure.
- First real result: `COLLECTION_INCOMPLETE`; integrity safe; authority safe;
  regime `NOT_EVALUATED`; OI 1,239/8,653, funding 18/91, volume 1,239/2,017,
  LIVE 13.9167/24 hours. Differences from fresher live counters reflect the
  exact immutable backup cutoff used by the launch dry run, not data loss.
- Annotation/order/runtime authority remains false. Next is to freeze the
  candidate-independent causal regime-summary semantics while collection
  continues, without computing candidate performance by regime.
- Verification is 877 passed with four existing FastAPI deprecation warnings
  and no failures.

## Latest handoff - causal regime-scope summary frozen and implemented

- Added `DERIVATIVE_REGIME_SUMMARY_V1` as an outcome-independent BTCUSDT scope
  descriptor. It reads only the verified immutable sidecar backup and attested
  cutoff; it cannot read strategy candidates, annotation rows, or outcomes.
- A usable UTC day requires all 288 exact closed 5m slots available by cutoff.
  Missing days break the latest contiguous run. Four-hour blocks are exactly
  48 bars; no gap, late fact, or future suffix is bridged.
- Fourteen complete prior days form rolling baselines. Evaluation labels daily
  direction, 4H directional balance, realized variance versus past median, and
  quote-volume participation versus past median. `BROAD` requires 14 evaluated
  days plus preregistered diversity/share/transition checks; otherwise a valid
  period is `NARROW`; fewer than 28 contiguous days is `UNAVAILABLE`.
- First real immutable-backup result is `UNAVAILABLE`: 3 complete contiguous
  days versus 28 required, 1,244 BTC bars read, 398 recovered bars retained,
  and candidate/outcome access false. This is expected early evidence, not a
  collector incident.
- The parent maturity projection intentionally remains `NOT_EVALUATED` while
  natural OI/funding/volume/LIVE gates are incomplete, even though the scope
  artifact exists. No strategy/runtime/order authority changed.
- Verification is 883 passed with four existing FastAPI deprecation warnings
  and no failures.

## Latest checkpoint - maturity evidence is visible in Forward Shadow

- Forward Shadow API, JSON/Markdown checkpoint bundle, and browser dashboard
  now expose derivative data maturity and the independent BTC regime-scope
  preview as a dedicated observation-only panel.
- The projection fails closed on missing, malformed, stale, outcome-reading,
  or authority-unsafe artifacts. Natural collection incompleteness is kept
  distinct from an operational incident; stale regime evidence blocks only
  after collection maturity is complete.
- The panel shows the four natural gates, integrity/research-freeze safety,
  parent regime lane, independent regime preview, contiguous UTC-day scope,
  and the closed annotation/order boundary. It cannot change candidates,
  strategy, runtime, portfolio, execution, paper orders, or real orders.
- Fresh checkpoint: HTF evidence is 3/30 genuine LIVE confirmations and 2/50
  closed forward trades; quote/L1/depth capture is 100% for three eligible
  LIVE confirmations. Derivative maturity remains `COLLECTION_INCOMPLETE`;
  integrity and authority are safe; regime preview is `UNAVAILABLE` at 3/28
  contiguous complete UTC days. This is insufficient evidence, not an edge
  or readiness claim.
- Verification is 885 passed with four existing FastAPI deprecation warnings
  and no failures. Next: preserve natural collection and make the maturity /
  regime evidence refresh durable without modifying pinned collector or
  launch contracts.

## Latest checkpoint - durable derivative research observability refresh

- Added a separate observation-only refresh runner and Windows Scheduled Task;
  the hash-pinned derivatives collector, readiness supervisor, launch builder,
  and frozen manifest were not modified.
- Every six hours the task acquires a single-instance lock, rebuilds the
  immutable-backup BTC regime summary first, then rebuilds the data-maturity
  projection. Each report remains atomically replaceable; a heartbeat and
  append-only event record attest success or failure.
- Forward Shadow now treats a missing, stale, failed, or authority-unsafe
  refresh heartbeat as immediate operational attention. Natural collection
  incompleteness remains a non-incident and cannot be converted into research
  or order authority.
- Real scheduled-task proof: state `Ready`, last result `0`, last run
  2026-10-01 02:34:48 Europe/Istanbul, next run 08:34:48. Refresh heartbeat is
  `COMPLETE`; maturity is fresh `COLLECTION_INCOMPLETE`; the bundle remains
  `COLLECTING_FORWARD_EVIDENCE` without attention from this lane.
- Shadow supervisor remains fresh/monitoring with the child running, no HTTP
  418/429, and real orders false. Forward evidence remains 3/30 genuine LIVE
  confirmations and 2/50 closures. Verification is 889 passed with four
  existing FastAPI warnings and no failures.
- Next ordered parallel research step is the preregistered descriptive
  sweep/funding-timing metadata contract; it must remain disconnected from
  eligibility, ranking, veto, sizing, outcomes, and runtime while natural data
  collection continues.

## Latest checkpoint - causal sweep/funding timing contract

- Added a pure, observation-only event-timing contract for two retained
  derivative-crowding ideas: closed-bar liquidity-sweep travel and exact
  funding-settlement proximity/rate velocity.
- Sweep inputs require a previously confirmed stable level plus distinct
  event/availability timestamps. Outputs are elapsed seconds, overshoot basis
  points, and coarse closed-bar basis points per minute. Five-minute evidence
  is explicitly not presented as millisecond velocity, absorption, queue/fill
  behavior, CVD, or reversal proof.
- Funding timing requires the exact prior five-minute snapshot and the
  exchange-provided next-funding timestamp. Late/current-missing facts,
  continuity gaps, and passed settlement timestamps fail closed.
- The module has no exchange, storage, strategy, risk, portfolio, execution,
  journal, alert, or order dependency. It cannot change eligibility, ranking,
  vetoes, sizing, exits, runtime, paper orders, or real orders. Any later
  decision use requires a separate preregistered ablation after adequate base
  OOS evidence.
- Computer-resume audit on 2026-10-01 detected genuinely stale HTF and
  derivative children. The HTF supervisor initiated one controlled restart,
  restored the 100-symbol market panel to full coverage, and recovered 18
  closed hourly bars per affected symbol. Recovered strategy evaluations are
  correctly not relabelled LIVE; the liveness panel remains under startup
  grace until a new native live hourly close arrives.
- The derivative supervisor was restarted with its scoped recovery script.
  Database quick-check and the newly finalized 427,581,440-byte immutable
  backup passed. The child is fresh and its current cycle is complete, but the
  readiness audit initially recorded 220 missing five-minute panels from the
  host-off interval. The bounded recovery policy repairs one old target (198
  facts across 99 eligible symbols) per live cycle, so this gap is visible and
  recovering rather than silently treated as LIVE; the next audit confirmed
  the count falling to 219. The explicit gap ledger is
  zero, but that does not erase the readiness audit's missing-panel evidence.
  Real-order submission remains false on both lanes.
- Verification is 894 passed with four existing FastAPI deprecation warnings
  and no failures. Next retained research item is only a bounded ten-symbol
  microstructure data-feasibility contract, not full L2 capture or a new
  production filter.

## Latest checkpoint - bounded microstructure pilot contract

- Froze `MICROSTRUCTURE_DATA_FEASIBILITY_PILOT_V1` before writing a collector.
  Its fixed cohort is BTC, ETH, BNB, SOL, XRP, ADA, DOGE, LINK, AVAX, and LTC
  on Binance Spot and USD-M perpetual; rotation or candidate-triggered capture
  is prohibited.
- The research-evidence phase is 48 continuous hours of spot/perp aggregate
  trades, BBO, top-20 partial depth at one second, and perpetual mark price.
  A BTC/ETH 100 ms diff-depth hour is resource/reconstruction stress only and
  cannot enter feature research.
- Every fact must preserve published exchange/trade/update identifiers,
  receive/availability times, clock quality, connection ID, stream name, raw
  payload hash, and point-in-time rules. Missing fields remain explicit.
- Frozen feasibility gates cover 99.5% one-second bucket coverage, timestamp
  completeness, receive-delay sanity, attributed reconnects, unresolved gaps,
  raw/normalized reconciliation, and resource ceilings. Event-stream silence
  is not mislabeled as a gap without sequence/connection evidence.
- Hard safety limits are 20 GiB pilot storage, 8 GiB/day projected growth,
  100 GiB free-disk floor, 2 GiB RSS, 30-second write-queue age, and six
  reconnects/ten minutes. Three consecutive resource breaches stop capture.
- Collector implementation, data collection, phase promotion, candidates,
  outcomes, strategy/portfolio/execution decisions, alerts, and paper/live
  orders are all false. The config hash is
  `1416f4502964478959d39b55026b8fcfb288213291b06a48484de67b8b50579c`.
- Verification is 904 passed with four existing FastAPI warnings. Next is a
  read-only host/resource preflight and explicit review before implementing
  only the two-symbol canary in a separate operational lane.

## Latest checkpoint - host capacity preflight blocks on available RAM

- Added a pure host-capacity evaluator, read-only runner, versioned config, and
  deterministic tests for the microstructure pilot. It hash-verifies and
  validates the frozen pilot config before inspecting host/runtime evidence.
- First real result is `INSUFFICIENT_HOST_CAPACITY`: 16 logical CPUs, 16.95 GB
  total RAM, and 592.56 GB free disk pass, but only 2.31 GB RAM was available
  versus the frozen 4 GiB minimum. Disk margin after all frozen reservations is
  450.48 GB.
- Current Shadow and derivative children were running and fresh, real orders
  false, and HTF strategy liveness had returned to `FRESH`. Derivative
  historical backfill remained active at 207 missing five-minute panels; that
  condition would defer a canary start even after host capacity passes.
- Inspection showed unrelated memory-heavy interactive applications, not the
  trading collectors, dominate current RAM use. Do not terminate user
  processes automatically and do not loosen the preregistered capacity gate.
- No live source probe, collector implementation, data capture, database,
  scheduled task, strategy decision, or order authority was added. Next is to
  rerun the identical preflight after the user closes memory-heavy applications;
  only a pass permits review of BTC/ETH canary implementation.
- The 2026-10-02 rerun remains `INSUFFICIENT_HOST_CAPACITY`, but available RAM
  improved from 2.31 GB to 3,538,636,800 bytes. This is still 756,330,496 bytes
  below the frozen 4 GiB gate. CPU/disk/runtime checks pass; HTF market and
  strategy panels are both fresh. Derivative backfill advanced from 207 to 195
  missing panels. Do not implement or start the canary until both the unchanged
  RAM gate passes and the backfill deferral clears.

## Latest checkpoint - paid VPS migration package prepared

- Prepared, but did not execute, the Ubuntu VPS migration boundary. The
  recommended host is now 4 vCPU, 8 GiB RAM, and 200 GB usable NVMe minimum
  (256 GB preferred). The earlier 75-100 GB suggestion supports the core
  collectors but cannot satisfy the frozen microstructure pilot's combined
  free-space reservation; do not weaken that gate.
- Added hardened systemd units for the existing observation-only Forward
  Shadow and derivatives supervisors plus the six-hour read-only research
  observability timer. `KillMode=control-group` prevents supervised children
  from surviving a service stop. Mutable access is limited to `data/` and
  `artifacts/`; no secret or order service was added.
- The migration runbook requires exact-revision tests, a 48-hour non-canonical
  staging comparison, verified cold cutover, native-LIVE proof, seven-day
  rollback retention, encrypted off-host backups, and an external dead-man.
  Divergent SQLite databases must never be merged ad hoc.
- This checkpoint changes no current Windows task, collector, strategy,
  baseline, annotation authority, paper order, Telegram, or real-order state.
  Continue current collection while waiting for the VPS; run the existing
  host preflight on the purchased host before microstructure implementation.
- Verification is 916 passed with four existing FastAPI deprecation warnings.
  At inspection, both current supervisors were running, HTF coverage was
  100/100 and fresh, the derivative cycle was complete with zero explicit
  unresolved gaps and no 418/429 response, and historical recovery had
  advanced to 189 missing five-minute panels. Real orders remain false.

## Latest checkpoint - VPS admission is fail-closed before installation

- Added a versioned, read-only VPS admission policy, pure evaluator, runner,
  and deterministic tests. It checks Ubuntu 24.04 x86_64, UTC/NTP, 4 logical
  CPUs, 8 GiB total and 4 GiB available RAM, 150 GiB free disk, Python 3.12+,
  exact clean `main == origin/main`, and every required service/config path.
- `READY_FOR_STAGING_INSTALL_REVIEW` is review-only. Installation, service
  start, data migration, strategy changes, paper orders, and real orders remain
  false. Any authority expansion wins precedence and returns
  `AUTHORITY_UNSAFE`; platform, capacity, and software drift fail separately.
- A real local invocation correctly returned `PLATFORM_BLOCKED` on Windows
  while showing capacity safe; it did not install or start anything. Run the
  same audit on the purchased Ubuntu host before staging installation.
- Full verification is 932 passed with four existing FastAPI warnings. Runtime
  remained fresh and observation-only at the preceding inspection; derivative
  recovery had advanced to 186 missing panels and LIVE suffix 35/288.

## Latest checkpoint - VPS staging install plan is hash-pinned and non-mutating

- Added a versioned read-only staging-plan policy, pure evaluator, runner, and
  deterministic tests. It requires a fresh successful VPS admission report,
  the exact same clean `main == origin/main` revision, an exact four-unit
  source set, unique `/etc/systemd/system` targets, fixed `0644` modes, and a
  valid SHA-256 for every source unit.
- The plan output can reach only `READY_FOR_EXPLICIT_INSTALL_REVIEW`; it never
  copies files, creates users/directories, reloads systemd, starts services,
  migrates data, changes strategy, or enables paper/real orders. Runtime
  authority flags are evaluated separately from the frozen policy, and any
  expansion returns `AUTHORITY_UNSAFE` before other blockers.
- A real local run correctly produced `ADMISSION_BLOCKED` from the Windows
  `PLATFORM_BLOCKED` admission report while still proving the four source
  hashes. No `/etc` write or service action occurred.
- Full verification is 944 passed with four existing FastAPI warnings. Current
  supervisors remain fresh, derivative failure count is zero, real orders are
  false, and the latest readiness evidence remains 186 missing panels with a
  35/288 LIVE suffix.

## Latest checkpoint - 48-hour VPS comparison gate frozen before evidence

- Added a versioned, read-only local/VPS staging-comparison policy, pure
  evaluator, runner, and deterministic tests before any VPS evidence exists.
  It requires two distinct hosts on the exact same revision and UTC window,
  exactly 48 native-LIVE HTF market panels, 48 native-LIVE strategy panels,
  and 576 native-LIVE five-minute derivative panels on each host. Recovered
  panels cannot satisfy the window.
- Every family must use the exact expected UTC timestamp sequence and matching
  SHA-256 semantic digests with zero mismatches. Both hosts must be fresh, have
  `quick_check=ok`, verified backup, zero unresolved gaps, zero 418/429 and
  terminal failures, at most two seconds absolute clock offset, exact
  100-symbol HTF and 99-symbol derivative membership, and false order/strategy
  mutation authority.
- `READY_FOR_CUTOVER_REVIEW` remains review-only. It does not stop the local
  host, change the canonical writer, migrate data, or enable paper/real orders.
  Missing evidence fails as `EVIDENCE_INVALID`; the first real local run did so
  because no VPS evidence exists yet.
- Full verification is 960 passed with four existing FastAPI warnings. Current
  supervisors remain fresh, derivative failures are zero, orders are false,
  and latest readiness is 183 missing panels with 38/288 LIVE suffix.

## Latest checkpoint - deterministic staging evidence exporter

- Added `configs/operations/vps_staging_evidence_v1.json`, a pure builder, a
  read-only CLI adapter, and tests. Evidence is tied to the frozen EXP-0022C
  cohort, exact Git revision, distinct role/host identity, and one exact
  UTC-hour-aligned 48-hour window.
- Every one of the 48 HTF market and strategy panels must contain the exact 100
  symbols. Every one of the 576 derivative panels must contain the exact 99
  eligible symbols in both kline and shifted OI facts. Only `LIVE` rows qualify;
  duplicates, gaps, unexpected symbols, and `RECOVERED` facts fail closed.
- Semantic SHA-256 values exclude host-specific arrival time, paths, and PIDs.
  Health separately attests fresh lanes, both SQLite quick checks, verified
  backup files/hashes, unresolved gaps, request failures, clock offset, and
  observation-only authority.
- The real local smoke window spanning the computer-off interval returned
  `EVIDENCE_EXPORT_BLOCKED` with reason `htf_market contains non-LIVE
  provenance`, which is the intended behavior. It did not mutate either
  database or runtime service and did not grant canonical/cutover/order power.
- Verification is **981 passed**, four existing warnings. The next safe VPS
  preparation step is a preregistered start attestation/append-only staging
  ledger. It must anchor revision, role, window, baseline counters, and process
  continuity before a future 48-hour run; it is not permission to begin a VPS
  staging window yet.

## Latest checkpoint - immutable staging start and continuity gate

- Added a versioned read-only staging-window policy, pure attestation/ledger/
  continuity rules, CLI, and deterministic tests. A start is valid only during
  the final 15 minutes before an exact UTC-hour boundary, with all three lanes
  fresh and all strategy/paper/real-order authority false.
- The start attestation hash-binds the exact 48-hour window, full Git revision,
  role and host ID, heartbeat times, supervisor/child PIDs, restart counts,
  request counters, and data watermarks. The role-specific JSONL ledger uses
  contiguous sequence numbers and predecessor hashes; start files use
  exclusive creation and cannot be overwritten.
- The final exporter now refuses to operate without its matching attestation.
  It requires unchanged process identities and restart counts plus monotonic
  counters, then reports only window deltas for HTTP 418/429 and terminal
  failures. The comparison gate also requires the resulting continuity fields,
  preventing hand-built evidence from bypassing the exporter.
- No actual window was started because the VPS does not exist yet. Current
  Windows collection remains canonical and untouched; this checkpoint grants
  no install, stop, migration, strategy, annotation, paper-order, or live-order
  authority. Verification is **1000 passed**, four existing warnings.
- Next safe preparation: a paired-host readiness plan must prove matching
  revision, distinct host identities, and one shared future UTC boundary before
  either side writes an immutable start record. It remains planning-only until
  the purchased VPS passes admission and staging installation review.

## Latest checkpoint - paired-host staging readiness is enforced

- Added `vps_staging_pair_v1.json`, pure proposal/pair validation, host-proposal
  and pair-plan CLIs, and deterministic tests. Proposals are replaceable and
  observation-only; they are not start attestations and grant no service/order
  power.
- Both hosts must propose within the final 15 minutes before one exact UTC-hour
  boundary. The paired plan must be assembled within two minutes and requires
  distinct host IDs, identical clean `main == origin/main` revisions, the same
  48-hour window, fresh safe runtime baselines, and no pre-existing immutable
  attestation.
- The actual start command now consumes the same hash-bound pair plan and fails
  before writing if role, host ID, revision, or boundary differs. A review-ready
  pair plan still has `start_attestations_authorized=false`; running the start
  command is a separate explicit operation on each reviewed host.
- The current real runner returned `PROPOSAL_MISSING_OR_INVALID` because the
  local and VPS proposals are absent. No staging window, ledger, service action,
  migration, or order authority was created. Verification is **1014 passed**,
  four existing warnings.
- Next safe parallel work is a prepared-only staging-install execution
  checklist. It must consume the existing host admission and hash-pinned install
  plan, print exact reviewed commands, and remain non-executing until the user
  has a purchased VPS and explicitly approves installation.

## Latest checkpoint - non-executing VPS install checklist

- Added `vps_staging_execution_checklist_v1.json`, a pure builder, CLI, and
  deterministic tests. It accepts only a fresh review-ready install plan and
  independently checks the plan file hash, current full Git revision, all four
  systemd unit hashes, fixed `/opt/ict-futures-intelligence` root, and safe
  service-user syntax.
- Commands are data (`argv` arrays), not shell strings. Every command remains
  `executed=false`; the tool calls no installer, user manager, filesystem
  mutator, systemd command, or service. Blocked input yields an empty list.
- Enable/start, database copy, secrets, delete, and rollback operations are
  outside this checklist. Installation, daemon reload, migration, strategy,
  paper-order, and live-order authority all remain false.
- Real local proof returned `INSTALL_PLAN_BLOCKED`, zero commands: Windows
  admission is invalid for VPS use, the plan is stale, and its pinned revision
  differs from current HEAD. The four source hashes remain unchanged. Full
  verification is **1026 passed**, four existing warnings.
- Next safe checkpoint may freeze a separate prepared-only service activation
  and rollback review order. It must contain no executor and cannot be used
  until the VPS passes admission, installation is explicitly approved, and
  post-install unit verification succeeds.

## Latest checkpoint - non-executing VPS activation/rollback review

- The staging service activation contract is now separately preregistered. It
  requires a fresh execution checklist and a hash-bound installation
  attestation proving the exact revision, all four unit hashes, systemd unit
  verification, daemon reload, and inactive/disabled initial service state.
- Even a fully ready result only renders structured `argv` with
  `executed=false`. It grants no authority and invokes no process. Activation
  order is derivatives, Forward Shadow, then observability timer; rollback is
  the exact reverse and never deletes data. The timer-driven observability
  service is installed but not directly enabled.
- The real local report is correctly `CHECKLIST_BLOCKED`, with zero activation
  and zero rollback commands because no VPS installation attestation exists
  and the older blocked checklist is stale/revision-mismatched. No local or VPS
  service, canonical role, database, strategy decision, or order authority was
  changed.
- Full verification is **1039 passed**, with four existing FastAPI deprecation
  warnings and no failures.
- Next safe checkpoint is a read-only post-install attestation
  collector/validator. It must fail closed off Ubuntu/systemd or without exact
  installed hashes, and it must remain incapable of installation, daemon
  reload, start/enable/stop/disable, migration, or trading mutation.

## Latest checkpoint - read-only VPS post-install attestation

- A new policy/evaluator/CLI observes the installed staging state without
  mutating it. It pins the fresh execution-checklist hash, exact Git revision,
  and all four unit-file hashes, then permits only unit verification and
  read-only systemd state queries.
- `INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW` requires
  `systemd-analyze verify` success, `NeedDaemonReload=no`, and derivatives,
  Forward Shadow, and the observability timer all inactive and disabled. The
  oneshot observability service is hash-verified but not directly activated.
- The activation review was corrected to consume the observable
  `manager_reload_required=false` state instead of asserting that a historical
  daemon-reload command was performed. No mutating command is introduced.
- Real Windows proof is correctly `PLATFORM_BLOCKED`; the four VPS targets are
  absent, the execution checklist is blocked/stale/revision-mismatched, and
  installation remains false. No runtime or trading authority changed.
- Full verification is **1053 passed**, with four existing FastAPI deprecation
  warnings and no failures.
- One useful offline VPS contract remains: read-only post-activation health
  acceptance. After that, installation/activation/comparison work requires the
  purchased VPS and explicit user approvals; do not create speculative layers
  merely to stay busy.

## Latest checkpoint - read-only VPS post-activation acceptance

- The final offline staging-health contract now binds the post-install
  attestation and activation-review hashes to the exact Git revision. It
  requires the three intended units active/enabled, all three runtime panels
  fresh, read-only SQLite quick checks `ok`, and mutation/order flags false.
- The runner is observation-only (`systemctl is-active/is-enabled`, heartbeat
  reads, and SQLite read-only quick checks). A ready result still grants no
  staging-window, cutover, migration, local-stop, strategy, paper, or real-order
  authority.
- Real Windows proof is correctly `PLATFORM_BLOCKED`; current Windows
  shadow/strategy/derivatives health is fresh and both databases are healthy,
  but there is no Linux service state or valid VPS prerequisite chain.
- Full verification is **1065 passed**, with the four known FastAPI lifecycle
  deprecation warnings and no failures.
- Offline VPS-preparation code is now complete. The remaining immediately
  actionable, data-independent queue is deliberately small: (1) migrate the
  web API from deprecated FastAPI `on_event` hooks to lifespan without behavior
  change; (2) run one consolidated deployment/authority/rollback contract
  audit. Passive sample growth and VPS-required operations are separate lanes.

## Latest checkpoint - FastAPI lifespan migration

- `create_app` now uses a FastAPI lifespan context instead of deprecated event
  decorators. It preserves the existing single runner-task start and
  cancellation/await shutdown semantics; runner-free read-only use remains a
  no-op.
- New tests exercise both lifecycle branches. Full verification is **1067
  passed** while treating `DeprecationWarning` as an error, so the prior four
  FastAPI warnings are eliminated rather than ignored.
- No route, report, journal, runtime collector, strategy decision, notification,
  or order authority changed. One immediate data-independent task remains: a
  consolidated end-to-end deployment/authority/rollback contract audit.

## Standalone TradingView aid - isolated from project decisions

- At the user's request, `tools/tradingview/HTF_RSI_OB_ENTRY_ASSISTANT.pine`
  was added as an independent discretionary charting aid with its own README.
- It uses confirmed D1/4H regular RSI divergence as context, a confirmed 4H
  displacement-derived Order Block as location, and a chart-timeframe sweep,
  MSS, FVG, and minimum structural R:R as the entry-plan sequence.
- Higher-timeframe requests use previous closed source bars, pivot signals are
  published only when confirmed, and entry plans are alerts rather than orders.
  It has no strategy, baseline, Forward Shadow, paper, live, or order authority.
- Repository diff validation passed. Pine Editor compilation and Bar Replay
  visual validation remain required before personal alert use; no performance
  or profitability evidence exists.
- Follow-up review rejected blanket 500-object limits because this build uses
  `plot`/`fill`, not `box.new`/`line.new`. Any future object history requires a
  bounded queue with explicit deletion. It also retained the documented Pine
  v6 `[1] + lookahead_on` HTF pattern; an offset plus `lookahead_off` wrapper
  does not provide the same historical/realtime publication behavior.
- First real chart feedback exposed a presentation defect, not a signal defect:
  distant still-valid OB plots could compress the candle scale and default
  table text could disappear on a dark theme. Version 1.1 now uses
  `scale.none`, defaults to context-matching OBs within six confirmed 4H ATRs,
  and renders an explicit high-contrast diagnostic table with divergence ages,
  OB proximity, current state, and the next missing condition.
- Version 1.2 adds only discretionary visualization: the two latest confirmed
  chart-timeframe swing highs/lows form glow-backed, right-extended trendlines;
  setup transitions print once on their event candles as WATCH, ARMED, SWEEP,
  PLAN, or RR VETO. The table replaces its setup row with causal swing-trend
  classification. These visuals do not change eligibility, alerts, execution,
  Forward Shadow, research evidence, or order authority.
- User chart review correctly rejected v1.2's two-pivot 15m/glow treatment as
  noisy and amateur. Version 2.0 replaces it rather than tuning it: only the
  latest confirmed 4H swing-low support and swing-high resistance are drawn at
  their real HTF event times, and confirmed 4H projection breaks remove them.
  Glow, context shading, WATCH labels, and candle recoloring were removed;
  candle labels are limited to ARMED, SWEEP, PLAN, and ENTRY. This remains an
  unvalidated discretionary visualization with no research/runtime authority.
- The user then rejected the entire RSI/OB assistant direction. It is retained
  only as development history and explicitly retired. A clean independent
  replacement now exists at `tools/tradingview/PRO_SCALPER_SUITE_V1.pine`:
  confirmed prior-closed 1H EMA regime, 5m EMA/VWAP pullback, liquidity sweep
  and reclaim, displacement/MSS, relative volume, ATR-bounded structural stop,
  modeled-cost net-R gate, duplicate cooldown, bounded risk/reward drawings,
  and closed-bar alerts. It is not compiled or visually accepted in TradingView
  yet and has no profitability, research-baseline, runtime, or order authority.
- First Pro Scalper chart feedback found two concrete UX defects: `scale.none`
  made the overlay feel detached during pan/zoom, and reward/risk boxes did not
  identify an executable entry. Version 1.1 uses the main chart price scale and
  anchors every plan to its signal bar. It adds an explicit entry model
  (default closed displacement-body 50% retest; optional signal close), yellow
  dashed ENTRY, red SL, green TP lines and price labels, plus the same exact
  levels in the dashboard. A setup is not a fill; the default is pending.

## Latest checkpoint - consolidated VPS operational contract audit

- Nine versioned staging policies are now evaluated as one read-only graph by
  `run_vps_operational_contract_audit.py`. Thirteen checks cover artifact/hash
  links, exact policy identities, unit sets, activation and reverse rollback,
  48-hour panel math, universes, database paths, and fail-closed authorities.
- The audit exposed a real bypass: the VPS host proposal did not depend on the
  post-activation health result. It now requires a fresh exact-revision report,
  records its SHA-256, and carries that proof into the pair plan. Local
  canonical proposals mark the VPS-only proof not applicable.
- The post-install observer now accepts only explicit `yes`/`no` output for
  `NeedDaemonReload`; blank, failed, or unknown output blocks. Pair validation
  also rechecks health age/readiness structure rather than trusting `safe`.
- The real audit is `PASS`: 13/13 checks, zero blockers, no runtime mutation or
  new authority. Full verification is **1078 passed** with deprecation warnings
  promoted to errors. Offline VPS orchestration preparation is complete. Future
  active work must be driven by a real VPS, a completed evidence gate, or a
  concrete reliability defect—not by adding speculative layers.

## Latest checkpoint - Professional Scalper Phase 5 evidence tracker

- The user runtime-validated Phase 4.7B on an ordinary loaded TradingView chart:
  235 Setup A anchor checks and 117 directional checks completed with every
  reported failure counter at zero. This establishes contract/runtime evidence,
  not profitability or edge.
- The single authoritative Pine source now contains a downstream Phase 5
  research ledger. Every concurrency-selected A/B plan is recorded once with
  frozen plan geometry, quality, votes, regime/volatility context, target ID,
  and setup timestamps. Duplicate IDs and immutable-field drift have explicit
  failure counters.
- Independent outcome observation begins on the next completed 5m bar. Target,
  stop, same-bar ambiguous, and 48-bar research-horizon expiry remain separate;
  no OHLC intrabar order or exchange fill is invented. Multiple pending plans
  are evaluated independently and removed in reverse index order.
- Cumulative A/B, direction, quality, funnel, terminal-reason and R:R summaries
  are one-pass statistics. Strict views exclude ambiguous outcomes; pessimistic
  views preserve the stored ambiguity but treat it as -1R only in sensitivity
  math. The table and Data Window explicitly describe loaded-history research,
  not realized PnL.
- The research input, accounting, table, exports and tests have no path into
  strategy state, target selection, concurrency, actionable booleans or alerts.
  No thresholds, cost assumptions or setup definitions changed.
- Verification is **45 focused Pine-contract tests and 1,123 full repository
  tests passing**. Static Pine v6 checks are clean; a real TradingView compile
  and normal-chart Phase 5 counter review remain required.

## Latest checkpoint - Phase 5E real Pine golden evidence

- The first real no-Premium Pine Log fixture is complete: schema 1.3.0,
  BINANCE:BTCUSDT.P 5m, 190 contiguous bars, one BEGIN/PARAMS/END, 190 logged,
  zero overflow, and frozen configuration fingerprint match. Original user
  evidence is preserved byte-for-byte in ignored `research_output/phase5e/`.
- Public Binance USD-M 5m data exactly matches all 190 TradingView OHLCV
  checkpoints. The independent engine runs from the Pine-loaded first-bar
  origin (6,299 warm-up bars), so feed mismatch and arbitrary cold start do not
  explain the observed divergence.
- Classification is **REAL_PINE_PARITY_FAIL**. Primitive fields match;
  first-bar pivot acceptance export pulses, historical accepted-anchor counts,
  and Setup B frozen range identity do not. Pine's conditional range
  `ta.highest`/`ta.lowest` history is a candidate authoritative-contract issue,
  not something to repair silently. No plans or outcomes occurred in this
  bounded fixture, so those layers remain unexercised.
- No strategy defaults, authoritative Pine behavior, or Python engine logic
  changed in the validation run. Broad empirical strategy research remains
  blocked. Focused bridge tests 17/17 and full tests 1,253/1,253 pass.
  Full evidence and root-cause cautions are in
  `docs/PRO_SCALPER_PHASE5E_REAL_PARITY.md`.

## Latest checkpoint - Phase 5.1 Pine main-body refactor

- TradingView returned confirmed compiler error CE10295 after Phase 5. The
  source had 322 table-cell calls expanded through global `barstate.islast`
  blocks, making presentation code part of Pine's compiled main body.
- All five existing dashboards now render through one presentation-only helper
  receiving their table IDs. The helper reads analytical state, mutates only
  table objects, contains no scalar reassignment, alert or plot primitive, and
  preserves every displayed value. Required table allocation and the single
  render call remain global.
- The estimated main-body executable count fell from 1,886 to 1,502 (-384);
  main-body `table.cell` calls fell from 322 to zero. Phase 5 accounting,
  Phase 4.7B audit logic, trading decisions, plots and alerts are byte-for-byte
  unchanged outside the wrapper boundary.
- Focused verification is **46/46** and the full suite is **1,124/1,124**.
  Static syntax/resource checks are clean. No local Pine compiler exists, so
  TradingView compilation remains the required proof that CE10295 is cleared.

## Latest checkpoint - Phase 5.2 Pine external-element refactor

- The real TradingView compiler accepted the Phase 5.1 main-body direction but
  rejected its monolithic renderer with CE10116: 360 external elements against
  Pine's 254 hard limit.
- The monolith is removed. Eight presentation-only helpers now independently
  render the main dashboard, diagnostic structure, diagnostic A, diagnostic B,
  directional transition, Phase 4.7B audit, Phase 5 summary, and Phase 5 detail
  sections. Global scope contains only the eight last-bar calls.
- Conservative typed external-element estimates, including a safety margin,
  range from 44 to 107. A source-level guard fails above 180 and separately
  prevents any table-cell call returning to the main body.
- All 322 table cells and displayed values remain. Render helpers contain no
  global scalar reassignment, alerts or plots; the obsolete monolith has zero
  references. Trading/research/audit semantics are unchanged.
- Verification is **47/47 focused** and **1,125/1,125 full** tests. Static Pine
  checks are clean; real TradingView compilation remains the acceptance gate.

## Latest checkpoint - Phase 5.3 zero-plan bottleneck audit

- The user confirmed the Phase 5.2 source compiles in TradingView; CE10295 and
  CE10116 are closed by real compiler evidence. BTCUSDT 5m loaded history
  showed zero plans despite Setup A progressing 101 created -> 64 pullbacks ->
  42 armed. Phase 4.7B remained clean with 318 anchor checks and every failure
  counter at zero. Exact Setup B funnel counts were not supplied.
- No source-order defect was found between candidate construction, concurrency,
  authoritative selected event, immutable plan freeze, chart/alert event,
  Phase 5 registration, and later lifecycle reset. Phase 5.3 therefore adds a
  downstream observer rather than changing the trading contract.
- Unique-identity A/B funnels now expose trigger/retest confirmation, stop,
  target, gross geometry, evaluated and passing net R:R, candidate, selected,
  issued, and registered stages. Registration parity failures, one-shot terminal
  reasons, R:R buckets/statistics, geometry subreasons, and latest deepest
  candidate snapshots are shown in the existing Phase 5 table.
- Compiler guards remain bounded: zero global table cells, approximate main
  body 1,657 <= 1,700, maximum renderer external estimate 107 (Phase 5.3 is
  97), two requests, and eleven alerts. Focused tests are **59/59** and the full
  suite is **1,137/1,137**. Static verification is clean; TradingView compilation
  and returned Phase 5.3 counters are the next evidence gate. The optional
  display-mode selector was deferred to avoid unnecessary compiler-surface
  change; existing display toggles remain unchanged.
