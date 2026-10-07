# Restart Handoff

## Latest checkpoint - Professional Scalper Phase 5F contract adjudication

- Phase 5E evidence is immutable; original/normalized/OHLCV/parity-report
  SHA-256 hashes rechecked 4/4. Phase 3 §10 confirms Setup B freezes the
  current completed decision bar plus eleven predecessors. The exact 12 bars
  at 2026-10-05 21:00 UTC yield RH 85837.2 / RL 85604.1, matching Python.
  Pine's logged 85785.9 / 84522.1 is impossible in that window; 84522.1 is
  the low of a bar 733 intervals earlier. Pine called history-dependent
  `ta.highest/lowest` conditionally inside B creation. Their global per-bar
  evaluation is a surgical **Pine contract bug fix**; no B gate/default/TTL
  changed. Exact earlier Pine call timestamps are not in the old log.
- First-bar pivot export pulses contradicted `new15Publication=0`; they now
  latch the real pivot-acceptance branches. A creation-bar target-consumed
  terminal now logs `NONE` rather than a stale prior A ID. Both are read-only
  export fixes. Accepted high/low counts remain Python+1 over the old window;
  the first differing pre-window pivot is not observable, so no counter/engine
  fix was made. B WATCH inert direction/target snapshots also remain open.
- Focused Pine contract tests 66/66 and full repository tests 1,256/1,256
  pass. Static main-body estimate 1,694 <= 1,700, 38 plots, 11 alerts,
  2 HTF requests, zero global table cells; actual compiled-token and
  TradingView runtime status are **not** known for this revision. Recompile
  real Pine, export a **new** bounded golden log, and re-run parity. The old
  Phase 5E log cannot certify the changed Pine. Broad research remains blocked.
  See `docs/PRO_SCALPER_PHASE5F_CONTRACT_ADJUDICATION.md`.

## Latest checkpoint - Professional Scalper Phase 5E real golden parity

- User supplied a real schema 1.3.0 TradingView Pine Log CSV. The original is
  preserved unchanged in ignored `research_output/phase5e/`; the Turkish CSV
  wrapper is normalized automatically. All 190 sequenced bars, BEGIN/PARAMS/END,
  frozen config fingerprint, window count and overflow checks pass.
- Exact public Binance USD-M BTCUSDT 5m data from 2026-09-14 00:00 UTC through
  the comparison/outcome range was obtained. All 190 Pine OHLCV checkpoints
  match Binance exactly. Feed equivalence passes; the Python engine was then
  run unmodified with the Pine-loaded first-bar index as warm-up origin.
- **REAL_PINE_PARITY_FAIL**: primitives 2,090/2,090 match, structure has 2
  first-bar pivot-pulse mismatches, state has 380 accepted-count mismatches,
  setups have 274 mismatches. Plan and outcome layers have zero observations
  and are not claimed as passing. First pivot pulse contradicts the Pine
  `new15Publication` gate and appears to be a first-call export artifact.
  Setup B's first frozen range differs materially from the exact 12-bar OHLCV
  window; conditional Pine `ta.highest`/`ta.lowest` calls are a candidate cause,
  not a fix made here. See `docs/PRO_SCALPER_PHASE5E_REAL_PARITY.md`.
- No Pine strategy or Python engine trading logic changed. Broad research and
  performance conclusions remain blocked until a separate controlled parity
  correction and a real plan/outcome fixture pass. Focused bridge tests 17/17,
  full repository tests 1,253/1,253, Python/JSON static checks and diff check
  pass.

## Latest checkpoint - Professional Scalper Phase 5D.4 Pine Log heartbeat

- User confirms Phase 5D.3 compiles in real TradingView (CE10117 resolved),
  but Pine Logs shows no messages despite `LOG`, BTCUSDT perpetual 5m and
  several tested historical windows. No source-level runtime gate failure is
  proven; `f_emitParityWindow` is called globally, while its BEGIN record is
  window-gated.
- Phase 5D.4 adds exactly two last-historical-bar diagnostic `log.warning`
  records, `P5D_HEARTBEAT` and `P5D_GATE`, plus a read-only count of confirmed
  bars inside the requested input window. Heartbeat does not depend on LOG,
  timeframe, debug, setup, plan or window gates. Corrected only the misleading
  input labels from `UTC` to `chart TZ`; defaults still carry explicit +0000.
- Trading core, `request.security` calls, 11 alerts, 38 plots, setup/research
  semantics, schema 1.3.0 and Python bridge are unchanged. Focused tests: 79
  passed; full suite: 1,252 passed. Current source still needs REAL TradingView
  compile and runtime logs before diagnosing the root cause or starting parity.

## Latest checkpoint - Professional Scalper Phase 5D.3 compiler-token refactor

- User-confirmed TradingView error: CE10117, 103,661 compiled tokens / 100,256
  maximum on Phase 5D.2 (`b18c528`). No TradingView compilation of the new
  revision has occurred yet; do not call CE10117 resolved.
- Current authoritative Pine keeps `OFF`/`LOG` only. Twelve obsolete Premium
  Data Window slots and legacy Pine `P5D_META` were removed. LOG schema 1.3.0
  combines STRUCTURE and ACTIVE into one record, four sequenced records per bar.
  Python derives the redundant aliases and rejects old 1.2.0 logs. The user
  still supplies one bounded `pine.log`; all six parity layers and feed gate
  remain mandatory. Legacy CSV import code is preserved for old evidence only.
- All 390 table-cell calls were argument-preservingly moved through one
  presentation-only cell helper; this changes neither table values nor trading.
  Source-level comparison confirms the authoritative core, both HTF requests,
  all eleven alerts, and every table-cell argument unchanged. Static lexical
  proxy fell 38,618 -> 34,638 (10.3%); 1,680 main statements, 38 plots,
  11 alerts, two HTF requests, zero global table cells. Proxy is not Pine's
  compiled-token count. Next action: user recompiles and returns the exact
  result/error; only then collect Pine Logs. Full repository verification is
  1,251 passed, zero failed. No broad backtest or optimization.

## Latest checkpoint - Professional Scalper Phase 5D.2 no-Premium parity

- One-file `pine.log` workflow is implemented. Set the authoritative Pine's
  parity mode to `LOG`, choose a past UTC window of at most 200 completed 5m
  bars, then copy all P5D Pine Logs. BEGIN/PARAMS/END and five sequenced
  snapshots per bar make truncation and changed input defaults observable.
- The one-command runner fetches/cache-hashes public Binance USD-M OHLCV from
  the exact Pine-loaded first bar through 48 outcome bars after the window,
  tests every logged OHLCV bar against TradingView, and only then runs the
  unchanged Phase 5C engine and six-layer comparator. A local exact-feed CSV
  remains an offline fallback. See `docs/PHASE5D_NO_PREMIUM_PARITY_GUIDE.md`.
- Full repository tests: **1,250 passed**. Pine static budget: 1,691 estimated
  main statements, 50 plots, 11 alerts, two HTF requests. No real Pine compiler
  was available for this revision. Require fresh TradingView compilation and
  actual `pine.log` before any real-parity or performance claim.

## Latest checkpoint - Professional Scalper Phase 5D real Pine export

- The authoritative Pine source has a minimal observation-only parity export:
  twelve hidden Data Window slots multiplex six pages plus sparse exact-ID
  `P5D_*` Pine log records. Default is `OFF`; no setup, threshold, plan,
  outcome, alert, or authoritative event boolean changed.
- The Python golden importer requires the same venue/feed OHLCV, exact Pine
  ticker ID and mintick, all six page CSVs, Pine log, SHA-256-bound fixture
  files, and at least 750 complete warm-up bars before comparison.
- The comparator covers primitives, HTF/structure/active levels, state, setup
  pulses and IDs, immutable plans/cost geometry, and X+1 outcomes. It reports
  `REAL_PINE_PARITY_INCOMPLETE` for absent evidence and cannot emit PASS unless
  every required layer and a terminal plan outcome are present.
- Static safeguards: estimated Pine main body 1,679 <= 1,700; 50 plots + 11
  alerts <= 64; two unchanged HTF requests; zero global table cells; renderer
  external-element maximum remains 107 <= 180. Full test count should be 1,236
  after final re-run. TradingView compilation is still required, followed by
  the exact six-page/log/OHLCV procedure in
  `docs/PRO_SCALPER_PHASE5C_OFFLINE_HARNESS.md`.
- Do not run broad 2024-2026 research until the resulting real fixture reaches
  `REAL_PINE_PARITY_PASS`.

## Latest checkpoint - Professional Scalper Phase 5C offline harness

- Added an independent sequential Python research engine under
  `src/research/scalper/` plus the frozen machine-readable manifest
  `configs/pro_scalper_phase5c_v1.json`. The authoritative Pine file was not
  modified.
- The engine models completed 5m decisions, delayed 15m/1H publication,
  confirmed pivots, one-use BOS levels, directional hysteresis, Setup A/B,
  frozen cost-adjusted plans, concurrency, X+1 outcomes, and deterministic
  event/funnel/terminal ledgers.
- Frozen config fingerprint:
  `edb17e7676021e7e6b71951a4e4db2efbcc898c8ffbcfc9b04a550e1806a2e33`.
- Local CSV is the only implemented provider; it requires UTC-aligned,
  contiguous canonical 5m OHLCV and explicit per-symbol tick sizes. It never
  downloads or forward-fills data.
- Phase 5C focused verification is 79 tests; the complete repository suite is
  1,216 tests. Real TradingView golden CSVs are
  not yet available, so status is `REAL_PINE_PARITY_PENDING`. Do not present
  broad historical results as validated evidence until IDs, timing, states,
  setups, plans, geometry and outcomes match real Pine bar for bar.
- Next action: export the documented real Pine golden series/events/plans/
  outcomes schema for one exact TradingView symbol and interval, then run
  `scripts/compare_pine_python.py` at every parity layer.

## Latest checkpoint - Professional Scalper Phase 4.7B

- Added a DEBUG-only historical self-audit to the authoritative Pine file for
  users without Bar Replay. It independently reconstructs Setup A anchor and
  trigger causality and audits directional BOS ordering/publication uniqueness.
- Inspect the top-left `PHASE 4.7B SELF-AUDIT` table on an ordinary BTCUSDT 5m
  historical chart. Anchor, same-bar, trigger-parity, duplicate-BOS,
  invalid-order, duplicate-HTF, and directional failure counters must be zero.
- Trading logic is byte-preserved apart from one read-only resumption-event
  observation flag. Full verification is 1103 passing tests. TradingView must
  still compile and execute this revision on normal loaded history.

## Latest checkpoint - Professional Scalper Phase 4.7

- The standalone Pine source remains
  `tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine`; the main ICT
  project/runtime was not changed.
- Phase 4.7 fixed Setup A's Phase 3 resumption-anchor mismatch by accumulating
  the causal high/low from pullback start through the preceding trigger bar.
  It also stores Setup B's frozen range ATR and adds read-only transition
  evidence for Replay auditing.
- No threshold, setup family, cost assumption, target rule, TTL, quality rule,
  concurrency rule or order authority changed. Verification is 1099 passing
  tests; TradingView compilation and Replay remain the next validation gate.

## Latest handoff - Professional Scalper Phase 4.6 diagnostics only

- Phase 4.5 compiled successfully in TradingView on BTCUSDT 5m. Phase 4.6 was
  then implemented solely to explain why A/B opportunities wait or terminate.
- DEBUG now exposes directional structure internals, gate booleans/raw values,
  frozen ranges/targets, TTLs, last geometry NRR, explicit reason codes,
  persistent terminal subreasons, current causal levels, consumed BOS levels,
  and 30 bounded event markers on actual knowledge bars.
- Trading logic remains frozen: no parameter, eligibility, target, geometry,
  quality, concurrency, or actionable alert change. Do not infer that a quiet
  chart requires looser rules.
- Full repository verification is **1087 passed** and diff validation is clean.
  Next action is TradingView compilation of the Phase 4.6 source followed by
  DEBUG-OFF parity and Bar Replay inspection. Phase 5 remains closed.

## Latest handoff - Professional Scalper Phase 4.5 audited

- The standalone file
  `tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine` was audited
  line by line against `docs/PRO_SCALPER_PHASE3_SPEC.md`.
- Corrected only three contract defects: tick-aware pivot equality and
  same-type replacement, Setup A micro-anchor fields in deterministic identity,
  and exact actionable boolean reuse for both chart drawings and alerts.
- No Phase 5 work, parameter optimization, new indicator, strategy/runtime
  change, collector change, or trading authority change occurred.
- Full tests: **1085 passed**; `git diff --check` clean. Pine compiler access was
  unavailable because no browser surface was exposed. Next action is to paste
  the complete audited source into TradingView Pine Editor, compile it, and
  return the first exact compiler error (line and message) if any.

Recorded: **2026-09-27 (Europe/Istanbul)**

## Latest handoff - Professional Scalper Phase 3 is implementation-ready

- The approved Phase 2 redesign is frozen in
  `docs/PRO_SCALPER_PHASE3_SPEC.md`; no Pine Script was written.
- Only Trend Pullback Continuation and Compression Breakout Retest are enabled.
  `PRO_SCALPER_SUITE_V1.pine` is history, not the approved implementation base.
- The spec freezes causal HTF access, formulas, state machines, targets,
  immutable plans, costs, modifiers, identity, ambiguity, parameters,
  invariants, and edge behavior. It makes no performance claim.
- Next: wait for explicit Phase 4 instructions, implement without hidden
  parameters/indicators, then pass TradingView compile and Bar Replay gates.

## Latest handoff - Professional Scalper Phase 4 source is complete

- The approved source is
  `tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine`; do not use
  the older Pro Scalper v1 as the active implementation.
- It implements only the two frozen setups, confirmed HTF/state logic,
  immutable cost-aware plans, modifiers, concurrency, exact alerts, bounded
  visuals and debug. Optional hypothetical outcomes are deliberately omitted.
- Six static contract tests and the full 1084-test suite pass. TradingView was
  not reachable through an open browser surface, so compile and Bar Replay are
  still external acceptance gates. Use the exact checklist in
  `docs/PRO_SCALPER_PHASE4_IMPLEMENTATION.md` next.

Branch: **main**

Pre-outcome replay seal: **4be07d4**

This file is the first operational reference after a terminal or agent-session
restart. The detailed authoritative plans remain `ROADMAP.md`,
`FORWARD_RESEARCH_PLAN.md`, and `STRATEGY_RESEARCH_PROGRAM.md`.

## Current project state

- The active strategy remains the frozen Daily/4H/1H ICT model with strong 4H
  reclaim and closed H1 retrace/rejection confirmation.
- The active collector profile is the immutable EXP-0022C nested 100-symbol
  cohort in `configs/execution/exp0022c_delivery_shadow_100_v1.json`.
- Runtime authority remains `HTF_SHADOW_ONLY`: Telegram mutation and real order
  submission are disabled.
- Step 15 operational evidence, EXP-0028B dependence data, EXP-0030 execution
  evidence, EXP-0032 forward edge evidence, EXP-0033 metadata, and EXP-0034
  stratified attribution collect in parallel. EXP-0036 adds read-only
  regime/session stability diagnostics. EXP-0037 independently monitors
  strategy-pipeline liveness. EXP-0035 maintains complete
  selection-risk accounting without changing the collector.
- No forward edge, profitability, production-readiness, or live-trading claim
  is authorized.

## Latest completed changes

1. `ab9a85e` registered EXP-0032, the 50-closed-trade forward edge and
   notional-specific cost-stress review gate.
2. `83adb5b` implemented EXP-0033 append-only forward strategy metadata with
   explicit `LIVE`/`RECOVERED` quality. It observes playbook identity, Daily
   value location, source-FVG body band, and H1 relative-volume band without
   changing decisions.
3. `7ca2bb7` preregistered EXP-0034 playbook-specific, single-label forward
   attribution. Comparative deltas remain hidden until frozen sample-quality
   gates pass; feature nomination and promotion remain disabled.
4. EXP-0035 then added complete research trial accounting. It records 46
   observed candidate configurations, 8 observed descriptive questions, and 6
   planned forward contrasts. PBO is deferred because no validated comparable
   strategy-by-time-block return matrix exists.
5. The next reliability increment adds one read-only checkpoint bundle covering
   the operational funnel and EXP-0028/28B/30/32/33/34/35. It also distinguishes
   resolved gap history from active reconciliation problems; 108 recorded gaps
   are fully recovered and the current unresolved count is zero.
6. The checkpoint bundle now detects a silently stalled collector from the
   latest complete core-60 and 100-symbol panels. The two-hour freshness alarm
   is monitor-only and never changes research or trading decisions.
7. The long-run operations layer adds an observation-only supervisor, atomic
   one-minute heartbeat, persistent-staleness restart rule, and a limited-user
   Windows logon task installer. The collector singleton lock remains the final
   duplicate-instance guard.
8. The first real two-day power-off recovery exercised the design: the Windows
   task restarted the supervisor, 40 hourly bars per symbol were recovered with
   `RECOVERED` provenance, a transient SQLite lock terminated the first child,
   and the supervisor restarted it successfully. SQLite now waits 30 seconds
   for transient locks before failing visibly.
9. Planned task reloads must use `scripts/restart_shadow_supervisor_task.ps1`.
   Direct `Stop-ScheduledTask` can orphan its collector child on Windows; the
   scoped restart script cleans only the exact EXP-0022C shadow command before
   restarting supervision.
10. Supervisor lifecycle and recovery transitions now use a versioned,
    append-only operational event journal. Unlike the current-state heartbeat,
    restart totals and reasons survive supervisor and computer restarts and are
    summarized by the unified checkpoint bundle.
11. Forward reporting now separates `LIVE`, `RECOVERED`, and `UNKNOWN`
    confirmations. Only `LIVE` confirmations enter quote/L1/depth capture
    denominators and the 30-confirmation operational gate. A recovered DOTUSDT
    confirmation exposed and verified the former false reconciliation warning;
    no historical journal fact was changed or deleted.
12. Supervisor panel health now validates the newest hour against the exact
    frozen 100-symbol membership. Missing-symbol set changes and recoveries are
    durable events, and the checkpoint summarizes coverage disruptions over
    24 hours, seven days, and retained history. Coverage events wait for a
    three-minute settlement window to avoid transient hourly-arrival noise.
13. A durable health attestation is written at supervisor startup and every six
    hours. Checkpoint output includes attestation freshness, counts, maximum
    interval, and overdue historical gaps, providing positive evidence of
    continuous operation across a multi-month collection period.
14. The live journal now receives a verified online backup at supervisor start
    and every 24 hours. Fourteen copies are retained only after the new copy
    passes SQLite `quick_check`; failures retry hourly and request operational
    attention without stopping collection. Restore remains an explicit,
    stopped-process incident action and is never automatic.
15. Backup verification now proves restore readiness rather than only SQLite
    syntax integrity: all 18 forward tables must exist; row counts and critical
    time watermarks are recorded; SHA-256, size, and directory scope are
    rechecked by every checkpoint. Post-creation tampering therefore requests
    operational attention.
16. EXP-0036 preregisters SR-05 before any eligible outcome. It derives fixed
    UTC blocks, a 2 bps spread context, separate $1k/$10k/$50k depth routes,
    and causal expanding/non-expanding 24-hour volatility from existing journal
    facts. Small-arm outcomes remain hidden; no regime veto or challenger is
    authorized. The trial ledger now classifies all 41 manifests and records
    18 planned forward descriptive questions.
17. EXP-0037 adds one compact, immutable strategy-evaluation fact per
    symbol/hour. It distinguishes a full evaluation, intentional latest-FVG
    prefilter skip, missing causal source, and pipeline error. The supervisor
    now requires both a fresh return panel and a fresh healthy strategy panel,
    closing the failure mode where market data accumulates while strategy
    evaluation silently stops.
18. The strategy panel has an independent 4,500-second startup grace because
    its first valid evidence arrives only after a natural H1 close. This avoids
    a start-just-after-the-hour restart loop without weakening the 1,800-second
    return-panel grace. Checkpoint output reports this bounded state as
    `INITIALIZING`, not as false operational attention.
19. EXP-0038 registers the user-supplied Daily-bias, London DR/IDR,
    Asia-liquidity, supply/demand, wick, and 1m/5m CHoCH method as a separate
    intraday ICT playbook specification audit. It changes no running decision.
    Source semantics and minute-data feasibility precede any ablation; risk
    overlays are evaluated only after signal evidence.
20. The Yusuf Trades channel and 12 relevant videos are now catalogued for
    EXP-0038. Caption evidence confirms the broad playbook but exposes entry,
    trend, timing, stop/target, and sizing conflicts. Most examples are outside
    crypto, so production remains frozen and exact visual semantics plus
    crypto-specific OOS evidence are still required.
21. EXP-0038 definitions v1 registers six causal observation types, fourteen
    reason codes, two unselected clock interpretations, and ten explicit
    blockers. Its validator includes a London DST boundary test. This authorizes
    definitions prototyping only; outcome replay and all runtime authority are
    still disabled.
