# Forward Research and Validation Plan

Status: **active plan; execution steps remain evidence-gated**
Last updated: **2026-09-20**

This document is the durable continuation plan for the HTF swing strategy.
It records both completed foundations and the agreed order of future work so a
terminal or agent-session restart cannot silently change the research path.
`docs/ROADMAP.md` remains authoritative for repository phases; this file gives
the detailed ordered plan for the current HTF prospective-validation track.

## Parallel execution policy

From 2026-09-20 the plan runs in two isolated lanes defined in
`docs/PARALLEL_VALIDATION_TRACKS.md`. Lane A continues forward collection and
retains every operational and edge gate. Lane B may execute offline census,
definition, registration, and ablation work while Lane A accumulates calendar
evidence. Lane B has no authority to mutate the running collector or promote a
challenger; promotion remains separately registered and forward-evidence-gated.

## Frozen strategic position

- The old 15-minute alpha-tuning branch is frozen for reproducibility.
- The active research model uses Daily context, a 4H liquidity sweep and
  structural thesis, and a closed 1H retracement/rejection confirmation.
- Strong 4H reclaim and the 1H confirmation result are development evidence,
  not proof of forward edge or production readiness.
- ICT remains the primary framework. Additional measurements may contextualize,
  rank, weaken, confirm, or veto an ICT candidate; they may not silently become
  a second strategy.
- No feature enters production without a registered hypothesis, causal
  implementation, ablation, out-of-sample evaluation, and accept/reject record.
- Backtest, paper, and live-shadow paths must share domain decisions. Strategy,
  per-trade risk, portfolio risk, and execution vetoes remain ordered and no
  later layer may override an earlier veto.
- Current operation is observation-only shadow collection. Telegram delivery
  and real orders are disabled in `HTF_SHADOW_ONLY` mode.

## Completed foundation

1. **Freeze the old 15m branch.** Retain EXP-0001 through EXP-0010 and their
   negative/diagnostic outcomes without further threshold mining.
2. **Build the Daily/4H/1H swing funnel.** Daily supplies context, 4H owns the
   sweep/thesis/structural stop, and 1H owns execution timing.
3. **Adopt the research base.** Use the registered strong-reclaim condition and
   closed 1H rejection market confirmation from EXP-0020/EXP-0021.
4. **Start prospective collection.** EXP-0022 journals causal HTF lifecycle
   events without giving them live-order or Telegram authority.
5. **Capture delivery facts.** Record fresh quote, confirmation age, adverse
   drift, live RR, and delivery latency.
6. **Track prospective outcomes.** Persist frozen shadow plans, MFE/MAE, fees,
   conservative same-bar ambiguity, and restart-safe outcomes.
7. **Harden collector reliability.** Use a singleton process lock, atomic fact
   commits, idempotency, and explicit restart reconciliation.
8. **Capture L1 execution telemetry.** Record bid/ask, spread, top quantity,
   mark/index price, funding, and exchange timestamps.
9. **Capture bounded depth.** Record 20 levels and book-walk estimates for the
   registered reference notionals, including visible fill fraction and impact.
10. **Stress execution costs.** Evaluate the same closed prospective trade under
    1x/2x/3x commissions, spread, two-sided slippage, and adverse funding.
11. **Model paper market IOC states.** Journal NEW, PARTIALLY_FILLED, FILLED,
    CANCELED, REJECTED, and EXPIRED-capable immutable events without real orders.
12. **Apply portfolio/inventory policy in shadow.** Serialize concurrent
    decisions and enforce the registered per-symbol, directional, cluster, and
    total risk caps while preserving vetoed candidates for study.
13. **Classify large-order scheduling suitability.** Label reference notionals
    as `DIRECT_MARKET`, `TWAP_CANDIDATE`, or `VETO_INSUFFICIENT_DEPTH`; do not
    submit or simulate invented TWAP slices yet.

## Ordered next steps