22. EXP-0038 now has a deterministic BTC-only blind base-event annotator. It
    records complete Asia and DR/IDR ranges plus first raid facts, fails closed
    on missing minutes, and is prefix-stable. The report contains no entries or
    outcome fields and selects neither London clock interpretation.
23. EXP-0038 entry semantics v1 removes the unfalsifiable generic reaction
    route, separates FVG from the project order-block supply/demand proxy,
    freezes a 1.0 wick/body rule, and maps CHoCH only to close-confirmed MSS over
    strict 2-left/2-right swings. Complete 5m aggregation is now supported, but
    no trade-plan or outcome authority was added.
24. EXP-0038's blind entry-fact funnel is complete: 41/43 single-sided BTC raid
    opportunities produced at least one location/confirmation fact. The 95.35%
    incidence is a saturation warning, not a win rate. Outcomes remain hidden;
    no retrospective threshold was added.
25. EXP-0038's first-touch quality pass is complete. Freshness, displacement,
    prior-liquidity, and DR/IDR relationship remain separate descriptive labels;
    there is no score, hard gate, outcome access, or runtime authority. Most
    locations are no older than four hours, displacement and prior-liquidity
    are more balanced, and clock-sensitive DR/IDR counts do not select a clock.
    The next dependency is versioned multi-symbol 1m data before any credible
    entry-route or label-outcome ablation.
26. The EXP-0038 multi-symbol minute cohort is materialized and independently
    valid: 10 Binance USD-M perpetual symbols, 525,600 closed 1m bars each,
    5,256,000 total rows, and zero detected gaps/duplicates/order/OHLCV defects.
    BTC/ETH/BNB/SOL/XRP/ADA are development symbols; DOGE/LINK/AVAX/LTC are
    held out. The tracked manifest freezes every local ignored CSV by SHA-256.
    Outcome access is still disabled; resume with multi-symbol blind annotation.
27. Multi-symbol blind annotation is complete: 2,643 single-sided opportunities
    and 2,509 with an entry fact (94.93%). Development was 94.55% and held-out
    95.49%, confirming cross-symbol saturation without revealing outcomes.
    Per-symbol checkpointing is hash-scoped and restart-safe. No route, clock,
    label, or symbol was selected. Next freeze daily trend alignment plus entry,
    structural invalidation, target-room, expiry, and missed-entry semantics;
    do not open PnL yet.
28. EXP-0038 trade-plan semantics v1 is now frozen and valid. It defines causal
    confirmed-Daily trend alignment, a non-fill 1m reference entry, structural
    thesis invalidation, parallel unselected 2R/3R targets, descriptive target
    room, and fail-closed `MISSED`/`EXPIRED` lifecycle states. The next task is
    ten-symbol blind feasibility annotation; outcomes and execution remain
    unauthorized.
29. EXP-0038 ten-symbol blind trade-plan feasibility is complete and valid.
    From 2,643 base opportunities, 721 were Daily-aligned and 142 distinct
    opportunities retained at least one structurally valid plan (83 development,
    59 held-out) across 131 timestamps. Median system interarrival is 24.93
    hours and maximum drought is 434.57 hours. The 360 valid plan variants are
    overlapping route arms, not independent trades. No outcome or fill was
    computed and the roadmap-wide risk audit is now the exact queued task.
30. The initial roadmap-wide risk audit is complete. It found no reason to
    discard the architecture, but keeps EXP-0038 outcomes closed behind RA-01
    end-to-end causality, RA-02 minute anomaly audit, RA-03 experiment-family
    and interaction freeze, and RA-04 executable OOS protocol. Paper/live risks
    remain assigned to later readiness gates.
31. RA-01 end-to-end causality is complete and valid. BTC 1m prefixes at 120,
    240, and 330 days exactly matched the same completed opportunity signatures
    with the full future suffix present. Across 481 cutoff comparisons there
    were zero mismatches; every route, Daily state, and terminal lifecycle path
    was exercised. No outcome or execution was opened.
32. RA-02 minute-data anomaly audit is complete and valid. All 5,256,000 frozen
    minute rows passed hard integrity checks. Raw data was preserved; 83 extreme
    close jumps, 214 extreme intrabar ranges, 5 open discontinuities, 73 stale
    OHLC runs, 1 zero-volume bar, and 19 cohort-isolated extreme timestamps are
    suspect labels requiring later corroboration, not automatic deletions or
    strategy gates. Outcomes remain closed.
33. RA-03 experiment-family and interaction freeze is complete and valid. The
    distinct single-sided opportunity is the analysis unit; overlapping plans
    cannot inflate N. Five route arms crossed with 2R/3R form ten confirmatory
    cells, with fixed location/union precedence, Holm family control, weekly
    dependence clusters, and a seven-day chronological embargo. No outcome was
    opened.
34. RA-04 executable OOS protocol is complete and valid. It freezes the
    chronological split/embargo, development-screen then held-out confirmation,
    adverse 1m execution semantics, 1x/2x/3x costs, timestamped funding,
    stop-first ambiguity, anomaly quarantine, weekly-cluster uncertainty, and
    accept/reject/inconclusive gates. Outcomes remain unopened.
35. The Shadow Motor restart-loop root cause is fixed. Static pinned HTF history
    and the rolling 100-bar REST warm-up had developed a missing-hour seam;
    return recovery stayed fresh while aggregation failed with `TIMESTAMP_GAP`.
    Startup now fetches a bounded/paginated causal bridge per symbol under the
    warm-up concurrency limit and fails the shadow collector closed if any
    bridge is incomplete. On the supervised restart, all 100 symbols recovered
    12 bridge bars and the `2026-09-25T00:00:00Z` natural close produced fresh
    100/100 return and strategy panels with no latest bad status.
36. EXP-0038's funding dependency is materialized: 10 symbols, 1,095 rows each,
    10,950 timestamped Binance USD-M funding facts total, with valid coverage
    and SHA-256 manifests. The write-once OOS replay implementation is complete
    and synthetically tested. It records code/input hashes, keeps held-out files
    closed unless one development cell passes every gate, and changes no
    runtime behavior. Real outcomes have not yet been opened.
37. The complete pre-outcome package was sealed and pushed at `4be07d4`; the
    write-once replay then ran exactly once and validated. Its decision is
    `INCONCLUSIVE`: no development cell passed all gates, distinct opportunity
    counts were 6-19 versus the frozen minimum 30, and all cells had negative
    2x-cost mean/lower-bound expectancy with profit factor below one. No
    candidate was locked, held-out outcomes remained unopened, and no baseline,
    forward-shadow, production, sizing, or live authority changed.
38. EXP-0039 completed the bounded aggregate post-mortem using only the
    hash-pinned EXP-0038 report. The least-negative cell was `CHOCH_5M|3R` at
    -0.1659 R under 1x and -0.3237 R under 2x costs. Every cell was negative at
    1x, below sample/effective-N requirements, and stop-dominated; target choice
    and controlled union did not rescue the family. Held-out data stayed sealed
    and no revised challenger was nominated.
39. The unified checkpoint no longer confuses EXP-0037's cumulative historical
    error evidence with current strategy-pipeline health. Historical errors
    remain visible and keep the research readiness gate unready; operational
    health now follows the supervisor's latest complete 100-symbol panel and
    latest bad-status set. Tests cover both historical-error/current-healthy
    and current-error attention cases.
40. EXP-0040 freezes the MI-01 outcome-blind mechanism charter. It nominates
    `HTF_BREAKOUT_RETEST_CONTINUATION`, separated from the incumbent by a 4H
    close beyond external liquidity rather than sweep/reclaim back through it.
    The first route control remains closed H1 rejection, target identity
    requires a known external destination with material net room, and all
    implementation/runtime authority remains closed.
41. EXP-0040 causal semantics v1 resolves the charter blockers without outcome
    access. The seven-symbol blind pass narrows 6,336 4H structure breaks to 277
    cost-approved plans and 31 H1 confirmations. Median interarrival is 34 hours
    and maximum drought is 532 hours. Three real BTC prefixes exactly preserve
    83 eligible terminal facts. This establishes measurable supply and causal
    stability only; it does not establish edge or runtime authority.
42. EXP-0040's cost-aware chronological OOS protocol is frozen, including one
    canonical opportunity unit, a seven-day embargo, next-open market entry,
    stop-first ambiguity, a 720-hour time exit, timestamped funding, 1x/2x/3x
    costs, weekly-cluster uncertainty, concentration controls, and 30/20 sample
    gates. Count-only preflight found only 3 eligible development-OOS and 5
    held-out confirmations. Outcomes remain closed; no threshold was lowered.
43. EXP-0040 expanded outcome-blind to the immutable EXP-0022C 100-symbol
    histories after freezing an 80/20 registration-rank partition. Development
    OOS has 68 confirmations across 45 symbols; held-out has 144 across all 20.
    Full blind supply is 4,203 plans, 622 confirmations, 1,248 distinct plan
    timestamps, 8-hour median interarrival, and 100-hour maximum drought. All
    count/concentration gates pass without reading a price result. Protocol v2
    is frozen and replay stays closed pending exact-population funding data.
44. EXP-0040's exact funding dependency is materialized and valid: 100 symbols,
    116,928 timestamped rows, zero registered integrity failures, and hash-pinned
    per-file evidence. Variable 4h/8h venue cadence is accepted only when the
    actual timestamp gaps remain within 12 hours. No outcome was computed and
    replay authority remains closed.
45. EXP-0040's replay implementation is sealed before real outcome access.
    Synthetic tests freeze next-contiguous-open entry, missed gaps, stop-first
    and adverse-gap exits, the complete 720-hour path, funding boundaries,
    1x/2x/3x costs, UTC-week clustering/effective N, write-once output, and a
    development-first held-out file lock. The real result file does not exist.
46. The sealed EXP-0040 replay ran exactly once from commit `d809e77` and is
    `INCONCLUSIVE`. Development executed 68 trades across 45 symbols with
    effective N 61.98, but mean net R was -0.1498/-0.2305/-0.3112 at 1x/2x/3x,
    the 2x lower bound was -0.6435R, profit factor 0.7433, max drawdown 19.98R,
    and 53/68 exits were stops. Development failed; held-out stayed unopened.
47. EXP-0041 completed the aggregate-only post-mortem and closed EXP-0040
    without rescue. Sample/effective-N/breadth/concentration were sufficient;
    base-cost weakness, monotonic cost drag, 77.94% stop share, profit factor
    below one, and excessive drawdown coexisted. Aggregate evidence cannot name
    the causal repair, so no subgroup, threshold, stop, entry, or exit was mined.
48. Architectural oversight repaired EXP-0035 selection-risk accounting: all
    45 manifests are classified; EXP-0038's ten tested cells and EXP-0040's one
    tested mechanism now count as observed search exposure. The ledger reports
    57 observed configurations plus one preregistered outcome-blind candidate
    and is ready again, with PBO still deferred.
49. EXP-0042 freezes one new outcome-blind mechanism identity:
    `D1_FVG_REBALANCE_CONTINUATION`. It is Daily-location-led rather than
    sweep/reclaim-, session-, or external-breakout-led. The charter registers
    novelty, one-candidate budget, null controls, frequency gates, overlap
    accounting, and a six-family architectural pre-mortem. No data annotation,
    outcome access, runtime change, or implementation is authorized yet.

## Frozen research decision

Do **not** create an SR-03 production challenger, new hard filter, composite
score, or sizing rule from EXP-0025/26/27 development results. Wait for genuine
EXP-0034 forward evidence. EXP-0034 compares only:

- Daily `ALIGNED` versus `MISALIGNED`;
- FVG-body `HIGH` versus `LOW/MODERATE`;
- H1 relative-volume `ELEVATED` versus `BELOW_CONTEXT/TYPICAL`;

and always within each named playbook separately.

EXP-0036 is diagnostic only. Do not turn its best future context bucket into a
filter, sizing rule, session rule, or veto without a separately preregistered
ablation and chronological out-of-sample evidence.

## Runtime snapshot at handoff

- Supervisor PID observed: `14756`
- Collector PID observed: `2652`
- Latest complete market-data panel: `2026-09-26T13:00:00+00:00`, `100/100`
  symbols
- Complete panel history: core-60 `151` hours; cohort-100 `150` hours
- Supervisor heartbeat, market-data panels, and verified restore-ready journal
  backup: **FRESH**
- Durable audit: all `774` recorded data gaps are fully recovered and unresolved
  count is zero. The supervisor detected the latest silent stall and restarted
  the collector after three stale checks; current-session restart count is two
  and there were no coverage disruptions.
- EXP-0037's strategy panel is **FRESH** at `2026-09-26T13:00:00+00:00`,
  `100/100`, with no latest bad status. The next natural H1 close completed the
  restart liveness proof; do not start a duplicate collector.
- Forward funnel: `4 ARMED`, `2 CONFIRMED` (`1 LIVE`, `1 RECOVERED`), and
  `1 INVALIDATED`; the one genuine LIVE confirmation has 100% quote/L1/depth
  capture, but the 30-confirmation gate remains far from ready.
- Read-only checkpoint generated at `2026-09-26T14:09:48Z`; market and strategy
  panels plus the restore-ready backup are fresh. The latest backup is verified with
  `quick_check=ok` and `restore_probe=PASS`.
- The durable event audit remains `DEGRADED` because three historical
  attestation intervals and one historical backup interval exceeded configured
  gaps; current heartbeat, both data panels, strategy coverage, and backup are
  fresh.
- Derivatives sidecar task observed **Running** after the final controlled
  restart. Ephemeral observations were supervisor PID `30128`, Popen child PID
  `32948`, and sidecar-reported worker PID `30628`; verify rather than trust
  them after restart. Its post-migration `14:00Z` target was `COMPLETE` with
  99/99 kline/OI coverage, zero failures/gaps, schema V2, and verified backup.

PIDs are ephemeral evidence, not configuration. After restart, verify the
process tree and log before acting. Do not start a duplicate collector.

## Resume sequence

### Exact saved work queue

- **Completed checkpoint:** EXP-0038's preregistered replay is valid and
  `INCONCLUSIVE`; there is no candidate and the held-out cohort remains sealed.
- **Completed checkpoint:** EXP-0039's aggregate post-mortem is valid, did not
  reopen EXP-0038, and nominated no rescue or challenger.
- **Completed checkpoint:** EXP-0040's outcome-blind MI-01 charter is frozen and
  validates as distinct from the incumbent and failed intraday family.
- **Completed checkpoint:** EXP-0042 causal semantics v1 is hash-pinned to its
  charter. It resolves Daily-leg ownership, first partial versus full
  mitigation, pre-bar-confirmed 4H re-displacement, pullback invalidation,
  Daily expiry/destination, tag-only overlap, and exact next-H1-open timing.
  Synthetic timestamp boundaries and future-suffix invariance pass with no
  outcome access.
- **Completed checkpoint:** EXP-0042's hash-pinned 100-symbol outcome-blind
  feasibility passes every frozen supply, breadth, concentration, continuity,
  and prefix gate. It has 43 development and 93 held-out count-window
  confirmations, 393 full-window executable references, 44-hour median
  interarrival, and 488-hour maximum drought. No outcome was accessed.
- **Completed checkpoint:** EXP-0042's negative controls and cost-aware OOS
  protocol are frozen. The single primary candidate retains the existing 80/20
  split, time windows, funding, 1x/2x/3x costs, clustered uncertainty,
  effective-N, drawdown, concentration, and development-first held-out lock.
  Controls cannot become alternatives. No outcome was accessed.
- **Completed checkpoint:** EXP-0042's replay runner, pre-outcome validator,
  immutable-result validator, controls, and synthetic behavior tests are
  hash-sealed. The runner reproduces all 393 blind plans exactly across every
  symbol. The real write-once report does not exist and no outcome was opened.
  A final pre-outcome optimization replaced repeated no-FVG touch scans with a
  causal indexed lookup; plan parity remains exactly 393/393 and all 502 tests
  pass. Post-replay seal/result validation was defined before outcome access.
- **Completed checkpoint:** after explicit user authorization, the final
  pre-outcome seal was committed/pushed and the single write-once EXP-0042
  replay ran exactly once. Its immutable result validates. Development is
  `INCONCLUSIVE`: 41/43 plans failed the frozen 1.5R execution-RR gate, leaving
  two executions across two symbols (effective N 2.0), both stops. Held-out
  price and funding remained mechanically closed. No baseline or runtime
  authority changed; never rerun or overwrite this result.
- **Completed checkpoint:** EXP-0043 was pre-access sealed, committed/pushed,
  and run once. Its immutable report validates and reconciles 43 plans, 41 RR
  vetoes, and two passes. All 41 vetoes were below 1.5R before slippage; none
  crossed because of slippage. Raw RR median/p90 were 0.1918/0.5856 and 38/43
  were below 0.5R. Median structural risk was 838.14 bps versus 137.02 bps
  destination room; entry-gap median was zero. Held-out, funding, exits, PnL,
  MFE, and MAE remained unopened. Do not rescue or rerun EXP-0042/0043.
- **Completed checkpoint:** EXP-0044 freezes one materially new outcome-blind
  identity, `D1_EXTERNAL_LIQUIDITY_REVERSAL`. It requires a first raid/reclaim
  of a preconfirmed Daily external swing against the latest Daily direction,
  closed 4H reversal structure, and one H1 FVG-retrace/rejection route. Stop is
  beyond the raid extreme; target is the nearest already-known opposing Daily
  swing. It is one candidate, not a rescue of prior failures. The research
  ledger now contains 47 manifests, 58 observed candidates, and one newly
  preregistered outcome-blind candidate.
- **Completed checkpoint:** EXP-0044 causal semantics are hash-bound and frozen.
  UTC closed-bar availability, strict first raid/reclaim, terminal acceptance,
  pre-raid 4H anchors, inclusive 24-hour 4H/H1 windows, earliest owned H1 FVG,
  partial/full mitigation, direction and raid-extreme invalidation, causal
  target, adverse-slippage 1.5R, missing bars, and explicit abstention states
  have deterministic timestamp-boundary and future-suffix tests. No outcomes
  or runtime authority were opened.
- **Completed checkpoint:** EXP-0044's write-once 100-symbol blind protocol is
  frozen before annotation. It pins the EXP-0022C datasets and causal semantics,
  reuses the immutable rank-based 80/20 split and unchanged count windows, and
  preserves 30 development/20 held-out post-slippage 1.5R plan gates. Geometry,
  breadth, concentration, drought, overlap, missing data, and six real-prefix
  checks are mandatory.
- **Completed checkpoint:** the write-once EXP-0044 blind annotation is valid
  and `BLIND_FEASIBILITY_BLOCKED`. Its funnel is 19,814 Daily levels, 5,378
  reclaims, 314 4H reversals, 36 H1-confirmed structurally valid plans, and six
  post-slippage 1.5R plans. Count windows contain 5 development versus 30
  required and 1 held-out versus 20. Median raw/live RR is 0.4504/0.4458,
  median risk/room is 775.46/423.41 bps, and maximum drought is 2,231 hours.
  Prefix, continuity, hash, and reconciliation gates pass; no outcome was read.
- **Completed checkpoint:** EXP-0044 is closed without rescue. EXP-0045 freezes
  one new outcome-blind identity,
  `D1_DEALING_RANGE_VALUE_REPRICING_CONTINUATION`: latest confirmed Daily
  direction, causal Daily dealing range, internal closed-4H displacement, the
  earliest impulse-owned directional 4H FVG in the correct value half, first
  partial repricing, and one closed-H1 rejection route. Full mitigation
  invalidates the location thesis; stop is the owned FVG distal edge and target
  is the nearest same-direction Daily external swing already known at entry.
  It is one symmetric candidate and not a raid, breakout, Daily-FVG, session,
  or EXP-0044 rescue variant. The ledger now contains 48 manifests, 59 observed
  candidates, and one preregistered outcome-blind candidate.
- **Completed checkpoint:** EXP-0045 causal semantics are hash-bound and
  frozen. Directional Daily endpoints must be unique and confirmed before 4H
  impulse open; the range midpoint never repaints. The impulse uses a pre-open
  internal anchor and closes strictly inside the range. Its directional FVG is
  owned only at the following 4H source-bar close and must be wholly in the
  correct value half. The first partial H1 touch is terminal and must reject on
  that close; full mitigation takes precedence. Direction change, a 4H close
  at/outside the frozen range, missing H1 continuity, or inclusive 24-hour
  expiry terminates the lifecycle. Exact distal stop, causal same-direction
  Daily target, post-slippage 1.5R, long/short symmetry, deduplication, and
  future-suffix invariance are tested. No cohort annotation or outcome opened.
- **Completed checkpoint:** EXP-0045's write-once outcome-blind 100-symbol
  protocol is frozen. It pins cohort/semantics hashes, the immutable 80/20 rank
  split, unchanged count windows, 30/20 post-slippage 1.5R supply gates,
  breadth/concentration, and one consistent 4H impulse/FVG funnel unit. Unique
  keys, monotone stages, terminal-reason reconciliation, geometry, drought,
  timestamp clustering, hourly continuity, missing data, overlap tags, and six
  prefix checks are mandatory. Wrong-half and equilibrium-span controls cannot
  change eligibility; stale second repricing is deferred until separately
  defined. No outcome was opened.
- **Pre-annotation correction:** the correct-half predicate now requires the
  whole FVG to remain inside the frozen Daily range as well as on the correct
  side of equilibrium. The causal-semantics hash and protocol pin were updated
  before any EXP-0045 cohort annotation or count was produced.
- **Completed checkpoint:** the single EXP-0045 write-once annotation is valid
  and `BLIND_FEASIBILITY_BLOCKED`. Its funnel is 26,855 internal 4H
  displacements, 8,870 owned FVGs, 1,534 correctly value-located FVGs, 1,188
  first repricings, 167 H1-confirmed structurally valid plans, and 62
  post-slippage 1.5R plans. Frozen windows contain 6 development versus 30 and
  10 held-out versus 20. Breadth/concentration, 100 contiguous H1 histories,
  monotonicity, unique keys, lifecycle/geometry/control reconciliation, and all
  six prefixes pass. Median raw/live RR is 0.9556/0.9367, median risk/room is
  211.18/196.71 bps, and maximum drought is 1,142 hours. No outcome was read.
- **Completed checkpoint:** the bounded mechanism-search budget review across
  EXP-0040/0042/0044/0045 is valid. The families separately show negative
  realized edge, structural payoff-geometry attrition, frozen-window supply
  collapse, and long drought; passing integrity controls do not justify rescue.
  After 60 observed configurations and zero open blind candidates, autonomous
  HTF mechanism nomination is paused. No EXP-0046 has been created.
- **Completed checkpoint:** the single user-nominated strategy slot is reserved
  by the Scalper Tolga/Visivero-inspired
  `DERIVATIVE_SQUEEZE_VOLUME_CONTINUATION` submission. Intake conditionally
  passed novelty but found two incompatible branches. The recommended primary
  identity is `ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL`; squeeze
  continuation is deferred, not unioned. The broader proposal list was mapped
  to existing MI/risk gates, deferred where evidence is insufficient, and
  stripped of zero-risk, guaranteed-profit, zero-slippage, auto-retuning, and
  uncalibrated-probability claims.
- **Completed checkpoint:** the single
  `ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL` semantics are frozen for data
  collection and causal tests. They specify past-only funding tails, contract-
  OI buildup, first 4H swing raid/reclaim, exceptional 5m quote volume, closed
  5m MSS, one first-FVG route, structural stop, causal target, 12 bps reference
  friction, 1.5R net room, expiry, deduplication, and two controls. No outcome
  or EXP-0046 registration occurred.
- **Completed checkpoint:** the no-outcome data audit is
  `HISTORICAL_FULL_COHORT_REPLAY_BLOCKED_FORWARD_SIDECAR_REQUIRED`. Binance OI
  probes passed at 29 days and rejected at 31/40 days; repository data do not
  contain continuous 100-symbol 5m OI. Bybit older OI/funding is available but
  is venue-specific and matches only 92 current cohort symbols. Binance current
  metadata matches 99/100, with `STGUSDT` ineligible and not replaced.
- **Completed checkpoint:** the isolated V1 derivatives sidecar contract and
  implementation now collect closed 5m volume, exact-boundary contract OI,
  mark/index/basis and indicative/settled funding, plus daily listing/trading-
  rule snapshots. They preserve event/receive/availability times, compressed
  raw payloads by original SHA-256, request receipts, immutable facts, and gap
  provenance under one weighted budget. Storage, lock, heartbeat, and backup
  paths are independent from the active HTF collector; strategy, Telegram,
  paper, and real-order authorities fail closed.
- **Completed checkpoint:** the accepted one-shot live smoke completed at
  `2026-09-25T23:14:55Z`: 100 fixed members, 99 eligible, `STGUSDT` retained as
  ineligible, coherent 99-symbol kline and OI panels, 99-symbol premium and
  funding coverage, 297 funding facts, zero unresolved gaps, `quick_check=ok`,
  and a verified restore-ready backup. The first smoke exposed staggered OI
  timestamps when polling crossed a boundary; those non-admissible artifacts
  were moved intact to `data/quarantine/`, exact OI timestamps were added, and
  the clean smoke replaced it.
- **Completed checkpoint:** the independent `ICT Derivatives Sidecar
  Supervisor` Windows task is installed and running under its own config,
  lock, heartbeat, event journal, and logs. Two natural scheduled targets
  (`13:45Z`, `13:50Z`) completed with 99/99 kline/OI coverage, zero failures,
  and zero gaps. A concurrent collector failed closed on the singleton lock.
  An exact-command controlled task restart replaced only the two sidecar
  launcher/worker processes; the HTF task was untouched.
- **Completed checkpoint:** restart testing exposed 60 funding redelivery
  conflicts because delivery provenance was incorrectly included in immutable
  fact identity. Storage schema V2 now excludes receipt/availability/raw hash/
  quality from semantic identity, preserves the first receipt, accepts exact
  economic redelivery idempotently, and still rejects a changed rate/mark for
  the same key. Existing hashes migrated deterministically with
  `user_version=2` and `quick_check=ok`. The post-restart `14:00Z` target was
  `COMPLETE`: 99/99 kline/OI, zero failures, zero gaps, verified backup.
- **Current queued gate:** observe the first genuine 24-hour sidecar window and
  verify supervisor/heartbeat continuity, every natural panel, gap/recovery
  history, measured disk growth, and the next daily restore-ready backup. Do
  not simulate elapsed time or attach it to the HTF supervisor. Blind
  annotation remains blocked until 8,653 consecutive 5m OI observations and 91
  raw funding settlements per eligible symbol (yielding 90 normalized baselines) pass
  integrity and prefix gates.
- **Checkpoint instrumentation complete:**
  `scripts/run_derivatives_sidecar_checkpoint.py` and its versioned policy
  audit that gate read-only and are now included under
  `parallel_collectors.derivatives_sidecar` in the unified forward bundle. At
  `2026-09-26T15:01:28Z`, health was true: 11/11 expected post-V2 panels were
  complete, 99 eligible symbols were coherent, gaps/non-complete runs were
  zero, both heartbeats and the verified backup were fresh, SQLite V2 passed
  `quick_check`, and 579.9 GB disk remained free. Progress was only 11/288 for
  24h, a retrospectively corrected 11/8653 for the OI warm-up, and a corrected
  3/91 raw-funding minimum. The
  approximately 2.50 GB/30d
  early logical-growth projection is provisional and must be recalculated at
  24h; no annotation or EXP-0046 authority was opened.
- **Parallel causal-test work started without outcomes:** the funding-tail
  feature now requires 91 raw settlements for 90 interval-normalized values,
  uses adjacent event-time intervals and the latest-settlement-to-next-schedule
  current interval, freezes nearest-rank 5%/95% thresholds, and fails closed on
  unavailable data. Synthetic ties, variable intervals, warm-up, and future-
  suffix tests pass. The module is not wired to the running strategy or orders.
- **Parallel causal OI feature complete without outcomes:** the contract-OI
  feature computes the current one-hour log change against exactly 8,640
  past-only changes ending from `t-30d` through `t-5m`. The one-hour lag source
  plus current endpoint require 8,653 consecutive 5m observations. It uses
  empirical nearest-rank 75%, requires a positive change, fails closed on
  missing/late/non-positive facts, ignores quote-value OI, and passes
  future-suffix invariance. The readiness denominator is now 8,653. It is not
  wired to the running strategy or orders; outcomes and EXP-0046 remain closed.
- **Parallel causal volume feature complete without outcomes:** each closed
  candidate uses 2,016 strictly prior contiguous 5m quote-volume bars and is
  excluded from its own empirical nearest-rank 90% baseline, requiring 2,017
  total bars. Boundary ties qualify; missing/late facts fail closed; future
  suffixes and unrelated kline fields cannot rewrite the result. Raid-to-MSS
  aggregation is intentionally deferred. Runtime, outcomes, EXP-0046, and
  orders remain closed.
- **Causal 4H target and first-raid primitive complete:** the existing strict
  2-left/2-right swing detector is reused. A target must be confirmed by episode
  start, directionally beyond reference price, and deterministically nearest.
  The first 5m trade-through either reclaims on its close or terminates; later
  reclaims cannot replace it. Complete 5m continuity, missing/late status,
  symmetry, confirmation boundaries, and future suffixes are tested. Runtime,
  outcomes, EXP-0046, and orders remain closed.
- **Post-raid causal MSS primitive complete:** each of the six subsequent 5m
  bars uses the latest matching internal swing confirmed at its open. Upside
  squeeze reversal requires strict close below swing low; downside reversal is
  symmetric above swing high. Wick/equal close does not qualify; raid bar is
  excluded; continuity is mandatory; expiry, missing anchor, and missing data
  are distinct. Runtime, entry, outcomes, EXP-0046, and orders remain closed.
- **Earliest raid-to-MSS FVG ownership complete:** the shared three-candle FVG
  detector is reused. Only reversal-direction triples wholly inside the
  inclusive raid-through-MSS window qualify, at the third source close. The
  earliest owns the episode; later/pre-raid/post-MSS gaps cannot replace it.
  No-gap, missing/late data, symmetry, duplicates, multiple candidates, and
  future suffixes are tested. Retrace/entry and outcomes remain closed.
- **First FVG retrace/rejection lifecycle complete:** only the first six closed
  5m bars after gap availability are eligible. Close beyond the raid extreme
  precedes full mitigation, which precedes partial touch. Valid rejection must
  close strictly back beyond the proximal FVG edge; candle colour alone is
  insufficient. First-touch failure is terminal and later touches cannot repair
  it. Symmetry, exact expiry, missing/late data, preserved MSS facts, and future
  suffixes are tested. Entry and outcomes remain closed.
- **Exact next-open reference complete:** entry event time is the confirmed
  rejection bar's availability boundary and closed-bar evidence belongs to the
  exact next 5m close. Missing/late exact bars have no later substitute. Only
  open price and timing enter the result, so same-bar high/low/close/volume and
  future suffixes cannot leak outcomes. This is observation-only, not a live
  fill, and creates no EXP-0046/runtime/order authority.
- **Decimal structural stop complete:** the latest instrument fact known by
  entry event time must be eligible, trading, and chronologically valid before
  it supplies the venue grid. Bullish stops floor raid low and
  subtract one tick; bearish stops ceil raid high and add one tick. Missing or
  invalid metadata and non-positive geometry fail closed; future metadata
  cannot rewrite the result. No ATR/bps stop or runtime authority was added.
- **Causal target ownership complete:** valid 1H external targets have strict
  priority; 4H is fallback only when the valid 1H pool is empty. Direction/type,
  strict position beyond entry, entry-time confirmation, and deterministic
  latest confirmation/event/index ties are enforced. Missing/wrong-side/equal-
  price/late/future levels cannot be forced or rewrite the result. Payoff and
  path outcomes remain closed.
- **Decimal 1x payoff room gate complete:** owned entry/stop/target produce raw
  risk/reward and gross R. Each 2 bps adverse-slippage and 4 bps fee leg applies
  to its own adverse execution price; 12 bps is the flat-price reference total.
  Net target reward divided by raw risk must reach 1.5R inclusively. Invalid
  geometry and insufficient room are explicit. Funding/path remain unread.
- **Deterministic 1x/2x/3x cost stress complete:** both fee and adverse-
  slippage legs scale on identical geometry. The 1x point reconciles exactly;
  total cost cannot decrease and net R cannot increase. Stress arms report 1.5R
  survival but cannot rewrite 1x eligibility. Funding/path remain unread.
- **Deterministic episode lifecycle assembly complete:** one immutable key binds
  symbol, central-to-tail start, and funding-tail side. The earliest terminal
  event wins; frozen precedence resolves equal-time conflicts. Unreclaimed first
  raids and failed raid-to-MSS participation are explicit. Exact terminal-
  record redelivery collapses, conflicting same-key facts fail closed, complete payoff requires
  its cost-stress record, and one episode emits at most one plan. Synthetic full-
  chain, expiry, attribution, broken-chain, deduplication, and prefix tests pass.
- **Funding episode transition/reset machine complete:** funding-tail market
  event and availability times are distinct. Only a contiguous ready central-
  to-tail transition starts one canonical episode. Persistent tails, gaps,
  late/reordered facts, future suffixes, and input order cannot create duplicate
  starts. Terminal/expiry events disarm; only a complete central settlement
  available strictly afterward rearms, and expiry precedes a same-time reset.
  Exact redelivery collapses, conflicts fail closed, and the assembler accepts
  only the machine's canonical start. No real cohort/outcome/runtime was opened.
- **100-symbol blind preflight frozen:**
  `docs/DERIVATIVE_CROWDING_BLIND_PREFLIGHT_V1.json` pins the semantics, data
  audit, immutable EXP-0022C cohort, and lifecycle implementation without
  assigning EXP-0046. It freezes the rank-based 80/20 partition, all 13
  reason-coded terminal states, an exact-prefix ten-stage funnel, one plan per
  episode, 30/20 supply gates, breadth/concentration gates, 1x/2x/3x payoff
  geometry, and six prefix comparisons. The pure synthetic evaluator collapses
  exact redelivery, rejects conflicts/future-leak fields/broken funnels, and
  refuses an immature real-run attestation before annotation input is read.
  Real annotation was not run; outcomes/runtime/orders remain closed.
- **Blind adapter and prefix harness complete:** the adapter converts only
  terminal, observation-only lifecycle facts into the frozen preflight schema,
  attributes data failures to their furthest causal stage, preserves exact
  1x/2x/3x geometry, and rejects active/outcome-tainted/incomplete records. The
  six frozen symbol/fraction prefixes compare complete terminal signatures,
  not counts. The write-once runner validates the canonical contract and its
  source hashes, checks readiness before invoking any real loader, and records
  contract/adapter/evaluator/lifecycle hashes. Synthetic coverage includes all
  13 terminal states and a passing 100-symbol dry run; no real sidecar rows or
  outcomes were opened.
- **Cutoff-bound sidecar projection complete:** only a closed immutable SQLite
  backup is accepted; active WAL/SHM inputs fail closed. The projection is
  `mode=ro`, `immutable`, hash-stable, schema/table/quick-check verified, fixed-
  cohort scoped, and deterministically ordered. It reconstructs typed 5m
  kline, contract-OI, premium, funding, and instrument facts only when event,
  availability, and receipt times are all at or before cutoff. Semantic fact
  tampering, schema mismatch, malformed provenance, missing instruments, and
  late recovered facts are explicitly tested. The locked loader returns a
  hash/cutoff-bound batch and the runner reconciles it to the readiness
  attestation before prefix work or report creation. No real annotation ran.
- **Pure one-symbol snapshot-to-lifecycle orchestration complete:** the new
  structural snapshot port consumes only cutoff-visible typed facts and performs
  no I/O. It derives causal 5m/1H/4H structure on contiguous data segments,
  composes the frozen funding, OI, raid, MSS, participation, FVG, retrace,
  entry, stop, target, payoff, 1x/2x/3x stress, and lifecycle primitives, and
  preserves right-censored episodes as explicit `ACTIVE` facts. Synthetic
  typed snapshots prove a complete eligible plan, first-raid rejection,
  incomplete-OI fail-closed attribution, future-suffix invariance, and active
  reconciliation. No real sidecar snapshot, outcome, runtime mutation, or
  order authority was used.
- **Pure cohort orchestration boundary complete:** all registered symbols run
  in canonical order and no result is returned until membership, cutoff,
  symbol identity, episode uniqueness, and terminal/ACTIVE partitions fully
  reconcile. Terminal lifecycles alone enter the blind adapter; right-censored
  ACTIVE keys remain explicit batch evidence. A synthetic 100-symbol run
  retained 103 terminal plus one ACTIVE episode, passed all six independently
  recomputed frozen prefixes and the write-once evaluator, and proved that a
  third-symbol failure creates no partial report. The real sidecar remained
  unopened.
- **Readiness-locked end-to-end runner complete:** the frozen cohort manifest
  hash and exact registration order are verified before work begins. A closed
  immutable snapshot is loaded under database, family, and total-row ceilings;
  the complete cohort is orchestrated; six terminal-nearest-rank prefix
  cutoffs are recomputed serially; database identity is reconciled; and only
  then may one exclusive atomic report be written. Prefix rank is
  `ceil(fraction * terminal-symbol-count)` and the selected terminal timestamp
  is inclusive. Readiness/cutoff/cohort/resource/prefix faults leave no partial
  report. Synthetic end-to-end coverage used injected closed snapshots only;
  the real warm-up database and outcomes remained unopened.
- **Multi-episode reset gap closed:** the one-symbol orchestrator now derives
  settled-central resets causally from strictly prior funding history, excludes
  tail boundaries, and can rearm a symbol for a second canonical episode. A
  reset is matched only to an episode that had already started, preventing an
  old recovered settlement with the same availability time from terminating a
  later episode.
- **Sealed launch-manifest dry run complete:** the pure evaluator and
  metadata-only CLI verify a fresh canonical checkpoint, every frozen source
  hash, cohort/contract/runner validity, exact closed-backup hash and size,
  backup-directory scope, absent SQLite sidecars, exact backup cutoff,
  write-once output absence, database ceiling, and disk headroom. It imports no
  annotation rows and never invokes the snapshot/annotation loader. Even its
  READY state would only permit explicit review; annotation, outcomes, runtime,
  and order authority remain false.
- **First real dry run correctly blocked:** OI and volume history were 356
  panels versus 8653/2017, minimum funding was 9/91, and genuine LIVE
  continuity was 11.67/24 hours. The existing immutable backup also predates
  exact cutoff-attestation support. Frozen sources, backup hash/size/closure,
  output absence, and storage headroom passed.
- **Closed-backup cutoff provenance complete and deployed:** new schema-v2
  backup status derives the latest contiguous complete eligible-symbol panel,
  OI/volume panel counts, LIVE suffix, minimum funding count, unresolved gaps,
  and causal input cutoff from the closed copy itself. `panel_target_at` is the
  event target; `input_cutoff` is the maximum event/availability/receipt time
  needed for that panel and its instrument membership. No active-database
  value can overstate the backup's readiness, and schema-v1 backups were not
  rewritten.
- **Deployment evidence:** only the derivatives task was restarted after commit
  `5bdcb7d`. The new closed backup is schema 2, hash-valid, has no WAL/SHM/
  journal, and records panel target `2026-09-27T20:25:00Z`, causal cutoff
  `2026-09-27T20:31:46.479786Z`, 366 contiguous panels, 12.5 LIVE hours, and
  minimum funding 9. The readiness checkpoint independently reconciles the
  same backup. The launch dry run remains `BLOCKED` only on natural OI, volume,
  funding, and 24-hour LIVE gates; the cutoff-provenance blocker is closed.
- **Automatic sealed launch dry run complete:** each successful 15-minute
  readiness checkpoint now triggers the same metadata-only dry run and
  atomically refreshes only its ignored latest report. The supervisor restores
  the previous observed launch status after restart and appends durable events
  only for real status transitions or evaluation failures. Evaluation failure
  retains the previous status and cannot enter restart logic. Annotation rows,
  outcomes, the write-once result, runtime decisions, and order authority stay
  untouched. The launch builder and supervisor are included in the frozen
  source-hash set. The current dry run is `BLOCKED` only by natural OI, volume,
  funding, and 24-hour LIVE warm-up.
- **Launch-automation deployment proof (`2026-09-27T22:13Z`):** commit
  `049bb2d` was pushed before a controlled restart of only the existing
  derivatives scheduled task. The first deployed supervisor loop wrote a fresh
  readiness checkpoint and refreshed the launch report at `22:13:11Z`.
  Worker/supervisor health was `FRESH`; the last collector run was `COMPLETE`
  with zero failures, readiness had 386/386 complete panels, zero missing
  panels and zero unresolved gaps, and both order-authority fields were false.
  The persisted pre-restart launch status was already `BLOCKED`, so the new
  session correctly emitted no duplicate `LAUNCH_DRY_RUN_STATUS_CHANGED`
  event. No launch-evaluation failure or child restart occurred.
- **Exact next gate:** continue natural sidecar collection and verified daily
  backups while the 15-minute readiness/launch reports refresh automatically.
  Review a real status transition only when evidence changes it. Do not
  synthesize elapsed time, weaken the 8,653/2,017/91/24h gates, or open
  annotation/outcomes before all sealed requirements pass and the user reviews
  the result explicitly.
- **Unified launch observability complete:** the read-only forward checkpoint
  now attaches the latest sealed-launch status, report freshness, blocker
  codes, planned input, and closed authority fields beneath the derivatives
  sidecar. A fresh `BLOCKED` result does not become an edge gate or create
  operational attention. Missing, stale, malformed, or authority-unsafe status
  does request operational attention without authorizing restart or trading.
  The real bundle showed `FRESH/BLOCKED` with the four natural warm-up blockers,
  387/387 complete derivatives panels, zero gaps, and all authority false.
- **Forward dashboard launch visibility complete:** checkpoint and web API now
  share one read-only sealed-launch adapter. The Forward Shadow page displays
  status, report freshness, planned cutoff, blocker codes, and closed
  annotation/order authority. Neither API nor UI re-runs the evaluator, reads
  annotation/outcomes, writes the one-time result, restarts a worker, or changes
  a decision. Static asset versions were advanced without restarting either
  collector; 726 tests pass.