14. **Forward Shadow Report / Dashboard — implemented.** The `/forward` page
    and `/api/forward-shadow` endpoint build a read-only, deterministic report
    from journaled SQLite facts. They show:

    - the HTF candidate funnel and `ARMED`, `ACTIONABLE`, `MISSED`,
      `INVALIDATED`, and `EXPIRED` counts;
    - fresh-quote, L1, and depth capture rates with explicit denominators;
    - paper full-fill, partial-fill, cancel, reject, and expiry rates;
    - portfolio veto counts and attributable reason codes;
    - direct-market, TWAP-candidate, and insufficient-depth distributions by
      reference notional;
    - open and closed prospective trades, MFE/MAE, net expectancy, profit
      factor, and chronological max drawdown;
    - separate 1x/2x/3x cost-stress results without mixing notionals or treating
      incomplete visible fills as completed trades;
    - reconciliation/data-quality issues and progress toward both checkpoints.

    The report changes no strategy, risk, portfolio, execution, Telegram, or
    order decision. Empty and small samples must be displayed honestly and
    must not produce a profitability claim. Capture-rate denominators and the
    operational confirmation checkpoint use only `LIVE` confirmations.
    `RECOVERED` confirmations remain visible in the funnel and quality split,
    but do not create an impossible quote requirement after the fact.

15. **Forward operational-quality checkpoint — active.** Wait for at least 30 genuine
    post-registration HTF confirmations and require at least 90% quote capture.
    EXP-0022B expands the fixed cohort from seven core contracts to 60
    preregistered active, liquid USDT perpetuals while preserving the frozen
    strategy and the original seven-symbol core subset. Membership was fixed
    while the checkpoint still contained zero confirmations, so no observed
    outcome selected the expansion.
    Diagnose missing, late, duplicated, or unreconciled observations before
    interpreting strategy performance. Closed-bar reconnect gaps are persisted
    and causally backfilled; recovered confirmations do not masquerade as live
    quote captures. Cohort expansion shortens expected calendar collection time
    but does not lower the gate or authorize Step 16 early.
16. **EXP-0023 — Feature Census — completed offline audit.** Inventory the current causal availability and
    information-family role of PD arrays, FVG, inverse FVG, order blocks,
    breakers, CSD, trend alignment, and relative volume. This is an audit only;
    none enters production at this step. The census found active HTF use of FVG,
    Daily value/trend context and displaced 4H MSS; legacy-only OB use;
    infrastructure-only breaker support; and no iFVG, CSD, or relative-volume
    implementation. No feature was promoted.
17. **EXP-0024 — Entry Route Ablation — completed offline; no challenger nominated.** On a preregistered dataset, compare the
    frozen 1H rejection route against CSD, inverse-FVG confirmation, and an
    explicitly defined union. The mechanical, closed-bar CSD and iFVG
    definitions, conservative invalidation precedence and deterministic union
    tie order are frozen in the experiment manifest before implementation.
    Preserve the same 4H thesis, stop, cost model,
    and evaluation population; reject routes that only mine trade count.
    Baseline parity reproduced EXP-0021 exactly. CSD underperformed the H1
    rejection baseline; iFVG retained only 30.4% of its closed trades; and the
    controlled union marginally worsened max drawdown. All failed at least one
    preregistered acceptance check, so H1 rejection remains the baseline and
    EXP-0022B is unchanged.
18. **EXP-0025 — PD Array Quality — completed offline; metadata labels only.** Test whether causally available ICT
    location/PD-array context improves robust net expectancy and drawdown
    without collapsing opportunity frequency or double-counting structure.
    Daily value-location alignment and high source-FVG middle-body fraction met
    the preregistered descriptive cohort checks and are nominated only for a
    separately registered forward metadata study. They are not gates or an
    additive score. The Daily second-half advantage was only about 0.001R and
    is explicitly treated as fragile. FVG-width cohorts were under-populated;
    aligned active OB and breaker overlap occurred zero times and remain
    inconclusive rather than rejected.