- **Derivatives readiness dashboard complete:** the Forward Shadow API/page now
  reads the persisted supervisor-produced checkpoint without rebuilding it per
  request. It shows 24h genuine LIVE, 30-day OI, volume baseline, funding,
  complete/missing panels, gaps, DB, worker/supervisor, backup, freshness, and
  explicitly closed authority. Recovered panels cannot enter LIVE progress.
  The real checkpoint was fresh with 389/389 panels, zero gaps, SQLite `ok`,
  fresh worker/supervisor/backup, and all order authority false.
- **Evidence-clock estimate:** with uninterrupted natural collection, roughly
  22 hours remained for 24h LIVE, 5.7 days for volume, 27.3 days for funding,
  and 28.7 days for OI. OI controls the earliest possible blind review in the
  final week of October 2026. That date opens evaluation only; it does not claim
  edge. HTF remains at 1/30 genuine confirmations and 0/50 closed trades, so a
  responsible forward-success ETA cannot yet be inferred.
- **Roadmap-wide risk traceability refreshed:** all 22 registered risks now map
  to a present control, residual gap, and named evidence gate in
  `RISK_CONTROL_TRACEABILITY.md`: 6 implemented/monitored, 4 partial active,
  12 deferred, and none unowned. The map preserves the user's saved concerns
  without promoting research hypotheses or opening order authority.
- **Post-audit runtime check (`2026-09-27T22:48Z`):** HTF supervisor, both
  dependence panels, and strategy pipeline were fresh at full 100-symbol
  coverage; genuine confirmations remained 1/30 with 100% quote/L1/depth
  capture on that single eligible event and zero unresolved gaps. Derivatives
  showed 393/393 complete panels, a 26/288 genuine-LIVE suffix, 393/8,653 OI
  panels, minimum funding 9/91, fresh worker/supervisor/backup, SQLite `ok`,
  zero unresolved gaps, and all order/annotation authority false. Aggregate
  derivatives status remains `DEGRADED` because historical attestation gaps
  and natural warm-up gates are incomplete, not because the collector is down.
- **Extended-soak telemetry implemented and tested:** both supervisors now add
  observation-only child RSS/handle and availability-based stream-age facts to
  their existing heartbeat. The derivatives REST client also records attempts,
  successes, 418/429, other HTTP errors, retries, terminal failures, budget
  waits, and a coarse HTTP-Date clock offset. Telemetry cannot alter restart or
  trading decisions. `LOCAL_ONLY` truthfully preserves the absent off-host
  dead-man gap. The affected launch-manifest operational sources were re-hash-
  sealed without changing research semantics or opening annotation/outcomes.
- **Extended-soak deployment proof (`2026-09-28T14:34Z`):** scoped restarts of
  the two existing supervisors loaded the committed telemetry without an extra
  watchdog or collector. HTF market/strategy streams were fresh; its child used
  about 6.2 MB RSS and 61 handles. The derivatives child also used about 6.2 MB
  RSS/61 handles; its first natural cycle reported 397/397 successful requests,
  zero 418/429/network retries/terminal failures, fresh venue flow, and a coarse
  -1.74 second clock offset within the 2-second boundary. Both real-order flags
  remained false. `LOCAL_ONLY` is the only derivatives soak limitation; HTF
  additionally keeps request/clock sources explicitly unavailable.
- **Append-only soak proof (`2026-09-28T17:41Z`):** after the final committed
  reload, both supervisors wrote a full telemetry sample into their existing
  durable `HEALTH_ATTESTATION`. HTF and derivatives children were near 6.24 MB
  RSS/61 handles. Derivatives recorded 15,383/15,383 successful requests with
  zero 418/429/other HTTP errors, network retries, terminal failures, or budget
  waits; coarse clock offset was -1.56 seconds. Both tasks remained running,
  observation-only, and real-order submission false.
- **Exact next gate:** accumulate append-only six-hour soak attestations and
  review resource/request/clock trends after at least 24 hours and across the
  next natural restart. Off-host monitoring remains a separately authorized
  infrastructure task. Continue natural recovery/warm-up meanwhile; do not
  synthesize telemetry history or make these observations strategy gates.
- **Soak trend checkpoint complete:** the frozen read-only evaluator now
  automates that 24-hour review. Per collector it requires five samples, three
  same-process deltas, bounded attestation gaps, and a restart transition; it
  checks RSS/handle growth, clock drift, request-error increments, malformed
  evidence, and counter regression. Process changes permit legitimate counter
  resets. The first real report is `COLLECTING`: HTF and derivatives each have
  1/5 full samples, zero elapsed span, no warning, and all authority false. The
  unified forward bundle exposes it without treating collection as edge failure.
- **Next parallel outcome-free task:** define a provider-neutral off-host
  dead-man delivery and incident contract (signed freshness payload, receiver
  independence, alert deduplication, recovery acknowledgment, secret boundary,
  and failure drills). Do not provision a service, transmit data, or add
  credentials without explicit user infrastructure approval. Natural soak,
  forward, recovery, and derivatives warm-up remain controlling evidence.
- **Off-host dead-man contract complete:** the frozen reference implementation
  now validates an exact-field HMAC-SHA256 freshness envelope, UTC freshness,
  emitter/collector identity, and strictly increasing sequence. Receiver state
  deduplicates repeated silence into one stable incident; recovery needs two
  consecutive healthy deliveries and explicit matching acknowledgment. The
  checked-in policy is deliberately `UNPROVISIONED` with null endpoint, key ID,
  and secret reference. No service was selected, no credential or data was
  transmitted, local telemetry remains `LOCAL_ONLY`, and every strategy,
  restart, paper-order, and real-order authority flag remains false.
- **Post-contract runtime check (`2026-09-28T18:05Z`):** both Windows scheduled
  supervisor tasks were `Running` and their process trees matched the expected
  supervised launcher/child shape without a second directly launched
  collector. HTF was `FRESH` at 100/100 with one genuine confirmation, complete
  quote/L1/depth capture on that one-event denominator, and zero unresolved
  gaps. Derivatives worker/supervisor were `FRESH`, SQLite was `ok`, unresolved
  gaps were zero, and all order authority was false. Its 24-hour LIVE suffix
  was 52/288, 30-day warm-up 486/8,653, and minimum funding 12/91. Aggregate
  operational attention still reflects historical attestation continuity and
  unfinished natural warm-up, not an active crash.
- **Next parallel outcome-free task:** audit and instrument the HTF public-data
  request boundary so HTTP rejection/retry/budget and coarse venue-clock facts
  are no longer `UNAVAILABLE`. Preserve current collection behavior and add no
  automatic restart, external service, strategy, annotation, or order
  authority. Off-host deployment remains blocked on explicit user
  infrastructure approval; natural soak and forward/warm-up collection continue.
- **HTF request/clock telemetry complete and deployed:** all active public REST
  routes now emit one atomic process-local snapshot with attempts, successes,
  418/429/other HTTP errors, network/parse/terminal failures, actual retry
  policy, and rate-budget state. The supervisor validates closed authority and
  a unique inherited spawn identity while retaining the real worker PID, so
  Windows venv launcher/worker PID chains cannot create false acceptance.
  HTTP-Date telemetry stores raw offset, RTT, conservative whole-second plus
  half-RTT uncertainty, observation age, and the effective deviation used for
  warnings. It cannot alter requests, restart decisions, strategy, or orders.
- **Deployment finding and correction:** the first real reload exposed the
  Windows launcher/worker PID split and correctly failed `PID_MISMATCH`; a
  unique spawn-identity contract replaced the invalid direct-PID assumption.
  The next real sample exposed HTTP-Date quantization at the two-second warning
  edge; raw evidence was preserved and an explicit uncertainty bound replaced
  the false-precision comparison. Both corrections were separately tested,
  committed, pushed, and reloaded rather than bypassed.
- **Post-HTF-telemetry runtime proof (`2026-09-28T19:31Z`):** the current spawn
  identity matched, request source was `AVAILABLE`, and the warm-up/bridge made
  200/200 successful public REST requests with zero 418, 429, other HTTP,
  network, parse, terminal failure, or retry events. Retry policy is truthfully
  `NONE`; rate budget is truthfully `NOT_CONFIGURED`. Raw clock offset was
  -1.508 seconds with 1.203 seconds uncertainty and 0.305 seconds effective
  deviation, therefore `WITHIN_LIMIT`. HTF remained `FRESH` at 100/100 with
  zero unresolved gaps; derivatives worker/supervisor were `FRESH`, SQLite was
  `ok`, gaps were zero, LIVE was 69/288, OI 504/8,653, and funding 12/91. Both
  real-order authorities remained false. Aggregate attention still reflects
  natural warm-up/history, not an active crash.
- **Next parallel outcome-free task:** freeze an HTF weighted public-request
  budget and bounded `Retry-After`/jittered-backoff contract, then exercise
  synthetic 429/418/network/reconnect storms before changing deployed request
  behavior. Preserve the 100-symbol opportunity supply, serialize recovery
  pressure, and do not add account/order budgets, strategy authority, or live
  orders. Natural soak, forward, and derivative warm-up remain controlling.
- **OI-policy deployment verified:** at `2026-09-27T07:59Z`, only the
  derivatives task was restarted so its persistent process loaded the corrected
  8,653-panel policy. The worker returned `FRESH`, `OBSERVATION_ONLY`, and real
  orders false. The next read-only checkpoint reported 99 complete panels, an
  85-panel prefix, 12-panel LIVE suffix, 116 missing outage-backlog panels,
  minimum funding 7/91, and `quick_check=ok`. Historical attestation gaps keep
  the aggregate status `DEGRADED`; this is not evidence of a current crash.
- **Latest runtime check (`2026-09-27T08:20Z`):** HTF is `FRESH/MONITOR`; the
  derivatives worker is `FRESH`, SQLite is `ok`, and real orders are false.
  Recovery advanced complete panels 99 -> 106 and contiguous prefix 85 -> 89,
  while missing outage panels fell 116 -> 113. The post-restart/recovery LIVE
  suffix is 3 and must accumulate naturally; aggregate `DEGRADED` remains
  historical/backlog evidence rather than a current worker failure.
- **Post-raid runtime check (`2026-09-27T08:45Z`):** both workers remain fresh,
  SQLite is `ok`, and real orders are false. Recovery advanced complete panels
  106 -> 116 and prefix 89 -> 94, reduced missing panels 113 -> 108, and rebuilt
  the LIVE suffix 3 -> 8. The aggregate degraded label remains historical/
  backlog evidence, not a current crash.
- **Post-MSS runtime check (`2026-09-27T09:43Z`):** HTF and derivatives workers
  remain fresh, SQLite is `ok`, and real orders are false. Complete panels are
  140, prefix 106, missing outage panels 96, LIVE suffix 20, and minimum
  funding 8/91. Aggregate degraded status remains historical/backlog evidence.
- **Post-FVG runtime check (`2026-09-27T10:25Z`):** HTF remains `FRESH/MONITOR`;
  the derivatives worker and supervisor are `FRESH`, SQLite is `ok`, and real
  orders are false. Complete panels are 156, prefix 114, missing outage panels
  88, LIVE suffix 28, and minimum funding 8/91. Aggregate degraded status still
  reflects historical attestation and unfinished warm-up, not a current crash.
- **Post-retrace runtime check (`2026-09-27T10:54Z`):** HTF remains
  `FRESH/MONITOR`; derivatives worker/supervisor are `FRESH`, SQLite is `ok`,
  unresolved gaps are zero, and real orders are false. Complete panels are 168,
  prefix 120, missing outage panels 82, LIVE suffix 34, and minimum funding
  8/91. Aggregate degraded status remains historical/warm-up evidence.
- **Post-entry-reference runtime check (`2026-09-27T10:59Z`):** HTF remains
  `FRESH/MONITOR`; derivatives worker/supervisor are `FRESH`, SQLite is `ok`,
  unresolved gaps are zero, and real orders are false. Complete panels are 170,
  prefix 121, missing outage panels 81, LIVE suffix 35, and minimum funding
  8/91. Aggregate degraded status remains historical/warm-up evidence.
- **Post-structural-stop runtime check (`2026-09-27T11:13Z`):** HTF remains
  `FRESH/MONITOR`; derivatives worker/supervisor are `FRESH`, SQLite is `ok`,
  unresolved gaps are zero, and real orders are false. Complete panels are 176,
  prefix 124, missing outage panels 78, LIVE suffix 38, and minimum funding
  8/91. Aggregate degraded status remains historical/warm-up evidence.
- **Post-causal-target runtime check (`2026-09-27T11:22Z`):** HTF remains
  `FRESH/MONITOR`; derivatives worker/supervisor are `FRESH`, SQLite is `ok`,
  unresolved gaps are zero, and real orders are false. Complete panels are 179,
  prefix 126, missing outage panels 76, LIVE suffix 39, and minimum funding
  8/91. Aggregate degraded status remains historical/warm-up evidence.
- **Post-payoff-geometry runtime check (`2026-09-27T11:52Z`):** HTF remains
  `FRESH/MONITOR`; derivatives worker/supervisor are `FRESH`, SQLite is `ok`,
  unresolved gaps are zero, and real orders are false. Complete panels are 191,
  prefix 132, missing outage panels 70, LIVE suffix 45, and minimum funding
  8/91. Aggregate degraded status remains historical/warm-up evidence.
- **Post-cost-stress runtime check (`2026-09-27T12:51Z`):** HTF remains
  `FRESH/MONITOR`; derivatives worker/supervisor are `FRESH`, SQLite is `ok`,
  unresolved gaps are zero, and real orders are false. Complete panels are 214,
  prefix 143, missing outage panels 59, LIVE suffix 57, and minimum funding
  8/91. Aggregate degraded status remains historical/warm-up evidence rather
  than a current worker failure.
- **Post-lifecycle-assembler runtime check (`2026-09-27T13:19Z`):** HTF remains
  `FRESH/MONITOR` with 100/100 symbols; derivatives worker/supervisor are
  `FRESH`, SQLite is `ok`, unresolved gaps are zero, and real orders are false.
  Complete panels are 226, prefix 149, missing outage panels 53, LIVE suffix
  63, and minimum funding 8/91. Aggregate degraded status remains historical/
  warm-up evidence rather than a current worker failure.
- **Post-funding-state-machine runtime check (`2026-09-27T13:41Z`):** HTF
  remains `FRESH/MONITOR` with 100/100 symbols; derivatives worker/supervisor
  are `FRESH`, SQLite is `ok`, unresolved gaps are zero, and real orders are
  false. Complete panels are 234, prefix 153, missing outage panels 49, LIVE
  suffix 67, and minimum funding 8/91. Aggregate degraded status remains
  historical/warm-up evidence rather than a current worker failure.
- **Post-orchestrator runtime check (`2026-09-27T18:36Z`):** HTF remains
  `FRESH/MONITOR` at 100/100 with one genuine LIVE confirmation, 100% quote/L1/
  depth capture on that one-event denominator, and zero unresolved gaps. Both
  order authorities remain false. Derivatives worker/supervisor, backup, and
  SQLite are fresh/verified/`ok`; all 343 expected panels are complete with no
  missing panel, the genuine LIVE suffix is 127/288, 30-day warm-up is
  343/8653, and minimum funding is 9/91. Aggregate `DEGRADED` is attributable
  to historical attestation gaps and incomplete warm-up, not a current crash.
- **Post-cohort runtime check (`2026-09-27T19:11Z`):** HTF remains
  `FRESH/MONITOR` at 100/100 with one genuine LIVE confirmation, complete
  quote/L1/depth capture on that one-event denominator, and zero unresolved
  gaps. Derivatives worker/supervisor, backup, and SQLite are fresh/verified/
  `ok`; 349/349 expected panels are complete, missing panels remain zero, the
  genuine LIVE suffix is 133/288, warm-up is 349/8653, and funding is 9/91.
  Both real-order authorities remain false; `DEGRADED` remains historical
  attestation/incomplete-warm-up evidence rather than a current crash.
- **Post-runner runtime check (`2026-09-27T19:24Z`):** HTF remains
  `FRESH/MONITOR` at 100/100 with one genuine LIVE confirmation, complete
  quote/L1/depth capture on that one-event denominator, and zero unresolved
  gaps. Derivatives worker/supervisor, backup, and SQLite are fresh/verified/
  `ok`; all 352 expected panels are complete, missing panels remain zero, the
  genuine LIVE suffix is 136/288 (47.22%), warm-up is 352/8653 (4.0679%), and
  minimum funding is 9/91. Both real-order authorities remain false;
  `DEGRADED` still reflects historical attestation and immature warm-up, not a
  current crash.
- **Post-launch-dry-run runtime check (`2026-09-27T19:46Z`):** HTF remains
  fresh at 100/100 with one genuine LIVE confirmation and complete quote/L1/
  depth capture on that denominator. Derivatives worker/supervisor and SQLite
  are fresh/`ok`; all 356 expected panels are complete, missing panels remain
  zero, the genuine LIVE suffix is 140/288, warm-up is 356/8653, and minimum
  funding is 9/91. The dry run read metadata and backup bytes only; both real
  order authorities remain false.
- **Post-cutoff-provenance deployment (`2026-09-27T20:34Z`):** the derivatives
  supervisor and worker are `FRESH`, the latest run is `COMPLETE` with zero
  failures, unresolved gaps remain zero, and real-order submission is false.
  Windows shows the expected venv launcher/child process chain under the one
  scheduled supervisor, not an independently started collector. The schema-v2
  backup and readiness checkpoint identities reconcile exactly.
- **Recovery proof after deployment (`2026-09-27T20:42Z`):** a transient DNS
  failure affected only `ZENUSDT` OI at the `20:30Z` panel. The collector made
  the run explicitly `DEGRADED` with one unresolved gap; the next oldest-first
  cycle recovered exactly that fact, completed `20:35Z` with zero failures,
  and restored 368/368 contiguous panels with no missing panel or unresolved
  gap. Because recovered data cannot count as LIVE, the active LIVE suffix is
  correctly reset to one panel. HTF remains fresh at 100% coverage with one
  genuine confirmation and complete capture; all order authority remains
  false.
- **Silent-degradation guard complete:** the derivatives supervisor no longer
  treats every fresh heartbeat as healthy. `DEGRADED` runs, positive failure
  or unresolved-gap counts, unverified backups, failed database quick-check,
  schema mismatch, and unsafe paper-order authority receive explicit reason
  codes. They create a health transition/attestation but do not cause a restart
  loop; stale, unsafe, or non-terminal heartbeats remain restart-eligible.
- **Durable-event and missed-panel audit complete:** the readiness checkpoint
  now validates supervisor sessions, child starts, restart requests, health
  transitions, authority, malformed events, and maximum attestation gaps.
  During controlled deployment it exposed an unrecorded skipped `15:25Z`
  panel. The collector initially performed 12-interval exact-target catch-up,
  capped at one full target per cycle, uses the actual OI event timestamp for
  gap identity, preserves late facts as
  `RECOVERED`, and excludes the newest target from catch-up. Initial activation
  recovered `15:25Z`; an upper-bound defect also caused `15:40Z` and `15:45Z`
  to be recovered before correction. Those immutable quality labels remain
  visible and do not count as LIVE uptime. The genuine 24h gate now measures
  the contiguous all-LIVE suffix after `15:45Z`; research completeness and LIVE
  operational continuity are separate metrics.
- **Automatic readiness evidence complete:** the existing sidecar supervisor
  now evaluates the read-only readiness checkpoint every 900 seconds, updates
  the latest ignored report atomically, and appends a compact
  `READINESS_ATTESTATION` to the durable supervisor journal. Failures append
  `READINESS_ATTESTATION_FAILED` and never directly restart a healthy child.
  No additional scheduled task or trading authority was introduced.
- **Sleep/outage recovery hardening:** on `2026-09-27`, both supervisors
  resumed after an approximately ten-hour collection interruption, classified
  their children stale, and issued scoped restart requests. HTF startup
  recovery restored ten hourly bars per symbol as `RECOVERED`. The derivatives
  sidecar resumed the newest LIVE cycle, but its former 12-interval catch-up
  horizon could not reach the oldest outage boundary. Recovery is now pinned
  to the `2026-09-26T14:00:00Z` forward epoch, bounded to 8,640 five-minute
  intervals (30 days), oldest-first, and capped at one target per cycle. The
  deployed heartbeat has now proved that contract: the first run recovered 198
  facts for `20:00Z`/`20:05Z` as `RECOVERED`, separately stored the current
  `06:45Z`/`06:50Z` panel as `99/99 LIVE`, and reported zero failures. At the
  subsequent checkpoint 127 historical panels remained, both sidecar
  heartbeats were fresh, SQLite was `ok`, and real-order authority was false.
  Continue checking that the backlog drains without recovered panels entering
  the LIVE suffix.
- **Remaining decision path:** eight conditional gates precede limited-live
  review: intake/charter; causal semantics/prefix tests; blind 100-symbol
  supply/payoff preflight; chronological cost-aware OOS; isolated forward
  shadow; 30-confirmation operational gate; 50-closed-trade forward edge and
  1x/2x/3x stress gate; demo reconciliation plus explicit user approval. A
  failed early gate closes the candidate, so not all eight are guaranteed work.