19. **EXP-0026 — Volume / Participation — completed offline; one metadata label nominated.** Test a simple, causal relative-volume
    participation measurement as context or ranking evidence. It must not
    replace ICT setup identity or become an arbitrary hard gate. Elevated 1H
    rejection-candle volume relative to the preceding 20-bar median met the
    preregistered descriptive checks (9 trades versus a 14-trade complement)
    and is nominated only for separate forward metadata. The 4H MSS-volume
    bands lacked the required second-half branch sizes. No absolute volume
    threshold, score, strategy filter, or EXP-0022B change was made.
20. **EXP-0027 — Playbook Separation — completed offline; identities separated for independent research.**
    The latest causally confirmed Daily structure direction at the 4H sweep
    separates `TREND_CONTINUATION` (signal aligned with Daily structure) from
    `HTF_LIQUIDITY_REVERSAL` (signal opposed to Daily structure). All 23 frozen
    H1-rejection outcomes received exactly one identity and EXP-0026 baseline
    parity held. The development sample contained 6 continuation trades
    (-1.0316R expectancy; zero wins) and 17 reversal trades (+0.6295R;
    PF 2.302). These small, already-observed cohorts justify separate lifecycle
    reporting only. They do not prove reversal edge, reject continuation,
    create a hard gate, or alter EXP-0022B.
21. **Evidence-based portfolio development — forward panel collection active.**
    EXP-0028 preregisters the readiness gate and adds append-only, observation-
    only 1H return facts with explicit `LIVE`/`RECOVERED` quality. Correlation
    and beta remain forbidden until the 60-symbol panel has at least 2,160
    complete hours, three 720-hour windows, 95% panel coverage, no unresolved
    gaps, and at most 10% recovered observations. The first checkpoint is
    correctly `COLLECTING_FORWARD_DEPENDENCE_PANEL`; no correlation/beta was
    estimated. The conservative one-cluster policy and all R caps remain active.
22. **Two-stage Telegram delivery - shadow contract implemented.** EXP-0029
    projects `WATCHLIST/ARMED` into one idempotent early notice and permits an
    entry instruction only at `ACTIONABLE`. `MISSED` is terminal and explicitly
    says not to chase; invalidated/expired opportunities cannot reopen. External
    delivery requires both the Step 15 operational gate (at least 30 genuine
    forward confirmations and at least 90% quote capture) and a separate
    Telegram-mutation enablement. Neither is bypassed: the current adapter is
    untouched and the audit emits zero external messages.

### Capacity-gated universe expansion

EXP-0022C preserves the registered 60-symbol core and adds a separately
attributable 40-symbol extension, producing a 100-symbol observation-only
cohort. Expansion was accepted only after causal performance engineering:
new-entry scans are skipped when the latest closed H1 bars cannot form an FVG,
and structure-break/swing-sweep detection uses indexed causal state. The frozen
EXP-0027 results retained exact parity. The all-100 scan measured 35.396 seconds
against a pre-activation amended 40-second capacity limit and the unchanged
60-second quote-age rule; the observed steady-state sample required 4.225
strategy seconds for 11/100 symbols. Portfolio caps, the shared-beta safety
cluster, strategy thresholds, Telegram, and order authority are unchanged.

After all registered experiments and forward checkpoints finish, the next
evidence-driven program will be produced under
[`POST_EXPERIMENT_PLANNING_GATE.md`](POST_EXPERIMENT_PLANNING_GATE.md). Until
then, reliability and offline research may continue in parallel but cannot
rewrite the active forward baseline.