- **Parallel task:** keep the HTF forward operational/edge program collecting
  and continue read-only health checks. Do not consume EXP-0038 held-out symbols
  or use a risk overlay to rescue its negative development signal.
- The initial audit inventory now also preserves four explicit concerns:
  irreducible novel-regime/model risk, a break-even live-friction margin,
  outcome-blind design bias, and multi-playbook interaction/state-space risk.
  `MI-20` makes deterministic interaction safety mandatory before separate
  playbooks may share paper or live portfolio state.
- The inventory additionally records toxic/passive fills, order-book vacuums,
  effective-sample and multiple-testing loss, cross-margin/liquidation,
  compounding drift, resource/database/socket/clock failures, and
  venue/custody/regulatory dependency. These are assigned to readiness gates;
  they do not displace the queued EXP-0038 blind feasibility work.
- Existing code already delays strict 2-left/2-right swings until the final
  right-hand bar is available, has closed-bar/future-suffix invariance tests,
  and tests London winter/summer DST conversion. The risk register now
  requires a complete EXP-0038 derived-fact causality matrix before outcomes,
  a shared weighted API/order throttler before demo/live use, transition-day
  session tests, and an explicit last/mark/index trigger-source contract.
- **Parallel invariant:** the existing HTF shadow collector continues unchanged;
  EXP-0038 has no strategy, risk, portfolio, execution, Telegram, or order
  authority.

The material strategy-development program is saved in
`docs/STRATEGY_MATERIAL_IMPROVEMENT_PLAN.md`. It is a research queue, not
permission to modify the running baseline. The expanded queue now includes
falsification/placebo controls, parameter-topology stability, concurrency and
opportunity cost, cross-venue portability, leverage-crowding context, edge-decay
monitoring, adversarial tail execution, missing-not-at-random audits, and a
bounded research budget. Resume EXP-0038 first; do not skip ahead to these
outcome-bearing themes.

The user's target requirement is also preserved in
`docs/TARGET_AND_EXIT_RESEARCH.md`: avoid friction-dominated “sinek ısırığı”
trades by defining TP from causal liquidity/structure destinations and net R.
The current feasibility step records 2R/3R and target-room facts only; it must
not select or optimize an exit before the outcome experiment is preregistered.

The next architectural recommendation is saved in
`docs/THESIS_INTEGRITY_AND_ABSTENTION.md`. It makes the full causal trade thesis
and the explicit choice not to trade observable, preserves rejected candidates,
and adds sequential-evidence discipline for recurring forward reviews. It is a
future research contract; the current queued EXP-0038 feasibility task remains
first.

Opportunity-supply requirements are saved in
`docs/OPPORTUNITY_FREQUENCY_GOVERNANCE.md`. The project must avoid both a
one-or-two-trades-per-year primary engine and a saturated spam funnel. Frequency
is created through the 100-symbol universe and independent playbooks, never by
forcing a trade. The blind feasibility report now includes annualized-equivalent
stage counts, interarrival time, longest drought, and concentration. Continue
with the saved risk audit; do not reinterpret those counts as edge.

Persistent agent continuity is anchored by `AGENTS.md` and
`docs/PROJECT_ARCHITECT_MEMORY.md`. Every new terminal/session must read that
memory and this handoff, revalidate Git/runtime facts, and resume the exact
queued task.

1. Confirm `git status --short` is clean and `HEAD` equals `origin/main`.
2. Inspect the scheduled task, supervisor heartbeat, exact process tree, and
   latest collector log. A fresh heartbeat plus a fresh complete 100-symbol
   panel is stronger evidence than a remembered PID.
3. If supervision is not installed, use
   `scripts/install_shadow_supervisor_task.ps1 -StartNow`. Never start a second
   direct collector beside the supervised instance; the singleton lock is the
   fail-closed backstop.
4. Run `scripts/run_forward_checkpoint_bundle.py` for one read-only snapshot of
   every active gate. It explicitly includes both EXP-0028 core-60 and
   EXP-0028B 100-symbol dependence panels, plus EXP-0030/32/33/34/35/36/37 and
   the operational funnel, plus the independent derivatives-sidecar readiness
   checkpoint. Its generated files live under ignored `artifacts/`.
5. Preserve all SQLite facts. Do not reset, backfill as `LIVE`, or reinterpret
   recovered observations.
6. Preserve EXP-0038 as terminal `INCONCLUSIVE`; do not rerun, overwrite, or
   open its held-out outcomes.
7. Continue monitoring and reliability work. Prepare no SR-03 challenger or
   EXP-0036-derived regime veto until the corresponding preregistered evidence
   gates permit descriptive review and a separate ablation is registered.

The supervisor event audit is sparse by design: it records process starts,
panel-health transitions, restart requests, and graceful stops, but not routine
heartbeats. It has no strategy, Telegram, portfolio, execution, or order
authority.

## Verified test state

The last full suite completed with **788 passed** after closed-backup causal
cutoff provenance, backup/readiness reconciliation, launch-gate coverage, and
periodic metadata-only launch-status automation, unified read-only launch/
derivatives-readiness observability, extended-soak telemetry, and the read-only
24-hour soak-trend checkpoint, provider-neutral off-host dead-man contract, and
spawn-bound HTF public-request/coarse-clock telemetry were added.
Funding-tail, funding-episode, contract-OI,
volume, raid, MSS, FVG ownership, first-retrace, next-open, stop, target, payoff,
cost-stress, episode-lifecycle, and snapshot-orchestration primitives plus
their frozen semantics all validate. The
targeted sleep/outage recovery suite completed with **28 passed**.
The suite has
four existing FastAPI deprecation warnings and no failures.
The blind validator additionally compared **83** real BTC prefix-terminal facts
without mismatch. No test failure is open.

## Latest checkpoint — HTF public-request resilience freeze

- The user's earlier “future failure” concern about API bans and reconnect
  storms is `OPS-03`; this checkpoint directly implements its next design gate.
- `htf-public-request-resilience-v1` is frozen, tested, and now **deployed**. It
  covers only idempotent Binance USD-M public
  market-data GETs and has no strategy, restart, account, order, or Telegram
  authority.
- The HTF share is 600 request weight per rolling minute. Together with the
  derivatives sidecar's independent 600 ceiling, configured project traffic
  retains 50% headroom against the documented 2,400 IP-wide reference because
  unrelated same-IP use cannot be observed centrally.
- The retry contract permits at most three attempts, uses 1s/2s bounded local
  exponential backoff plus at most 250ms injected jitter, treats a valid 429
  `Retry-After` as a floor, and never immediately retries 418. A 418 opens a
  fail-closed circuit for the venue duration or a two-minute default.
- The recovery contract is a bounded, deduplicated, one-at-a-time FIFO for all
  100 symbols. Duplicate reconnect submissions do not multiply work; overflow
  is an explicit failure and never a silent symbol drop.
- The focused integration suite is **45 passed** and the full suite is **776 passed** with
  the four pre-existing FastAPI deprecation warnings and no failures.
- **Deployment proof (`2026-09-28T20:50Z`):** adapter-level 429, 418,
  network-exhaustion, circuit-rejection, route-weight, queue, config, and
  supervisor tests pass. The controlled supervisor restart completed 100/100
  warm-up with 10,000 recent candles and zero failures, repaired all 100 HTF
  history bridges in serial order, and connected the 100-symbol WebSocket.
  Schema-v2 runtime telemetry is `AVAILABLE` and records 200/200 successful
  requests, active bounded retry policy, configured 600-weight/minute budget,
  and zero wait/retry/418/429/network/parse/circuit/terminal counts. Real orders
  remain false.
- **Natural continuity proof (`2026-09-28T21:00Z` observation):** the first
  post-deployment H1 close produced a complete `20:00Z` event panel with 100/100
  market rows and 100/100 strategy evaluations, no missing symbols, no bad
  strategy status, fresh request telemetry, and real orders false. Recovered
  history remained recovery evidence rather than being relabelled `LIVE`.
- **Exact next gate:** continue natural derivatives recovery, six-hour soak
  attestations, and forward evidence without changing the strategy. Public-data
  `OPS-03` is operationally accepted. Authenticated account/order budgets,
  reconnect deduplication, and staged account recovery remain a mandatory
  demo-venue reconciliation gate and must not be pulled into the current phase.
- **Runtime revalidation (`2026-09-28T20:05Z`):** HTF supervisor and collector
  are `FRESH`; the latest market and strategy panels are complete for 100/100
  symbols through `19:00Z`, all 974 recorded HTF gaps are fully recovered, the
  one genuine LIVE confirmation retains 100% quote/L1/depth capture, public
  REST telemetry remains 200/200 with zero 418/429/network/terminal failures,
  and real orders are false. The derivatives supervisor/worker are also fresh,
  the latest `19:55Z` panel completed 99/99 with zero failures, request
  telemetry is 11,810/11,810 with zero rejection/retry/failure counts, SQLite
  is `ok`, and orders are false. Its readiness remains `DEGRADED` because 61
  panels from the prior computer-off outage are still outside complete
  continuity and historical attestation gaps remain; the current run recovered
  exactly one oldest target (198 kline/OI facts) under the frozen one-target-
  per-cycle contract. This is an active bounded recovery backlog, not a current
  worker or venue-request failure.

## Latest checkpoint — reliable-altcoin breadth acceleration

- Core-100 remains immutable. The new `reliable-altcoin-discovery-v1` policy
  observes all active Binance USD-M USDT perpetuals without changing strategy,
  portfolio, forward gates, Telegram, or order authority.
- The first real point-in-time census at `2026-09-28T21:18:28Z` found 525
  active non-stable contracts: 99 active Core-100 members, 137 non-core
  provisional extensions, and 289 observe-only contracts. `STGUSDT` is the one
  fixed core member absent from active inventory; it was not silently replaced.
- Provisional means only listed at least 180 days and current 24-hour quote
  volume at least $5m. Reliability still requires 12 of 14 daily observations,
  median/daily liquidity floors, 99.5% H1 continuity, at least 90% quote/L1/
  depth capture, bounded spread, and bounded $10k depth slippage. New membership
  is prospective and frozen for a minimum 30-day epoch; recovery is never LIVE.
- Capacity projection for 99+137 symbols is 236 symbols, at least three
  100-symbol shards, 472 nominal startup GETs, 944 nominal request weight, and
  2,832 conservative bridge weight. The 600-weight/minute policy therefore
  requires staged recovery across at least two nominal or five conservative
  budget windows. A single combined stream and burst deployment are forbidden.
- Focused discovery/automation tests pass and the full suite passes 798/798.
  The real census
  created the first immutable daily local snapshot. The active Shadow Motor was
  not restarted and remains FRESH at 100/100 market plus strategy coverage,
  one genuine confirmation, zero unresolved gaps, and real orders false.
- **Exact next gate:** accumulate the longitudinal discovery census while an
  isolated no-order capacity harness proves three-shard WebSocket continuity,
  startup recovery time, CPU/RSS, database growth, and rate-budget behavior.
  Only then may a fixed prospective extension epoch be proposed for explicit
  review. Continue Core-100 forward and derivatives warm-up in parallel.
- A second same-day reading moved the provisional count from 137 to 136 and was
  retained only as the latest artifact; it could not overwrite the first daily
  snapshot. This observed rank-boundary churn is direct evidence for the 12-of-
  14 longitudinal gate. The latest deterministic plan contains two additional
  non-core shards of 100 and 36 symbols; both remain explicitly not deployed.
- The first isolated concurrent WebSocket probe passed. Shard 01 connected in
  0.92 seconds and received 820 messages from 97/100 configured symbols; shard
  02 connected in 1.14 seconds and received 113 messages from 27/36 symbols.
  No unexpected symbol appeared. CPU time was 0.77 seconds and traced peak
  allocation 2.36 MB over the approximately 30-second process. This validates
  connection identity and short load only, not silent-symbol or 24-hour health.
- The limited-user Windows task `ICT Reliable Altcoin Daily Census` is installed
  for 03:10 Europe/Istanbul with start-when-available and ignore-new semantics.
  Its first explicit run completed at `2026-09-28T21:37:06Z` with task result
  zero, atomic status `COMPLETE`, observation-only authority, and real orders
  false. Missing computer-off dates remain missing evidence; they are not
  synthesized on resume.
- The 14-snapshot longitudinal evaluator is implemented and runs after every
  successful scheduled census. It rejects duplicate UTC days, does not fill
  missing dates, separately requires the frozen liquidity and execution-quality
  thresholds, and exposes per-symbol reason codes. The first real report is
  `COLLECTING_LONGITUDINAL_CENSUS` at 1/14 distinct UTC days, 426 non-core
  symbols observed, zero admissions, and no deployment/order authority.
- **Exact next gate:** implement an extended isolated shard soak that measures
  per-symbol message continuity,
  reconnect/24-hour boundary behavior, full process RSS/handles, database
  growth, and rate-budget recovery. Do not attach provisional shards to the
  strategy collector before both gates pass and their fixed epoch is reviewed.
- The isolated soak implementation is complete. Its hash-frozen first plan has
  135 provisional symbols in two shards. A 20-second live smoke connected both,
  received 639 messages from 133 symbols, observed zero unexpected symbols and
  zero connection errors, made zero REST calls, and kept orders false. Status
  is correctly `COLLECTING`; 24-hour span, natural reconnect, closed-H1 storage,
  and long-run resource gates remain open.
- Discovery Shadow is explicitly registered in `docs/DISCOVERY_SHADOW.md` as a
  later separate observation-only lane. It requires longitudinal admission,
  soak review, fixed membership, and 10/25/full canaries. It cannot affect the
  Core-100 collector, strategy, actionable alerts, or orders.
- **Exact next gate:** keep the scheduled isolated soak running to its real
  24-hour/reconnect checkpoint while the daily 14-day census accumulates. Then
  review the evidence; do not deploy Discovery Shadow early.
- The limited-user Windows task `ICT Reliable Altcoin Shard Soak` is installed
  and currently running. It starts at logon, starts when available, ignores a
  duplicate launch, and restarts after failure. The visible venv launcher/child
  process pair is one scheduled workload; do not start a direct second runner.
  Readiness uses the latest uninterrupted attestation suffix: an old outage is
  counted but does not permanently poison a later genuine 24-hour window.
- Strategy scouting is saved in `STRATEGY_SCOUTING_CROSS_MARKET_V1.md`. Keep
  the Scalper Tolga/Visivero-inspired FR/OI exhaustion candidate first; do not
  create a redundant FR/OI strategy or assign another EXP. The only queued
  complementary question is whether an ICT raid is broad price discovery or a
  perp-only dislocation. Current sidecar data lack synchronized spot flow, so
  a later 10-symbol observation-only feasibility pilot is required before
  semantics or outcomes. OI integrity, variable funding clocks, and post-fill
  flow toxicity are safeguards, not directional features.
- The user's three additional external ideas are saved, with corrections, in
  `EXTERNAL_IDEA_TRIAGE_CVD_BASIS_EXECUTION.md`. Do not code them on restart.
  Absorption is a future proxy/ablation and never iceberg proof; basis carry is
  a separate non-zero-risk sleeve; adaptive post-only repricing is a later
  total-cost execution experiment. Resume the exact soak/census and active
  derivative-crowding order before any of these conditional gates.
- Latest discovery-soak evidence at this checkpoint: 1,775-second contiguous
  span, 135/135 current coverage, 14,279 messages, two shard connections, zero
  errors/unexpected symbols/REST calls, and orders false. `closed_h1_rows=0`
  and reconnect/24-hour gates remain naturally incomplete, so status is
  correctly `COLLECTING`.

## Latest handoff — discovery-soak ghost-socket repair

- After the computer-off interval, the old soak process resumed with two
  sockets nominally connected but stale `0/135` coverage and almost no message
  progress. The receiver previously continued forever on five-second timeouts,
  so WebSocket liveness could not recover from this ghost-socket state.
- The runner now reconnects after 60 seconds of total stream silence, exposes
  `silence_reconnect_count`, and validates that this watchdog fires before the
  900-second symbol-staleness boundary. Transport errors remain separately
  attributable.
- A unique `run_id` is persisted on every attestation. The evaluator starts a
  new evidence suffix at a process restart but retains old samples and reports
  both historical gaps and historical process restarts. No evidence was
  deleted or rewritten.
- The Windows task was restarted with the new code at
  `2026-09-29T09:58:00Z` and is running observation-only. The initial sample is
  intentionally pre-connection (`0/135`, zero messages/connections). The next
  sample at `10:03:00Z` is healthy: `135/135` current coverage, 20,555 messages,
  two connections, 135 closed-H1 rows, zero connection errors, zero silence
  recoveries, zero REST calls, and real orders false.
- Exact next action: do not restart again; allow the fresh run suffix to reach
  the real 24-hour,
  reconnect, closed-H1, and resource-growth gates while the 14-day census
  continues. Discovery Shadow remains undeployed.
- Verification: focused soak tests `8 passed`; full suite `802 passed`, four
  existing FastAPI deprecation warnings, no failures. Real orders remain false.
- Integrity repair: the two recent references appended to the hash-pinned
  material-improvement plan were removed so all frozen experiment source hashes
  again validate. The referenced research itself remains in
  `STRATEGY_SCOUTING_CROSS_MARKET_V1.md` and
  `EXTERNAL_IDEA_TRIAGE_CVD_BASIS_EXECUTION.md` and is still queued in order.

## Latest handoff — execution-quality prerequisite frozen

- The longitudinal census is now `2/14`, with 426 observed non-core symbols and
  zero admissions as expected.
- Before waiting for day 14, the missing producer behind
  `reliable-altcoin-execution-quality-latest.json` was identified. Volume-only
  admission would have left every otherwise eligible symbol blocked.
- The new frozen contract binds collection to plan SHA
  `634f60d11a13830c263600df20d89a8abd4776ba1be040616a6c77373e2607b6`
  and 135 symbols. It expects `00:30/06:30/12:30/18:30 UTC` buckets, counts
  missed buckets as failed capture, uses a serial 60-weight/minute budget, and
  distinguishes depth receipt from two-sided full $10k fillability.
- Pure loader/aggregation tests pass, and longitudinal admission now emits
  `DEPTH_FULL_FILL_RATE_INSUFFICIENT` rather than treating a shallow but valid
  depth response as executable.
- Full regression verification is `806 passed`, four pre-existing FastAPI
  deprecation warnings, and no failures.
- Exact next implementation: append-only raw bucket collector, deterministic
  H1 completeness accounting, atomic latest-quality report, bounded live smoke,
  then a limited-user schedule. Do not deploy Discovery Shadow or change the
  current strategy while implementing it.

## Latest handoff — execution-quality sampler active

- The exact implementation above is complete. Raw registered buckets are
  exclusive-create under `data/reliable_altcoin_execution_quality`; the latest
  aggregate is atomic and feeds the existing longitudinal evaluator contract.
- Public requests reuse bounded retry/circuit behavior with a process-local
  budget narrowed from 600 to 60 weight/minute. The override can only reduce,
  never enlarge, the deployed public-data ceiling.
- Two-symbol smoke proof (`2026-09-29T10:50:06Z`): 8/8 public requests
  succeeded; quote/L1/depth capture was 2/2; full two-sided $10k fillability was
  1/2, with the shallow symbol explicitly attributed. Orders were false.
- Scheduled task `ICT Reliable Altcoin Execution Quality` is `Ready`, limited
  user, 15-minute repeating UTC dispatcher, `IgnoreNew`, 25-minute limit, and
  `StartWhenAvailable=false`. Off-bucket invocations are verified zero-exit
  no-ops that preserve the last meaningful status.
- Exact next gate: inspect the first natural registered 135-symbol bucket and
  aggregate. Continue the `2/14` census and 24-hour shard soak; Discovery Shadow
  remains undeployed.
- Verification: `810 passed`, four existing FastAPI deprecation warnings, no
  failures.

## Latest handoff — duplicate-bucket and integrity seam closed

- Pre-first-bucket review found and fixed a dispatcher boundary seam: exactly
  `+15m` is now outside the bucket, preventing the next 15-minute wake-up from
  selecting the same interval.
- The immutable output path is checked before any public request. Existing
  evidence produces a zero-exit no-op rather than another 135-symbol scan or a
  false task failure.
- Raw buckets receive strict validation before exclusive-create and during
  aggregate rebuild: timing, plan identity, complete symbol attribution,
  authority, capture/value consistency, and the narrowed request budget are
  mandatory.
- Full regression verification is `812 passed`, with four existing FastAPI
  deprecation warnings and no failures.
- Next: allow the task to collect its first natural full bucket, then inspect
  capture counts, shallow-book attribution, request telemetry, duration, H1
  accounting, aggregate status, and task result.

## Latest handoff — first-bucket health is self-attributing

- At `2026-09-29T11:04Z`, the `12:30Z` bucket was not yet due. No raw bucket or
  aggregate existed, which is the correct state; the scheduled task was `Ready`
  and its latest off-window result was zero.