23. **TWAP decision - forward evidence gate registered.** EXP-0030 evaluates
    $1k, $10k, and $50k reference notionals separately from post-registration
    genuine confirmation, depth, scheduling, and terminal paper-order facts.
    It requires at least 30 genuine confirmations, 90% depth capture, 30
    decisions per notional, 90% terminal paper coverage, and zero orphan
    scheduling decisions before any tier decision. Depth vetoes are capacity
    failures, not invented TWAP liquidity. Only a qualifying `TWAP_CANDIDATE`
    rate may nominate a separately registered deterministic paper-slicing
    ablation; direct-market dominance rejects that complexity for the tier.
    The initial report is correctly collecting with zero eligible facts. No
    TWAP slices, orders, Telegram messages, or active decisions were added.
24. **Venue/demo reconciliation - offline contract ready.** EXP-0031 now
    implements the pure shared state machine for acknowledgement, partial fill,
    fill, cancel, reject, expiry, timeout, duplicate, sequence-gap, reconnect
    snapshot and terminal-conflict handling. Timeout moves the order to
    `UNKNOWN` and requires a venue query; blind resubmission is always forbidden.
    The offline matrix passes with zero external requests and zero submitted
    orders. Actual demo activation remains closed until explicit demo
    credentials and user authorization are provided; it then requires at least
    20 completed lifecycles, 100% acknowledgement capture, 100% final-state
    reconciliation, every registered failure/reconnect scenario, and zero blind
    resubmissions.
25. **Forward edge evaluation — gate registered and collecting.** EXP-0032
    reads only post-registration prospective facts and requires at least 50
    closed forward trades, positive net expectancy, profit factor above 1,
    no more than 10R chronological max drawdown, at least 90% quote capture,
    complete playbook attribution, clean gap reconciliation, and a passing
    notional-specific 1x/2x/3x cost-stress tier. Portfolio-approved, vetoed,
    and execution-scheduling branches remain separately attributable. The
    initial checkpoint correctly has zero eligible closed trades and makes no
    edge claim. In parallel, [`STRATEGY_RESEARCH_PROGRAM.md`](STRATEGY_RESEARCH_PROGRAM.md)
    defines the evidence controls and ordered observation-only candidate queue;
    it cannot change the running baseline.
    EXP-0033 now implements SR-01's append-only forward metadata contract for
    playbook identity, Daily value location, source-FVG body quality, and H1
    relative volume. Both lifecycle events and metadata carry explicit
    `LIVE`/`RECOVERED` quality. The labels cannot score, gate, size, veto,
    notify, or execute a candidate; stratified analysis waits for 30 live
    confirmations and at least 95% metadata capture.
    EXP-0034 preregisters SR-02's playbook-specific single-label attribution.
    It waits for 50 closed forward trades, at least 95% metadata coverage,
    adequate representation of both named playbooks, and two sufficiently
    diverse arms before revealing a descriptive delta. Core-60 and
    extension-40 remain attributable. The report cannot nominate a label or
    modify the baseline.
    EXP-0035 adds a complete trial ledger so failed and inconclusive research
    cannot disappear from selection-risk accounting. All 41 experiment
    manifests are classified; 46 observed configurations, 8 observed
    descriptive questions, and 18 planned forward questions are recorded.
    They are not treated as independent tests. PBO remains deferred until a
    validated comparable time-block return matrix exists.
    EXP-0036 preregisters SR-05 without changing collection or decisions. It
    derives fixed UTC blocks, a frozen L1 spread contrast, separate depth-route
    context for $1k/$10k/$50k, and a causal 24-hour volatility-change label
    from journal facts available by confirmation time. Playbooks and capacity
    tiers stay separate; unavailable labels and small arms remain visible but
    cannot produce a regime veto or production rule.
    EXP-0037 adds an independent strategy-pipeline liveness proof. A fresh
    return panel no longer suffices by itself: every symbol/hour must also show
    either a full HTF evaluation or an intentional causal FVG-prefilter skip.
    Source-not-ready and pipeline-error states are explicit and persistent;
    the supervisor may restart only after the existing persistent-staleness
    threshold. No strategy decision changes.