- The aggregate contract now includes a `latest_bucket` health attestation so
  current capture failures are not confused with deliberately penalized missing
  longitudinal buckets. It reports duration, capture/full-fill counts, reason
  counts, request failures, and bounded rate-budget waits without gaining any
  trading or admission authority.
- Verification is `814 passed`, four existing FastAPI warnings, no failures.
- Exact next action: after the natural `12:30Z` run finishes, validate the raw
  135-symbol bucket, task status, aggregate `latest_bucket`, H1 completeness,
  and request telemetry. Do not manually synthesize or backfill the bucket.

## Latest handoff — sampler cannot be silently hard-killed

- One full pass consumes 810 request weight, so the 60-weight/minute lane is
  expected to take about 13–14 minutes when healthy. Repeated network timeout/
  retry behavior could previously overrun the Windows task's 25-minute limit.
- A 1,200-second monotonic collection deadline now fails through the atomic task
  status before that external hard stop. It is checked before another symbol is
  begun; incomplete collections never create a raw bucket.
- Verification is `815 passed`, four existing FastAPI warnings, no failures.
- Continue with the first natural `12:30Z` bucket inspection; do not force an
  off-schedule run or relax the 60-weight/minute budget.

## Latest handoff — missed scheduled evidence cannot stay silent

- A separate atomic coverage report now checks every registered bucket only
  after its 15-minute start window has closed. It reports captured versus
  missing keys without backfill and without replacing the task failure status.
- The operational epoch is frozen at `2026-09-29T12:30:00Z`. Pre-epoch absent
  buckets remain admission penalties but are not false scheduler incidents.
- Real off-window proof is `COMPLETE_TO_CLOSED_WINDOW` with zero currently due
  operational buckets; authority is observation-only and orders are false.
- Verification is `816 passed`, four existing FastAPI warnings, no failures.
- Exact next action remains the natural first bucket: inspect the raw sample and
  aggregate after completion, then confirm coverage recognizes it after the
  `12:45Z` close boundary.

## Latest handoff — Reliable Altcoin visible in the main monitor

- `read_reliable_altcoin_status` now combines soak, 14-day census, task status,
  closed-bucket coverage, and optional aggregate into a compact fail-closed
  observation-only report.
- The forward bundle includes it under
  `parallel_collectors.reliable_altcoins`; `/api/forward-shadow` and the
  `/forward` page show the same operational lane. Unhealthy observability may
  request attention but cannot change trading or admission decisions.
- Real proof is fresh at 135/135 soak coverage, 2/14 census days, zero due/
  missing operational buckets before epoch, no aggregate yet due, and orders
  false. Overall bundle attention still comes from the separately attributable
  derivatives continuity backlog.
- Verification is `819 passed`, four existing FastAPI warnings, no failures.
- Continue with the first natural execution-quality bucket; no strategy,
  Core-100, Discovery Shadow deployment, or order authority was changed.

## Latest handoff — serial scan cannot masquerade as simultaneous

- Every execution-quality symbol row now records collection index and UTC
  capture start/completion. The immutable bucket validator requires a complete
  contiguous serial sequence inside the sample bounds with no overlap.
- Latest-bucket health exposes the full 135-symbol capture span and maximum
  single-symbol duration. Rotation remains deterministic per bucket, allowing
  later position-bias analysis without rewriting evidence.
- Verification is `820 passed`, four existing FastAPI warnings, no failures.
- Let the scheduled task run naturally at `12:30Z`; then inspect row timing,
  capture/fillability, request telemetry, aggregate, and coverage together.

## Latest handoff — first natural bucket passed; denominator repair next

- The first 135-symbol bucket is immutable and valid: 135/135 quote/L1/depth,
  85/135 full two-sided $10k fillability, 540/540 requests, no request errors or
  retries, 793.66-second serial span, and 1/1 coverage with zero missing.
- One soak reconnect recovered to 135/135; orders remain false.
- The impossible census-calendar denominator is fixed. Admission now uses the
  first 56 epoch-bound registered buckets and exact unique H1 closes in the same
  interval; every dispatcher wake rebuilds the aggregate so missed closed
  buckets cannot hide. No raw evidence or threshold changed.
- Real proof after repair: 1/1 bucket, 100% minimum quote/L1/depth and H1
  completeness, `HEALTHY`, orders false. Verification is `823 passed`, four
  existing FastAPI warnings, no failures.
- Continue natural four-bucket/day collection. Do not interpret 85/135 initial
  full-$10k fillability as a final admission result before the frozen window.
- The one recovered soak reconnect remains auditable but does not make current
  135/135 `COLLECTING` health permanently unhealthy. Only current degradation,
  staleness, coverage loss, missing buckets, or authority failure does so. Final
  verification is `824 passed`, four existing FastAPI warnings, no failures.

## Latest handoff — serial-scan position diagnostic

- The execution-quality aggregate now groups each immutable bucket into equal
  `EARLY`/`MIDDLE`/`LATE` collection-index thirds and reports capture,
  full-$10k-fill, spread, slippage, and per-symbol duration metrics. This is
  observation-only and cannot change admission, strategy, portfolio, or order
  decisions.
- The first bucket has 45 rows per cohort and 100% quote/L1/depth capture.
  Full-fill rates are 57.78%/62.22%/68.89%, a range of 11.11 percentage points.
  This is explicitly `COLLECTING`: with one rotation, symbol identity and scan
  position are confounded and no timing-bias conclusion is allowed.
- The frozen 56-bucket schedule was checked prospectively: all 135 symbols are
  exposed to all three position thirds by the end of the window. Only then can
  the diagnostic become `READY_FOR_REVIEW`; missing natural buckets still count
  against the separate capture denominator and are never backfilled.
- Real state at `2026-09-29T13:40Z`: execution coverage remains 1/1 with zero
  missing, census remains 2/14, Discovery Shadow remains undeployed, and real
  orders remain false. Full verification is **827 passed**, with four existing
  FastAPI deprecation warnings and no failures.
- Exact next gate: continue natural collection toward 56 buckets and the 14-day
  census while monitoring position exposure. Do not interpret the first-bucket
  cohort spread as venue edge, admission evidence, or a reason to alter the
  frozen sampler.

## Latest handoff — scan-position diagnostic is dashboard-visible

- The read-only Reliable Altcoin projection and `/forward` dashboard now expose
  the execution scan diagnostic instead of leaving it only in the aggregate
  artifact. The panel shows observed/required rotation buckets and
  `EARLY`/`MIDDLE`/`LATE` full-$10k-fill rates.
- `COLLECTING` is informational and does not create an operational alarm or an
  admission decision. The nested diagnostic must retain explicit false
  admission/order authority; malformed or authority-unsafe content fails the
  unified report closed.
- Real projection proof is fresh `COLLECTING`, execution coverage 1/1 with zero
  missing, scan rotation 1/56, and real orders false. Full verification is
  **829 passed**, with four existing FastAPI deprecation warnings and no
  failures.
- Continue the natural sampler, soak, census, and derivative warm-up. The next
  scan comparison is descriptive until the complete rotation window exists.

## Latest handoff — altcoin admission bottlenecks are attributable

- Reliable Altcoin unified status and `/forward` now show longitudinal
  reason-code counts plus liquidity-ready, execution-pending, and
  admission-ready populations. The dashboard no longer reduces the discovery
  funnel to an unexplained zero-admission count.
- Reason attribution is strictly read-only. Malformed symbol rows or reason
  lists fail the projection closed; blocker counts do not admit, reject, rank,
  or deploy a symbol.
- Real proof remains causally incomplete: 426 non-core symbols are observed at
  2/14 days and all 426 currently carry only
  `LONGITUDINAL_WINDOW_INCOMPLETE`. Liquidity-ready, execution-pending, and
  admission-ready are all zero; this is not evidence that the symbols failed
  liquidity or execution gates.
- Full verification is **830 passed**, with four existing FastAPI deprecation
  warnings and no failures. Real orders remain false.
- Continue natural evidence accumulation. Once the longitudinal window closes,
  the same view will expose actual liquidity and execution blockers without a
  post-hoc reporting change.

## Latest handoff — provisional 12-of-14 feasibility is visible

- Longitudinal rows now record each symbol's maximum attainable liquidity-pass
  days in the current 14-day window and whether the frozen 12-day gate remains
  mathematically possible. The aggregate/dashboard show possible versus
  impossible counts.
- This is a causal progress projection, not an early rejection. Even a symbol
  that can no longer reach 12 passing days keeps
  `LONGITUDINAL_WINDOW_INCOMPLETE` until the natural window closes; the
  projection does not predict median volume or execution quality and cannot
  change admission or order decisions.
- Real 2/14-day proof: 249 symbols are currently 2/2, 45 are 1/2, and 132 are
  0/2 on daily liquidity. With 12 days remaining, all 426 can still reach the
  required 12 passing days; possible/impossible is therefore 426/0 and status
  is `PROVISIONAL`.
- The latest longitudinal artifact was regenerated through the production
  evaluator, unified status reconciles the projection, full verification is
  **832 passed** with four existing FastAPI warnings, and orders remain false.
- Continue the natural census. A future mathematically-impossible count is an
  early health warning for the current window only, never permanent delisting
  or permission to modify the frozen threshold.

## Latest handoff — non-core universe churn is observable

- The longitudinal artifact now records daily non-core populations and exact
  consecutive-day appearances, disappearances, and
  `PROVISIONAL_EXTENSION`/`OBSERVE_ONLY` bucket transitions. Unified status and
  `/forward` show the reconciled stability totals.
- Real two-day evidence contains 426 distinct non-core symbols, all 426 present
  on both days, zero appearances, zero disappearances, and 39 bucket changes.
  This is boundary/liquidity-rank churn, not survivorship attrition and not an
  instruction to change membership.
- Stability output is `PROVISIONAL`, observation-only, and fails closed if its
  counts or authority do not reconcile. It cannot admit, reject, deploy, or
  submit orders. The production longitudinal artifact was regenerated.
- Full verification is **834 passed**, with four existing FastAPI warnings and
  no failures; orders remain false.
- Parallel operating model remains four bounded lanes: (1) natural forward,
  execution, soak, and census evidence; (2) FR/OI/volume derivatives warm-up
  and continuity recovery; (3) outcome-blind research contracts/ablations only;
  and (4) operational reliability, observability, and reconciliation. No lane
  may bypass another lane's frozen gate or change the active strategy.
- Continue natural data collection. Use churn evidence at the 14-day review to
  freeze a prospective epoch; do not chase daily rank changes.

## Latest handoff — census calendar gaps cannot stay silent

- The longitudinal artifact now separates distinct snapshot count from actual
  UTC calendar coverage. It records first/last observed day, calendar span,
  exact missing UTC dates, and the latest consecutive observed-day suffix.
  Missing dates are never fabricated or backfilled.
- This closes an observability seam where 14 non-consecutive snapshots could
  otherwise look like an uninterrupted 14-day history. The new report is
  observation-only and does not silently redefine the frozen admission gate;
  any gap must be explicitly considered at fixed-epoch review.
- Real production proof is `COMPLETE_TO_OBSERVED_SPAN`: 2026-09-28 through
  2026-09-29, two observed days over a two-day span, zero missing days, and a
  two-day consecutive suffix. Orders are false.
- Calendar counts and authority reconcile fail-closed in unified status and are
  displayed on `/forward`. Full verification is **836 passed**, with four
  existing FastAPI warnings and no failures.
- Parallel lanes continue unchanged. Natural evidence collection owns elapsed
  time; derivative recovery, outcome-blind research preparation, and operations
  hardening consume engineering time without borrowing evidence or weakening
  a gate.

## Latest handoff — derivatives recovery trend collection deployed

- Every supervisor readiness attestation now appends one compact, idempotent,
  fsynced, observation-only row containing expected/complete/missing panels,
  contiguous prefix, live suffix, and minimum funding count. Runtime history is
  ignored by Git and never rewrites prior evidence.
- The Forward dashboard reads the most recent 24-hour trend and may report net
  backlog burn plus a linear zero-backlog ETA. The estimate is explicitly not a
  readiness guarantee and cannot change strategy, annotation, or order state.
- A rate/ETA requires at least two samples spanning one full 15-minute readiness
  interval. The controlled deployment produced two valid rows only 26.88
  seconds apart, so status correctly remains `INSUFFICIENT_HISTORY` instead of
  publishing a misleading flat or high-speed estimate.
- First deployed observation: 881 expected, 801 complete, 80 missing/invalid,
  contiguous prefix 725, live suffix 76, and minimum funding count 14. The
  derivatives supervisor was intentionally restarted once; it returned
  `Running`, child health `FRESH`, observation-only authority, and orders false.
- Full verification after the minimum-span correction is **839 passed**, with
  four existing FastAPI warnings and no failures.
- Exact next natural gate: allow at least one 15-minute attestation interval,
  then inspect whether backlog is shrinking, flat, or growing. Do not promise
  an ETA from the pre-deployment 102-to-80 anecdote or from sub-interval data.

## Latest handoff — first natural derivatives trend interval audited

- Three trend rows now span 15.46 minutes. Missing/invalid panels decreased
  80 -> 78 while complete panels increased 801/881 -> 806/884 and the
  contiguous prefix increased 725 -> 728. The observed net burn is about 7.76
  panels/hour; the displayed 10.05-hour linear ETA remains explicitly
  non-guaranteed and must not be used as a readiness commitment.
- Live contiguous suffix changed 76 -> 1 after the controlled restart. This was
  traced to the single 15:30 UTC target intersecting the restart; the 15:30
  kline and matching OI target are absent. Direct database inspection confirms
  all 99 eligible symbols returned to `LIVE` quality at subsequent complete
  targets, so this is a bounded restart gap awaiting backfill, not evidence of
  a silent collector failure.
- Current status remains `DEGRADED` by design because 24-hour continuity,
  30-day OI, and 91-funding gates are incomplete. The checkpoint is fresh,
  supervisor and sidecar are fresh, the verified backup is fresh, database
  quick-check is `ok`, no HTTP 418/429 rejection is observed, and real-order
  plus annotation authority remain false.
- Next natural observation: verify the restart gap is backfilled and require
  multiple trend intervals before treating the burn rate as stable.

## Latest handoff — derivatives recovery and live growth are separated

- Read-only trend status and `/forward` now show counter deltas for expected,
  complete, contiguous prefix, contiguous LIVE suffix, and minimum funding.
  Backlog recovery can therefore no longer masquerade as uninterrupted new
  LIVE evidence.
- Current five-sample/46-minute evidence: expected `+10`, complete `+18`,
  contiguous prefix `+9`, funding `+1`, and missing `80 -> 72`. The full-window
  LIVE suffix delta is `-68` because the controlled restart reset the former
  76-panel suffix; the new suffix has naturally grown `1 -> 8`.
- Persisted trend rows fail closed on invalid authority, ordering, negative
  counters, inconsistent `complete + missing = expected`, or prefix/suffix
  counts exceeding complete panels. No readiness or trading decision consumes
  these deltas.
- Full regression verification is **839 passed**, four existing FastAPI
  warnings, no failures. The next natural gate is continued post-restart LIVE
  suffix growth plus eventual oldest-first recovery of the restart gap; do not
  use the current linear ETA as a commitment.

## Latest handoff — post-reset LIVE continuity is independently visible

- Read-only trend status now segments the contiguous LIVE suffix at every
  observed decrease. It exposes reset count, latest-segment start, samples,
  duration, first/latest panel counts, and delta while preserving the audited
  full-window delta.
- Current real state: one reset; latest segment `GROWING`; four samples over
  about 46 minutes; LIVE suffix `1 -> 11` (`+10`). Full-window recovery also
  moved missing panels `80 -> 69`, prefix `+12`, and minimum funding `14 -> 15`.
- This does not reinterpret recovered panels as LIVE and does not change the
  288-panel/24-hour gate. A future suffix decrease will visibly start another
  segment rather than being hidden in an average.
- Full verification is **840 passed**, four existing FastAPI warnings, no
  failures. Current supervisor, worker, database, and verified backup remain
  fresh/healthy; order and annotation authority remain false.

## Latest handoff — LIVE panel pace reconciles exactly

- Post-reset continuity now compares growth in expected 5m market panels with
  growth in the contiguous LIVE suffix. It reports `MATCHED`, `LAGGING`,
  `RECOVERY_ASSISTED`, or `INSUFFICIENT_HISTORY`, plus the exact deficit.
- Current production evidence is `MATCHED`: expected panels `+10`, LIVE suffix
  `+10`, deficit `0`. Supervisor, sidecar, SQLite, and backup remain healthy;
  this does not close the 288-panel genuine 24-hour gate.
- Trend validation also rejects regressions in expected, complete, prefix, or
  minimum-funding counters, in addition to existing ordering, authority, and
  arithmetic checks. Any invalid history fails closed without order authority.
- Full regression verification is **841 passed**, four existing FastAPI
  warnings, no failures. Next natural monitoring condition is sustained
  `MATCHED` pace and monotonic post-reset suffix growth.

## Latest handoff — reliable-altcoin soak duration is explicit

- Read-only reliable-altcoin status and `/forward` now expose actual soak
  span/requirement/progress, remaining seconds, historical restart/gap counts,
  and an earliest uninterrupted 24-hour boundary. This is an observation-only
  projection, not readiness or Discovery Shadow deployment authority.
- Current state is fresh: 135/135 symbols, 1,755,007 messages, 945 closed-H1
  rows, 84 samples, one historical restart/gap, and 24,901.51 / 86,400 seconds
  (28.82%). With no new interruption, projected minimum span is
  `2026-09-30T09:58:00Z` / 12:58 Europe/Istanbul.
- All other soak gates pass. Census is still 2/14; execution quality has one
  healthy natural bucket and its 56-bucket rotation diagnostic remains
  collecting. No symbol was admitted and no strategy/order authority changed.
- Invalid duration arithmetic, unsafe soak-policy authority, or a persisted
  gate mismatch now fails the projection closed. Full verification is **841
  passed**, four existing FastAPI warnings, no failures.

## Latest handoff — execution bucket deadlines are visible

- The reliable-altcoin read-only projection and dashboard now show the
  current-or-next registered execution-quality bucket, `UPCOMING` versus
  `START_WINDOW_OPEN`, scheduled time, 15-minute start-window close, and
  bounded hard-completion deadline. These times are not capture evidence.
- Current next bucket is `2026-09-29T18:30:00Z` (21:30 Europe/Istanbul), its
  start window closes `18:45Z`, and hard completion is bounded at `19:05Z`.
  The earlier `12:30Z` bucket remains healthy; closed coverage is 1/1, missing
  zero, so there is no scheduler incident at this checkpoint.
- Schedule policy now fails closed on malformed, duplicate, unordered buckets
  or non-positive timing bounds. A bucket remains selected while its start
  window is open, preventing premature advancement from concealing lateness.
- Soak meanwhile reached 26,701.63/86,400 seconds (30.90%), 1,875,358 messages,
  and 1,080 closed-H1 rows with 135/135 coverage. Full verification is **842
  passed**, four existing FastAPI warnings, no failures; orders remain false.

## Latest handoff — derivatives 24h LIVE boundary is projected safely

- Read-only derivatives trend status and `/forward` now show the remaining
  panels and earliest perfect-future-pace time for the unchanged 288-panel
  genuine LIVE gate. The projection is not a readiness guarantee and covers no
  OI, volume, funding, annotation, or order decision.
- Current real segment is `GROWING/MATCHED`: LIVE 26/288, 262 remaining,
  expected growth `+25`, observed suffix growth `+25`, deficit zero. Perfect
  uninterrupted pace projects the LIVE-only boundary near
  `2026-09-30T15:39:11Z` / 18:39 Europe/Istanbul.
- Overall sealed preflight remains naturally blocked at OI 752/8,653, volume
  726/2,017, and minimum funding 15/91. Do not treat the LIVE projection as an
  experiment launch date.
- Invalid interval or required-panel policy values fail closed. Full regression
  verification remains **842 passed**, four existing FastAPI warnings, no
  failures; runtime health is fresh and orders remain false.

## Latest handoff — execution fillability stability is observable

- Natural `18:30Z` execution-quality collection completed healthy: 135/135
  quote/L1/depth, 87/135 full two-sided $10k fillability, 540/540 requests,
  zero failures, and 2/2 captured closed buckets with none missing.
- Aggregate output, unified status, and `/forward` now expose bucket-by-bucket
  full-fill rates plus latest symbol transitions. Real rates are 62.96% and
  64.44%; 77 symbols stayed fillable, 10 became fillable, 8 became unfillable,
  and 40 stayed unfillable.
- This shows why the similar aggregate rates cannot yet be called stable symbol
  liquidity. The diagnostic remains `COLLECTING` at 2/56, has explicit false
  admission/order authority, and cannot deploy Discovery Shadow.
- The aggregate was rebuilt off-window from existing immutable bucket files;
  no public venue requests or new bucket occurred. Full verification is **843
  passed**, four existing FastAPI warnings, no failures. Next natural bucket is
  `2026-09-30T00:30:00Z`.

## Latest handoff — cross-bucket symbol persistence is provisional and visible

- The execution stability report and `/forward` now partition all 135 fixed
  symbols across every observed bucket: fully fillable in every bucket,
  intermittently fillable, or never fully fillable. The partition must
  reconcile exactly or the unified projection fails closed.
- Current 2/56-bucket evidence is 77 every-bucket, 18 intermittent, and 40
  never fillable at the registered two-sided $10k notional. This remains
  provisional: `every bucket` currently means two buckets, not proven symbol
  reliability and not admission authority.
- Existing latest-pair transitions remain separately visible, so accumulated
  persistence cannot conceal recent deterioration or improvement. Discovery
  Shadow and all order/decision authority remain closed.
- Aggregate refresh was off-window from immutable files only and made no venue
  requests. Full verification is **844 passed**, four existing FastAPI
  warnings, no failures. Next natural bucket remains `2026-09-30T00:30:00Z`.

## Latest handoff — execution-gate feasibility prevents early exclusion

- Execution stability now includes a prospective mathematical bound for the
  frozen 56-bucket/90% gate across quote, L1, depth, and two-sided $10k
  fillability. Passing requires 51 successful buckets; any elapsed missing
  bucket remains a failure and cannot be backfilled into success.
- Current real state is 2 elapsed/captured, 54 remaining, 135 symbols still
  mathematically possible, zero impossible, and zero already locked pass. The
  40 currently never-fillable symbols therefore remain under observation
  rather than being excluded from two samples.
- This does not predict future fillability or change admission. Impossible and
  locked symbol lists plus counts are observation-only and must reconcile to
  the fixed 135-symbol cohort or unified status fails closed.
- Aggregate refresh used existing immutable evidence off-window with no venue
  requests. Full verification is **845 passed**, four existing FastAPI
  warnings, no failures; next bucket remains `2026-09-30T00:30:00Z`.

## Latest handoff — execution failure budget is attributable

- Prospective execution feasibility now reports minimum remaining failure
  budget per symbol across quote, L1, depth, and full-fill. The frozen 56/90%
  contract requires 51 successes, so each symbol may absorb at most five
  failures; missed elapsed buckets consume budget and cannot be repaired.
- Current real distribution is 77 symbols with five failures left, 18 with
  four, and 40 with three. No symbol is yet at the 0-1 at-risk boundary, none
  is mathematically impossible, and all four gate-specific impossible lists
  are empty.
- If impossibility later occurs, reason attribution remains separated by
  quote/L1/depth/full-fill without changing admission. Histogram and cohort
  counts must reconcile fail-closed to the fixed 135-symbol universe.
- Aggregate refresh was off-window from immutable files only. Full verification
  remains **845 passed**, four existing FastAPI warnings, no failures; next
  natural bucket is still `2026-09-30T00:30:00Z`.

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

## Latest handoff - reliable-altcoin soak transition reconciled

- The 135-symbol isolated infrastructure soak is now naturally complete at
  more than 24 uninterrupted hours with every frozen soak gate true. This is
  infrastructure evidence only and creates no admission, strategy, deployment,
  alert, paper-order, or real-order authority.
- Fixed a read-only status vocabulary mismatch: the producer's valid terminal
  state is `LOCAL_SOAK_READY_FOR_REVIEW`, but the unified health adapter treated
  it as unknown. The adapter now accepts the producer's exact healthy states
  (`COLLECTING`, `LOCAL_SOAK_READY_FOR_REVIEW`) and continues to alarm on every
  unknown/warning or stale/degraded condition.
- Current real proof after regeneration: reliable-altcoin status `COLLECTING`,
  `fresh=true`; soak complete; longitudinal census **3/14**; execution buckets
  **5/56** with zero missing closed buckets; order authority false. Incomplete
  census/rotation gates remain natural collection, not operational failure.
- General bundle attention may remain for separate derivatives/operational-soak
  telemetry warnings and must not be attributed to this corrected lane.
- Verification: **853 passed**, four existing FastAPI warnings, no failures.
  Next action is unchanged: collect the frozen census/rotation and HTF/derivative
  evidence without weakening gates or forcing trade frequency.

## Latest handoff - current operation no longer inherits permanent old alarms

- Runtime inspection confirms the user's computer/collectors have remained up
  across the latest day. Four derivatives health attestations in the last 24
  hours are all `FRESH`, with a maximum 21,646.77-second internal gap below the
  21,780-second policy bound. HTF and derivatives heartbeats are fresh, SQLite
  is `ok`, latest collection is complete, unresolved gaps are zero, and orders
  are false.
- The prior general attention label came from immutable historical facts rather
  than a current outage: one older 55,618.92-second attestation gap and two
  post-epoch non-complete runs. These facts remain recorded and visible.
- Readiness now distinguishes current supervisor/run health from historical
  incident evidence. Recovery can clear the current alarm only when the latest
  run is complete and unresolved gaps are zero. It cannot repair history or
  bypass the independent contiguous-LIVE suffix; that suffix was 113/288 at
  proof time.
- Operational-soak acceptance warnings also remain intact but expose an
  independent current-health flag. The real bundle is now correctly
  `COLLECTING_FORWARD_EVIDENCE`; the soak report remains historical `WARNING`
  while both current collectors are healthy.
- Full verification: **859 passed**, four existing FastAPI warnings, no
  failures. Current forward evidence remains 3/30 confirmations, 2/50 closed,
  100% live capture, and `-2.0861R` over only two closed trades. Do not infer a
  success probability or tune the strategy from this sample.

## Latest handoff - strategy evolution protocol frozen

- Added `docs/STRATEGY_EVOLUTION_PROTOCOL.md` as governance only. A failed or
  mediocre forward result no longer implies rerunning the whole project, while
  a materially changed strategy cannot inherit the parent's 30/50/OOS edge.
- Reusable layers are raw/normalized causal data, integrity evidence, feature
  code, adapters, cost/execution engine, risk, portfolio, journal, operations,
  and the visible trial ledger. Candidate-specific hypothesis, causal identity,
  blind supply/payoff gate, untouched OOS, and forward results must be new when
  behavior changes materially.
- The shortest valid path is classified as behaviorally equivalent, execution-
  only, risk/portfolio-only, material strategy revision, or new playbook. Broad
  negative edge is retired; `INCONCLUSIVE` continues unchanged; positive gross
  but negative executable edge may test one isolated execution challenger.
- Revision budget: one primary causal revision plus at most two preregistered
  falsification controls. No parameter grid, best-symbol/session rescue,
  repeated stop/target movement, or post-outcome union.
- Desired end state is a small set of independently proven ICT sleeves under a
  champion–challenger and portfolio-veto model. The current baseline and all
  order authority remain unchanged.

## Latest handoff - strategy portfolio registry is fail-closed

- Added `configs/strategy/strategy_portfolio_registry_v1.json` plus a pure
  domain validator and read-only adapter. The forward checkpoint bundle now
  projects the registry and requests operational attention if it is absent or
  invalid; it cannot alter strategy, baseline, paper orders, or real orders.
- The registry has exactly one incumbent `CHAMPION`,
  `HTF_FROZEN_BASELINE_V1`, whose edge state remains `UNPROVEN` and whose
  promotion eligibility is false. Champion is an operational label, not a
  profitability assertion.
- The derivative-crowding family is the only active `CHALLENGER`; it remains
  `UNTESTED`, in natural-data warmup, without an experiment ID or outcome
  access. Five earlier families remain visible as `RETIRED`, preserving failed
  and inconclusive search history.
- Validation rejects duplicate champions, multiple active challengers in one
  family, hidden edge transfer, excess revision budgets, win-rate-only
  promotion, negative-edge rescue by risk, retired-active contradictions, and
  any authority expansion.
- Preserved the original byte-identical historical experiment seals. The link
  to the new evolution protocol was removed from the hash-pinned material-plan
  evidence document and retained in roadmap/memory/handoff governance instead,
  avoiding a meaningless rewrite of past evidence.
- Re-pinned the derivative launch manifest only to the already-reviewed current
  readiness-checkpoint builder. The source-hash blocker is gone; remaining
  launch blockers are natural OI, funding, volume, and 24-hour LIVE gates.
- Real proof: overall `COLLECTING_FORWARD_EVIDENCE`, registry
  `VALID_OBSERVATION_ONLY`, HTF/pipeline fresh, 3/30 confirmations, 2/50
  closures, 100% eligible capture, no open trades, derivative LIVE suffix
  163/288, and real-order authority false. Verification: **865 passed**, four
  existing FastAPI warnings, no failures.

## Latest handoff - external derivative suggestions are triaged, not activated

- Added `docs/EXTERNAL_IDEA_TRIAGE_DERIVATIVE_CROWDING_V2.md`; no code,
  experiment ID, outcome access, baseline change, or order authority was added.
- Do not replace frozen V1 with `|Z| >= 2`, `volume >= 2.5x SMA(20)`, a BTC
  hard veto, or a universal 2–3 bps stop. V1 already uses causal funding-tail,
  OI-change percentile, participation percentile, structural invalidation, and
  net-1.5R geometry.
- Before blind annotation, optionally freeze z-score, volume ratio, price/OI
  quadrant, BTC state, and simultaneous-cluster size as descriptive fields.
  They cannot select subgroups. Any BTC/beta veto is a later isolated portfolio
  ablation after adequate OOS edge.
- Keep the 56-bucket admission/capacity audit and EXP-0030 TWAP necessity gate.
  A five-slice TWAP is not a substitute for observed depth/replenishment and
  $10k is only a reference capacity tier.
- Binance's official 30-day derivatives-history limitation is confirmed. The
  current append-only sidecar is the intended solution; missing old OI/taker
  data is never synthesized. Keep SQLite until measured scale justifies an
  immutable analytical export or storage migration.
- Parallelism means outcome-blind candidate cards and data audits, not several
  simultaneous outcome searches. Preserve one outcome-bearing challenger per
  family and the visible trial ledger. On restart, continue the existing
  natural collection sequence first.

## Latest handoff - causal derivative context contract prepared

- Restart proof on 2026-10-01 found both HTF and derivatives runtime lanes
  fresh and advancing. HTF evidence remains 3/30 confirmations and 2/50
  closures with no open trade; derivatives LIVE continuity was 167/288; real
  orders remain false. Historical soak warnings are not a current outage.
- Added a pure observation-only contract/module for robust funding z-score,
  prior-20-bar volume ratio, one-hour price/OI quadrant, causal BTC 4H/D1
  context, and five-minute candidate clustering. Missingness is explicit.
- Nothing is connected to candidate eligibility, ranking, veto, portfolio,
  runtime, baseline, paper orders, or live orders. Suggested fixed thresholds
  remain descriptive values, not rules.
- Verification is 870 passed with four existing FastAPI deprecation warnings
  and no failures. Push this checkpoint, then continue natural collection;
  create an outcome-blind annotation adapter only after OI, funding, volume,
  and LIVE gates close.

## Latest handoff - V3 idea triage and pre-annotation maturity gate

- The institutional idea batch is recorded in
  `INSTITUTIONAL_IDEA_TRIAGE_V3.md`. It consolidates overlapping suggestions
  into existing controls and prevents feature stacking or unsupported claims.
- `DERIVATIVE_DATA_MATURITY_REVIEW_V1.md` is the next outcome-blind checkpoint:
  report collection maturity, data integrity, candidate-independent regime
  breadth, and research authority separately before annotation.
- Retained new work is ordered: descriptive sweep/funding timing, a bounded
  ten-symbol microstructure data-feasibility pilot, and only after positive
  base edge, execution/portfolio/cross-venue ablations.
- Do not add the composite squeeze index, Kelly risk increase, dynamic CVD
  exit, contagion front-run, estimated liquidation map, or selective-only L2
  capture to V1. No strategy, collector, baseline, or order authority changed.
- Current derivative checkpoint is healthy: database `ok`, fresh verified
  backup, zero unresolved gaps, latest run complete, and no HTTP 418/429 or
  terminal request failures. Natural progress is LIVE 169/288, OI
  1,241/8,653, volume minimum 1,239/2,017, and funding minimum 18/91. Orders and
  annotation authority remain false.

## Latest handoff - data-maturity projection implemented

- `run_derivative_data_maturity_review.py` now projects collection, integrity,
  regime scope, and research authority independently from the existing
  readiness checkpoint and sealed metadata-only launch dry run.
- It is fail-closed against both its versioned config and the original launch
  blockers. It cannot authorize annotation, read outcomes, change strategy or
  runtime, or submit paper/live orders.
- First real projection: `COLLECTION_INCOMPLETE`; integrity and authority safe;
  regime `NOT_EVALUATED`; immutable-backup evidence is OI 1,239/8,653, funding
  18/91, volume 1,239/2,017, and LIVE 13.9167/24 hours.
- Verification is 877 passed with four existing FastAPI deprecation warnings
  and no failures. Commit/push, then freeze outcome-independent regime-summary
  semantics as the next parallel step.

## Latest handoff - outcome-independent regime summary implemented

- Added a fixed BTCUSDT regime-scope runner over the exact verified immutable
  backup. It requires 288 exact 5m slots per UTC day and never bridges missing,
  late, or future facts.
- Frozen labels are daily direction, descriptive six-block 4H balance,
  realized variance relative to the prior-14-day median, and quote-volume
  participation relative to the prior-14-day median. They cannot affect trades.
- `BROAD` needs 14 baseline plus 14 evaluation days and fixed diversity/share/
  transition checks. First real result is expected `UNAVAILABLE` at 3/28
  contiguous complete days; 1,244 BTC bars were read and no candidate/outcome
  row was accessed.
- The data-maturity report stays `COLLECTION_INCOMPLETE` with regime
  `NOT_EVALUATED`; annotation, runtime, paper orders, and real orders remain
  false. Verification is 883 passed with four existing FastAPI deprecation
  warnings and no failures.

## Latest handoff - Forward Shadow maturity/regime observability

- Added a fail-closed read-only status adapter and a dedicated Forward Shadow
  dashboard/API/bundle panel for derivative maturity and regime scope.
- Missing, invalid, stale, outcome-reading, or authority-unsafe reports request
  operational attention. Ordinary OI/funding/volume/LIVE warm-up does not.
  Regime-preview staleness becomes blocking only after natural collection is
  mature; before then it remains explicitly descriptive.
- Current Forward proof: 3/30 genuine LIVE confirmations, 2/50 closed trades,
  100% quote/L1/depth capture over three eligible LIVE confirmations, zero
  unresolved HTF gaps, and no open prospective trade.
- Current derivative proof: `COLLECTION_INCOMPLETE`, integrity safe, research
  authority safe, annotation/orders false; independent BTC scope remains
  `UNAVAILABLE` at 3/28 contiguous complete UTC days.
- Verification is 885 passed with four existing FastAPI warnings. Next retain
  collection order and add a durable refresh path for these read-only reports
  without touching hash-pinned collector/launch sources.

## Latest handoff - durable maturity/regime refresh is installed

- Added `run_derivative_research_observability_refresh.py`, a fail-closed
  policy, installer, tests, heartbeat, and append-only event journal. It runs
  regime first and maturity second under a single-instance lock every six
  hours; it grants no annotation, outcome, strategy, runtime, paper-order, or
  real-order authority.
- The separate Windows task `ICT Derivative Research Observability Refresh` is
  installed. Verified state is `Ready`, last result `0`, last run
  2026-10-01 02:34:48 local, next run 08:34:48 local.
- Dashboard/bundle freshness now includes the refresh heartbeat. Current real
  result is `COMPLETE`, maturity `COLLECTION_INCOMPLETE`, integrity/authority
  safe, and no operational attention from this lane.
- The sealed collector/supervisor/launch files were not changed. Shadow remains
  fresh and running; HTF evidence is unchanged at 3/30 confirmations and 2/50
  closures. Verification is 889 passed with four existing warnings.
- Next: freeze only the descriptive sweep/funding-timing metadata contract
  already retained in the ordered backlog; do not connect it to decisions or
  open outcomes while natural readiness gates remain incomplete.

## Latest handoff - resume recovery and event-timing contract

- A 2026-10-01 resume audit correctly classified both runtime children as
  stale rather than trusting historical PIDs. The HTF supervisor performed one
  automatic scoped restart. Its market panel returned to 100/100 coverage and
  the strategy pipeline recovered 18 missed closed bars per affected symbol
  without future data. These rows remain `RECOVERED`, not `LIVE`; the strategy
  liveness panel stays in startup grace until the next native live hourly close.
- The derivative child was restarted through the project-owned recovery
  script. A fresh 427,581,440-byte immutable backup finalized with quick-check
  `ok` and restore probe `PASS`; the child then became fresh with a complete
  current cycle and zero explicit gap-ledger rows. A separate readiness audit
  initially found 220 missing five-minute panels from the host-off interval;
  the next checkpoint confirmed the count falling to 219. Its bounded
  recovery repairs one old target (198 facts) per five-minute cycle, so the
  maturity report remains `DATA_INTEGRITY_BLOCKED` and the 24-hour LIVE suffix
  restarts from one panel. Do not call recovered history LIVE or bypass this
  gate. At the configured rate, the historical hole takes about 18 hours 20
  minutes to backfill while current live collection continues.
- Added `DERIVATIVE_CROWDING_EVENT_TIMING_CONTEXT_V1.md` and a pure causal
  module for descriptive closed-bar sweep travel plus exact funding timing.
  Missing, late, or discontinuous facts fail closed. This is not an annotation
  adapter, eligibility rule, alpha claim, microsecond signal, or execution
  model.
- Verification is **894 passed**, four existing FastAPI warnings, no failures.
  The next ordered research step is to freeze the bounded ten-symbol
  microstructure feasibility pilot contract. It must define data volume,
  continuity, provenance, storage/capacity, and stop criteria before any L2
  collector is built; it cannot alter the current strategy or runtime.

## Latest handoff - microstructure feasibility design frozen

- Added `MICROSTRUCTURE_DATA_FEASIBILITY_PILOT_V1.md`, its versioned operation
  config, pure fail-closed validator, and deterministic tests. Config SHA-256
  is `1416f4502964478959d39b55026b8fcfb288213291b06a48484de67b8b50579c`.
- The ordered ten-symbol Spot/USD-M cohort and seven primary stream families
  are fixed. The only research-evidence window is continuous 48-hour coverage;
  two-symbol canary and diff-depth stages are operations/capacity evidence.
- The contract records Binance's 24-hour connection lifetime, requires an
  attributed pre-23.5-hour reconnect, preserves raw/normalized provenance, and
  rejects selective candidate-window capture. Partial depth is not queue,
  iceberg, cancellation, fill-probability, or market-maker-intent evidence.
- Resource and continuity stop rules are frozen. No collector, network capture,
  database, task, strategy input, alert, or order path was added. Automatic
  phase promotion and all trading/research-outcome authorities remain false.
- Full verification is **904 passed**, four existing FastAPI deprecation
  warnings, no failures. Next: perform only a read-only host capacity/source
  preflight. If it passes and the design is explicitly reviewed, implement the
  isolated BTC/ETH 60-minute canary; do not start the ten-symbol panel directly.

## Latest handoff - real host preflight is capacity-blocked

- Implemented `run_microstructure_host_preflight.py` with a pure evaluator and
  fail-closed config. It performs no live source request and grants no
  collector, capture, runtime, strategy, paper-order, or real-order authority.
- Real result: `INSUFFICIENT_HOST_CAPACITY`. CPU and total RAM pass. Disk free
  is 592,559,984,640 bytes; frozen required reservation is 142,077,982,356, so
  disk margin is 450,482,002,284 bytes. Available RAM is 2,312,560,640 bytes,
  below the fixed 4 GiB gate.
- Runtime itself is safe: HTF market and strategy panels are fresh, derivative
  child is fresh/complete, and orders are disabled. The derivative host-off
  backfill is still active (207 missing panels at the measured checkpoint), so
  it independently defers canary start.
- Do not reduce the RAM threshold or kill user processes. After memory-heavy
  applications are closed and derivative backfill finishes, rerun the same
  preflight. Only `READY_FOR_CANARY_IMPLEMENTATION_REVIEW` permits the next
  design/code checkpoint; it still does not authorize collection automatically.
- Recheck on 2026-10-02: available RAM improved to 3,538,636,800 bytes but is
  still 756,330,496 bytes below 4 GiB, so status remains
  `INSUFFICIENT_HOST_CAPACITY`. HTF is now fully `FRESH/FRESH`; derivatives are
  fresh/complete and backfill decreased to 195 missing panels. The next action
  is still the identical preflight after more RAM is free and backfill ends,
  not a threshold change or premature canary implementation.

## Latest handoff - VPS work can proceed without disturbing collection

- The current Windows runtime remains canonical and unchanged. A prepared-only
  Ubuntu package now exists under `deploy/systemd/`, with a detailed migration
  and rollback procedure in `docs/VPS_MIGRATION_RUNBOOK.md`.
- Purchase at least 4 vCPU, 8 GiB RAM, and 200 GB usable NVMe; 256 GB is
  preferred. A 75-100 GB disk cannot pass the already-frozen microstructure
  capacity reservation even though it can run the core collectors.
- Do not enable VPS services immediately after purchase. First verify the host,
  exact Git revision, full tests, public source access, clock, and backups;
  then perform the 48-hour non-canonical comparison. Cutover must be cold and
  hash/watermark controlled, and all order authority remains false.