25A. **Trader intraday playbook research — specification audit registered.**
    EXP-0038 treats the supplied Daily-bias, London DR/IDR, Asia-liquidity,
    supply/demand, wick, and 1m/5m CHoCH method as a separate ICT-aligned
    playbook. Exact timezone/DST, session, zone, CHoCH, stop/target, and risk
    semantics must be frozen before code or outcome analysis. The first active
    work is source and causal-data feasibility; the running HTF baseline and
    forward sample remain unchanged.
26. **Limited live — explicit approval only.** Consider minimal risk only after
    all preceding gates pass, with a kill switch, exposure caps, reconciliation,
    and explicit user approval. No earlier step grants production authority.

## Restart checkpoint

On the next session, begin with [`RESTART_HANDOFF.md`](RESTART_HANDOFF.md), then
resume the active **Step 15 operational checkpoint** and the registered
EXP-0028B/EXP-0030/EXP-0032/EXP-0033/EXP-0034/EXP-0036/EXP-0037 collection gates,
EXP-0035 trial accounting, and EXP-0038 specification audit. Keep the Step 14 report
read-only and do not reinterpret recovered observations as live evidence.
Before changing or restarting the collector, verify the exact running process
and command line; do not assume a remembered PID is still valid. Preserve all
append-only prospective facts and do not reset or reinterpret the forward
sample. The active collector profile is EXP-0022C's fixed nested 100-symbol cohort;
the launcher PID may own a separate Python worker process on Windows, so health
checks must inspect the process tree and the collector log rather than assuming
the launcher's working-set value is the worker's.
Do not implement an SR-03 challenger or a production feature until EXP-0034's
frozen forward sample gates permit descriptive review.

The read-only `scripts/run_forward_checkpoint_bundle.py` command produces one
current operational snapshot without rewriting experiment reports. It covers
both the core-60 and nested 100-symbol dependence panels so EXP-0028B cannot be
silently omitted during manual restart checks. It has no promotion or runtime
decision authority.

The bundle also applies a monitor-only two-hour freshness alarm to the latest
complete hourly panel and reports the latest all-`LIVE` complete hour plus any
symbols missing from the newest observed hour. Freshness can request
operational attention, but it cannot change a preregistered research-readiness
decision or any trading decision.

Long-running collection is supervised according to
[`FORWARD_SHADOW_OPERATIONS.md`](FORWARD_SHADOW_OPERATIONS.md). The supervisor
writes an atomic heartbeat every minute, restarts an exited collector, and
restarts a persistently stale collector only after the separate 2.5-hour
operational threshold is breached for three checks. Windows Task Scheduler
restores the supervisor at user logon. None of these mechanisms changes the
frozen model or grants Telegram/order authority.

Sparse supervisor lifecycle and recovery events are additionally retained in
a versioned append-only operational journal. The unified checkpoint summarizes
24-hour, seven-day, and cumulative restart requests so a reboot cannot erase
the long-horizon reliability history. This audit remains observation-only.

The supervisor also checks the newest observed panel against the exact frozen
100-symbol membership. A partial panel therefore exposes the specific silent
symbol or symbols even while the process and WebSocket remain alive. Coverage
changes are durable operational events; they do not alter the strategy or
independently bypass the existing persistent-staleness restart policy. A frozen
three-minute settlement window keeps normal sequential arrival of the 100
hourly rows from being classified as a coverage disruption.

Positive long-run liveness is retained separately from transition events. The
supervisor appends a health attestation at startup and every six hours with the
current panel and exact-universe coverage evidence. The checkpoint exposes
attestation freshness and overdue historical intervals, so months of apparent
silence cannot be mistaken for uninterrupted healthy collection.

Forward evidence durability is protected by a daily online SQLite backup with
post-copy integrity verification, required-table/row-count/watermark restore
probe, SHA-256 fingerprinting, and 14-copy retention. Backup failures are
operational attention and retry hourly without stopping collection. This does
not alter, backfill, or reinterpret any journal fact and does not constitute an
off-machine disaster-recovery guarantee.