- Until the VPS arrives, keep the existing collection and bounded historical
  recovery running. The next microstructure action is still the unchanged host
  preflight after recovery completes; the VPS package does not bypass it.
- Full verification is 916 passed with four existing warnings. Current runtime
  inspection remained fresh and observation-only; derivative historical
  recovery had reached 189 missing panels. No current service was restarted or
  reconfigured by this checkpoint.

## Latest handoff - run VPS admission before any staging install

- `scripts/run_vps_host_admission.py` is now the first command on a purchased
  VPS. Its versioned policy requires Ubuntu 24.04 x86_64, UTC with synchronized
  NTP, 4 vCPU, 8 GiB total/4 GiB available RAM, 150 GiB free disk, Python
  3.12+, a clean exact `main == origin/main`, and the complete deployment set.
- Only `READY_FOR_STAGING_INSTALL_REVIEW` permits the next explicit review; it
  does not authorize installation, service start, migration, or any order.
  Local Windows proof correctly failed closed as `PLATFORM_BLOCKED`.
- Verification is 932 passed with four existing warnings. At the latest
  runtime inspection, both collectors were fresh, real orders were false,
  historical recovery was 186 missing panels, and LIVE suffix was 35/288.

## Latest handoff - staging plan follows host admission

- After a VPS returns `READY_FOR_STAGING_INSTALL_REVIEW`, run
  `scripts/prepare_vps_staging_install_plan.py`. It requires the admission to
  be no older than 15 minutes, pins the same clean Git revision, and records
  exact SHA-256 hashes, targets, and modes for all four systemd units.
- `READY_FOR_EXPLICIT_INSTALL_REVIEW` is still non-mutating. The runner never
  installs, reloads systemd, starts services, migrates data, or grants orders.
  The local proof correctly remained `ADMISSION_BLOCKED` on Windows.
- Full verification is 944 passed with four existing warnings. Both current
  runtime lanes remain fresh with zero derivative failures and real orders
  false; the latest readiness report remains 186 missing panels and 35/288
  contiguous LIVE panels.

## Latest handoff - VPS cutover comparison is preregistered

- The 48-hour parallel comparison gate now exists in
  `run_vps_staging_comparison.py`. It requires distinct local/VPS hosts, the
  same revision/window, exact 48 hourly HTF and strategy digests, exact 576
  five-minute derivative digests, native-LIVE-only provenance, zero semantic
  mismatch, healthy databases/backups/clock/API telemetry, and all mutation
  authority false.
- `READY_FOR_CUTOVER_REVIEW` is not cutover authority. Local stop, canonical
  role change, migration, strategy mutation, paper orders, and real orders all
  remain false. With no VPS evidence present, the runner correctly returns
  `EVIDENCE_INVALID`.
- Verification is 960 passed with four existing warnings. Current collectors
  remain fresh with zero derivative failures and real orders false; readiness
  has advanced to 183 missing panels and 38/288 LIVE panels.

## Latest handoff - staging evidence export is deterministic and fail-closed

- Added `export_vps_staging_evidence.py`, a versioned read-only policy, pure
  evidence builder, and deterministic tests. Each host must use the exact same
  UTC-hour-aligned 48-hour window and Git revision.
- The exporter binds HTF rows to the frozen EXP-0022C cohort and `1h`
  timeframe, requires 100-symbol hourly market/strategy panels and 99-symbol
  five-minute kline/OI panels, and accepts only native `LIVE` provenance.
  Arrival timestamps, host paths, and PIDs are excluded from semantic hashes.
- Current health evidence includes fresh HTF/strategy/derivative heartbeats,
  read-only SQLite quick checks, two verified on-disk backups, unresolved-gap
  counts, request rejection/failure counters, clock offset, and false strategy/
  order authority. Invalid input atomically replaces the requested output with
  `EVIDENCE_EXPORT_BLOCKED`, never a partially valid comparison document.
- A real local smoke export over the host-off interval correctly stopped on
  `htf_market contains non-LIVE provenance`; recovered rows were not relabeled.
  No collector, task, database, canonical role, or order setting changed.
- Full verification is **981 passed**, with four existing FastAPI deprecation
  warnings. Next: freeze a staging-window start attestation/ledger so request
  counters, revision, role, and process continuity are anchored before the
  future 48-hour VPS comparison begins; do not start that window without a VPS.

## Latest handoff - staging-window start and continuity are hash-bound

- Added `vps_staging_window_v1.json`, a pure start/continuity contract, and
  `start_vps_staging_window.py`. Each host must attest during the last 15
  minutes before the same exact UTC-hour boundary while clean at identical
  `main == origin/main` revisions.
- The immutable attestation freezes role, host ID, 48-hour window, supervisor
  and child PIDs, restart counts, request counters, data watermarks, heartbeat
  times, and observation-only authority. Its append-only JSONL ledger is
  sequence- and predecessor-hash-bound; an existing start record is never
  overwritten.
- Final evidence export now requires the matching start attestation. Process
  identity/restart drift or decreasing counters fails continuity; 418/429 and
  terminal-failure health values are computed as window deltas rather than
  unanchored lifetime totals. The comparison evaluator independently rejects
  evidence without a valid continuity projection.
- No real staging window or ledger entry was created because no VPS is present.
  No runtime service, collector, database, strategy, canonical role, or order
  setting changed. Full verification is **1000 passed**, with four existing
  FastAPI deprecation warnings.
- Next: add a read-only paired-host staging readiness plan that verifies both
  start commands would use the same future UTC window/revision/host identities
  before either immutable attestation is written. Do not simulate the missing
  VPS or start a local-only 48-hour comparison.

## Latest handoff - paired-host prestart plan prevents one-sided windows

- Added a read-only host-proposal and paired-plan contract plus two CLI tools.
  During the final 15 minutes, both hosts generate replaceable proposals from
  fresh runtime facts; the pair plan must be assembled within two minutes.
- `READY_FOR_START_ATTESTATION_REVIEW` requires distinct local/VPS host IDs,
  identical clean `main == origin/main` revisions, the exact same future
  UTC-hour boundary and 48-hour window, safe runtime proposals, and zero
  strategy/service/order authority. It is review-only and never writes a start
  attestation or touches a service.
- `start_vps_staging_window.py` now requires the exact hash-bound pair plan and
  rejects host, role, revision, or window drift before creating an immutable
  start. This closes the one-sided-window and wrong-revision race.
- The real local pair runner correctly returned
  `PROPOSAL_MISSING_OR_INVALID` because neither host proposal exists and no VPS
  is present. It granted no start authority and created no attestation/ledger.
  Full verification is **1014 passed**, with four existing FastAPI warnings.
- Next: freeze a non-mutating staging-install execution checklist that consumes
  the already hash-pinned install plan and explicitly separates reviewed shell
  commands from execution. Do not install anything until the purchased VPS
  passes admission and the user explicitly approves installation.

## Latest handoff - staging installation commands are prepared-only

- Added a versioned execution-checklist policy, pure builder, CLI, and tests.
  It consumes only a fresh `READY_FOR_EXPLICIT_INSTALL_REVIEW` plan, re-pins
  the plan SHA-256, exact Git revision, four systemd source hashes, application
  root, and service-user identity.
- Review output uses structured `argv` arrays, never a composed shell string.
  Every entry is `executed=false`; policy keeps installation, daemon reload,
  service enable/start, migration, strategy, paper, and real-order authority
  false. No command is invoked by the runner.
- The checklist deliberately excludes service enable/start, database copying,
  secrets, delete/rollback commands, and emits no commands on any blocker.
- Real local proof is `INSTALL_PLAN_BLOCKED` with command count zero because
  Windows admission is blocked, the stored plan is stale, and its revision is
  older than current HEAD. All four unit hashes still match. Verification is
  **1026 passed**, with four existing FastAPI warnings.
- Next safe parallel step: preregister a prepared-only staging service
  activation/rollback review sequence, separate from installation and still
  incapable of invoking systemd. Do not execute installation or activation
  until a purchased VPS passes admission and the user explicitly approves.

## Latest handoff - staging activation and rollback are prepared-only

- Added a versioned activation/rollback review policy, pure builder, CLI, and
  deterministic tests. It accepts only a fresh hash-bound execution checklist
  plus a future installation attestation that proves the exact revision, four
  installed unit hashes, successful systemd verification/daemon reload, and
  initially inactive/disabled services.
- A ready review presents structured `argv` only. Activation is ordered as
  derivatives, Forward Shadow, then the observability timer, with a read-only
  state check before enablement. Rollback is the exact reverse, preserves data,
  and contains no file/database deletion.
- The runner cannot invoke commands or authorize service activation, canonical
  role change, local shutdown, migration, strategy mutation, or paper/real
  orders. The timer is activated; its oneshot observability service is not
  directly enabled.
- Real local proof correctly returned `CHECKLIST_BLOCKED` with zero activation
  and rollback commands: no installation attestation exists, the prior
  checklist itself was blocked/stale, and its revision differs from HEAD.
- Full verification is **1039 passed**, with four existing FastAPI deprecation
  warnings and no failures.
- Next safe step is a read-only post-install attestation collector/validator.
  It may inspect installed unit hashes and inactive/disabled systemd state on
  an admitted VPS, but must not install, reload, start, enable, stop, disable,
  migrate, or change any trading authority.

## Latest handoff - post-install state is read-only attested

- Added a versioned post-install policy, pure evaluator, Linux adapter, and
  deterministic tests. It binds the fresh execution-checklist hash and exact
  Git revision to all four installed systemd-unit hashes.
- Its only permitted host observations are file reads/hashes,
  `systemd-analyze verify`, `systemctl show NeedDaemonReload`,
  `systemctl is-active`, and `systemctl is-enabled`. It invokes no mutating
  systemd, installation, migration, strategy, Telegram, paper, or real-order
  action.
- A valid attestation additionally requires no pending manager reload and all
  three activatable units inactive and disabled. The activation review now
  consumes this truthful state rather than claiming proof that a particular
  daemon-reload command ran.
- Real local proof is correctly `PLATFORM_BLOCKED`: this host is Windows, no
  installed VPS units exist, and the prior execution checklist is blocked,
  stale, and pinned to an older revision. Installation remains incomplete.
- Full verification is **1053 passed**, with four existing FastAPI deprecation
  warnings and no failures.
- Next safe parallel preparation is a read-only post-activation health
  acceptance contract. After that, further VPS progress should wait for the
  actual host rather than accumulating speculative orchestration layers.

## Latest handoff - post-activation health acceptance is frozen

- Added a versioned policy, pure evaluator, read-only adapter, and tests for
  the final staging activation health gate. It hash-binds the post-install
  attestation and activation review to one exact Git revision.
- Acceptance requires derivatives, Forward Shadow, and the observability timer
  active/enabled; fresh market, strategy, and derivatives health; both SQLite
  databases `quick_check=ok`; and Telegram/real-order authority false.
- The adapter invokes only `systemctl is-active`, `systemctl is-enabled`, JSON
  reads, and read-only SQLite quick checks. It cannot start a staging window,
  change canonical role, stop local collection, migrate data, or submit orders.
- Real local proof is correctly `PLATFORM_BLOCKED`. The Windows runtime itself
  remains healthy: shadow/strategy/derivatives are fresh and both databases are
  `ok`; no Linux service state or valid VPS prerequisites exist.
- Full verification is **1065 passed**, with the four known FastAPI lifecycle
  deprecation warnings and no failures.
- VPS-independent infrastructure preparation is now bounded and complete.
  Active no-new-data work should pivot to two repository-quality tasks: remove
  the four FastAPI lifecycle deprecation warnings without changing API
  behavior, then perform one consolidated end-to-end operational contract
  audit. Do not invent further VPS orchestration layers before a host exists.

## Latest handoff - FastAPI lifecycle migration is complete

- Replaced deprecated `startup`/`shutdown` event decorators with one FastAPI
  lifespan context. The live runner still starts at most once and its task is
  cancelled and awaited during shutdown; an app without a runner remains a
  no-op lifecycle.
- Added deterministic lifecycle tests for exact start/cancel behavior and the
  runner-free dashboard case. API routes, report construction, database reads,
  strategy decisions, and every trading authority are unchanged.
- Full verification is **1067 passed** with deprecation warnings promoted to
  errors; the previous four FastAPI warnings are gone.
- The next active, data-independent step is the single consolidated
  installation/activation/rollback/staging-window authority and contract audit.
  After that, do not expand the offline VPS orchestration surface without a
  real host or new evidence.

## Standalone TradingView indicator checkpoint

- Added `tools/tradingview/HTF_RSI_OB_ENTRY_ASSISTANT.pine` and usage notes.
  This is explicitly isolated from the ICT research baseline and runtime.
- Workflow: confirmed D1/4H regular RSI divergence -> confirmed 4H OB touch ->
  15m sweep -> closed MSS plus FVG -> pending FVG-midpoint entry, structural
  sweep stop, prior-liquidity target, and configurable minimum R:R veto.
- The script is source-reviewed and `git diff --check` clean but still requires
  compilation in TradingView Pine Editor and visual Bar Replay validation. It
  places no orders and carries no evidence of edge.
- A follow-up external suggestion was reviewed: 500 box/line ceilings were not
  added because this version creates no drawing objects, and the proposed
  `[1] + lookahead_off` wrapper was rejected in favor of TradingView's current
  non-repainting HTF pattern, `[1] + lookahead_on`. Browser installation is
  still pending because no controllable browser surface was available.
- Version 1.1 fixes the first chart-visibility report: it no longer alters the
  candle scale, hides distant/context-irrelevant OB zones by default, and uses
  a dark-theme-safe eight-row table that states the next missing gate. Full
  repository verification remains 1078 passing tests; Pine Editor compilation
  must still be confirmed by the user after replacing the prior script text.
- Version 1.2 adds confirmed chart-timeframe automatic swing trendlines with a
  bounded four-line implementation and moves setup lifecycle wording from the
  table to one-time event-candle labels. The table now reports causal trend
  state instead. This remains a standalone visual aid with no strategy/runtime
  authority; full verification is still 1078 passing tests.
- Real chart feedback rejected that v1.2 presentation. Version 2.0 is a clean
  replacement: two bounded, confirmed-4H structural lines anchored with
  `xloc.bar_time`, deleted after confirmed projection breaks, and no glow,
  context tint, WATCH spam, or setup candle recoloring. Only ARMED, SWEEP,
  actionable PLAN, and ENTRY labels remain. Repository tests are 1078/1078;
  TradingView compilation and visual acceptance are still user-side gates.
- The user subsequently retired the RSI/OB assistant altogether. The active
  standalone prototype is now `PRO_SCALPER_SUITE_V1.pine`, designed afresh for
  five-minute crypto scalping with confirmed 1H bias, EMA/VWAP value pullback,
  sweep/reclaim, displacement/MSS, RVOL, ATR/cost geometry, cooldown, bounded
  plan boxes, dashboard, and closed-bar alerts. The old script remains only as
  history. Pro Scalper has source/regression validation but still needs Pine
  Editor compilation, Bar Replay, paper observation, and visual acceptance.
- Pro Scalper v1.1 fixes initial chart usability: it removes `scale.none`, binds
  plans to the main candle price scale/bar indexes, and explicitly renders
  ENTRY/SL/TP lines, labels, and dashboard prices. Default entry is a pending
  50% displacement-candle retest; signal-close entry is optional. Setup does
  not imply fill. Pine compilation and user visual acceptance remain open.

## Latest handoff - consolidated VPS contract audit is complete

- Added a versioned, read-only cross-policy audit covering nine policies from
  install planning through 48-hour comparison. It checks 13 artifact-chain,
  service-order, rollback, duration/panel-math, universe, database-path, and
  authority invariants.
- The audit found and closed two concrete gaps: VPS proposals now require and
  hash-bind a fresh exact-revision post-activation health report; ambiguous
  `NeedDaemonReload` output now fails closed instead of becoming `false`.
- Pair validation independently checks the projected health age and exact
  readiness keys. The real audit result is `PASS`, all 13 checks true, zero
  blockers, and all mutation/order authorities false.
- Full verification is **1078 passed** with deprecation warnings promoted to
  errors and no failures.
- Details are in `docs/VPS_OPERATIONAL_CONTRACT_AUDIT.md`. Offline VPS
  orchestration preparation is complete; do not create more speculative layers
  before a real host or concrete new evidence exists.

## Phase 5 research outcome tracker

- Phase 4.7B has now been runtime-observed by the user with all failures zero:
  235 A-anchor checks, 117 directional checks, and zero same-bar, trigger-parity,
  duplicate-BOS, invalid-order or duplicate-publication failures.
- `tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine` remains the
  only production Pine source. Phase 5 was added strictly after authoritative
  plan selection and alerts as an observational ledger/outcome layer.
- Each unique selected plan stores frozen A/B, LONG/SHORT, VALID/STRONG,
  entry/stop/target, target ID, gross/net geometry, votes, regime, volatility,
  epoch and lifecycle timestamps. Duplicate, ledger-mutation,
  outcome-mutation and plan-bar-resolution counters must remain zero.
- Outcome observation starts at X+1, never plan bar X. Completed OHLC bars yield
  TARGET, STOP, AMBIGUOUS, or (after the default 48-bar research horizon)
  EXPIRED. Ambiguous outcomes are never silently wins; strict and pessimistic
  summaries are both displayed.
- The table covers loaded-history summary, funnels, plan mix, terminal reasons,
  R:R distribution, proxies and self-audits. Data Window exports expose the
  requested cumulative counts/rates. Non-5m charts report `5m REQUIRED` and
  publish no research-looking zeros.
- Current automated evidence: **45/45 focused Pine-contract tests and
  1,123/1,123 repository tests pass**; `git diff --check` is clean. No Pine
  compiler is locally available. Next action is TradingView compilation and a
  normal loaded-history screenshot/counter return; do not optimize from the
  first empirical sample.

## Phase 5.1 CE10295 structural refactor

- The first real Phase 5 compilation failed with TradingView CE10295 (main body
  too long). This is a compiler-architecture issue, not strategy evidence.
- The surgical fix moves all 322 existing `table.cell` executions for the main,
  diagnostics, transition, Phase 4.7B and Phase 5 dashboards into one
  presentation-only function. Global scope retains table construction, one
  last-bar call, every plot and all eleven alerts.
- The helper performs no `:=` scalar mutation and has no path into trading or
  research accounting. The Pine diff changes only the rendering wrapper;
  Phase 5 ledger/outcomes/funnels/statistics and Phase 4.7B counters are intact.
- Structural estimate: main-body executable lines 1,886 -> 1,502; global
  `table.cell` calls 322 -> 0. Tests are 46 focused and 1,124 full, all passing.
- Next action: paste/refresh the authoritative file in TradingView and compile.
  Do not claim CE10295 resolved until that real compiler pass succeeds.

## Phase 5.2 CE10116 external-element split

- TradingView reported the Phase 5.1 `f_renderAllTables` helper captured 360
  external elements, exceeding Pine's 254 limit. The main-body extraction was
  correct, but the presentation dependency surface was too concentrated.
- The monolithic helper is gone. Rendering is split into eight small helpers:
  main, diagnostic structure, diagnostic A, diagnostic B, directional,
  Phase 4.7B, Phase 5 summary, and Phase 5 details.
- Conservative estimated budgets are respectively 54, 65, 59, 86, 44, 72,
  107, and 90. Repository guard limit is 180. Main-body table cells remain zero
  and all 322 cells are retained inside helpers.
- No trading, ledger, outcome, funnel, statistic, audit, input, plot or alert
  expression changed. Focused tests are 47/47; full tests are 1,125/1,125.
- Next action is another real TradingView compile of the authoritative file.
  Return the complete next compiler message or, if accepted, the Phase 5 table
  and self-audit counters.

## Phase 5.3 zero-plan bottleneck audit

- Real TradingView compilation accepted Phase 5.2, closing both prior CE10295
  and CE10116 errors. Current BTCUSDT 5m evidence is zero plans while Setup A
  reached 101 created, 64 pullbacks, and 42 armed instances; Phase 4.7B reported
  318 anchor checks and zero failures. Setup B was active but exact counts were
  not supplied.
- Source order is intact: candidate -> concurrency -> selected event -> frozen
  plan/chart/alert -> Phase 5 registration -> later reset. No proven plan-event
  or registration defect was found and no trading rule was changed.
- Phase 5.3 adds unique setup-stage counters for the final A/B path, causal
  trigger/retest-confirm observations, geometry and net-R:R decomposition,
  candidate/selection/issue/registration parity, one-shot rejection reasons,
  R:R histograms, and latest-candidate snapshots. These are read-only and render
  inside the existing Phase 5 table.
- Static limits remain guarded: estimated main body 1,657 <= 1,700, zero global
  table cells, maximum renderer estimate 107 <= 180, two HTF requests, and
  eleven unchanged alerts. Verification is **59 focused and 1,137 full tests**,
  all passing. Next: compile the authoritative file in TradingView and return
  the A/B Phase 5.3 funnel, R:R, geometry, parity, and latest-rejection rows.
  Do not tune from these observations.
