# Roadmap

## Phase 0 — Project Constitution & Architecture

Status: **complete (documentation and boundaries)**.

Delivered: scope/constitution, modular-monolith architecture, authority chain, initial contracts, causality/backtest rules, risk constitution, experimentation/configuration/testing strategy, open decisions, and Phase 1 task plan.

No trading logic, market data, backtests, claimed edge, exchange access, ML, UI, or SaaS infrastructure is delivered.

## Phase 1 — Market Data Foundation

Goal: timestamp-safe, deterministic, inspectable minimum data foundation for later Daily/4H/1H research. Initial required scope is OHLCV only.

### Ordered task breakdown

1. **P1-01 — Decisions and fixtures:** choose runtime, instrument/timeframe/UTC/decimal conventions and one initial source; create provenance-recorded normal/gap/duplicate/malformed/out-of-order fixtures.
2. **P1-02 — Core data values:** implement `InstrumentId`, `Timeframe`, `Candle`, lineage, manifest, and quality types with invariant/property tests.
3. **P1-03 — Source port and one adapter:** paginated historical port and exactly one OHLCV adapter/file importer; repeat ingestion is duplicate-safe.
4. **P1-04 — Normalization:** canonical UTC schema, interval inclusion, availability policy, precision and traceability tests.
5. **P1-05 — Data Quality Guardian v1:** malformed OHLC, negatives, duplicate conflicts, gaps, misalignment, ordering, staleness, and forming-bar policies with typed issue codes.
6. **P1-06 — Storage spike/ADR:** compare smallest viable local formats; select one and implement immutable manifests, partitions and checksums with round-trip tests.
7. **P1-07 — Deterministic replay:** injected clock, ordered stream, explicit tie-breaking and range-boundary tests; identical replay hash.
8. **P1-08 — Multi-timeframe aggregation:** causal Daily/4H/1H bars; HTF publishes only at close; session/DST boundaries tested.
9. **P1-09 — Leak/determinism suite:** prefix-invariance harness; a deliberately leaky test implementation must be detected.
10. **P1-10 — Narrow operational CLI:** ingest/validate/manifest/replay only; output manifest, quality report, hashes and non-secret resolved config.
11. **P1-11 — Phase review:** audit reproducibility, quality policy, storage behavior and readiness for Phase 2.

### Exit criteria

- Same raw input/config produces the same normalized version, quality report, and replay order.
- Records have canonical identity, UTC boundaries, availability semantics, lineage, and schema version.
- Gaps/duplicates/conflicts/staleness are observable; invalid data blocks tradable replay.
- Daily/4H/1H closed bars are causal and boundary-tested.
- Pinned datasets are immutable and future suffixes cannot revise eligible prefix outputs.
- No ICT strategy, PnL backtest, live order, or later-phase context has leaked into Phase 1.

## Later phases

2. Market Structure Engine
3. Liquidity Engine
4. ICT Location & Displacement
5. Playbook Engine and state machine
6. Core Backtest Engine
7. Baseline ICT Validation
8. Auction Context
9. Order Flow / Derivatives
10. Global Market Context / relative strength / breadth / regime
11. Risk and Portfolio Engine
12. Trade Management and counterfactual exits
13. Advanced Validation
14. Meta-labeling ML, only with sufficient data
15. Paper Trading
16. Limited Live, only after explicit readiness approval

Each phase receives acceptance criteria before implementation. SaaS is not on this roadmap.

## Exit-target research safety sequence

This narrow research track is explicitly gated from production trade
management:

1. **Shadow selector — implemented:** create immutable, causal liquidity-aware
   `ExitPlan` values and journal them after the live notification task has
   started. Selection failures are observable and have no strategy, risk,
   execution, or Telegram authority.
2. **Partial-exit simulation — research infrastructure implemented:** evaluate
   frozen entries with conservative OHLC ambiguity handling and explicit fees.
   This does not change production orders or live position management.
3. **Variant A/B decision — pending evidence:** compare the baseline and
   variants out of sample. Production adoption requires improved expectancy R
   and drawdown profile under the same production-filled signal population and
   identical entry assumptions; otherwise the baseline remains authoritative.

## HTF swing redesign track

Status: **strict alpha funnel implemented and measured descriptively; no production authority**.

- The 15m alpha-tuning branch is frozen after EXP-0010 and retained for
  reproducibility only.
- Daily owns context, 4H owns the sweep/thesis/structural invalidation, and 1H
  owns retracement execution. 15m may later refine execution but cannot define
  the trade thesis.
- The signal-delivery lifecycle is specified as `WATCHLIST`, `ARMED`,
  `ACTIONABLE`, `MISSED`, `INVALIDATED`, and `EXPIRED`.
- Before strategy implementation, EXP-0011 must verify venue consistency,
  causal Daily/4H/1H construction and sufficient chronological coverage.
- EXP-0011 exposed one native-4H/source-1H contradiction. EXP-0012 accepted a
  pinned USD-M 1H stream as the sole source for causal 4H/Daily aggregation;
  the native 4H file is quarantined from decisions.
- EXP-0013 implemented the first causal Daily/4H/1H funnel. It produced only
  two structurally and economically feasible candidates from 1,155 4H sweeps
  in the development dataset. That population is insufficient for a PnL or
  edge claim and must not be loosened by threshold mining on the same history.
- EXP-0014 kept those rules frozen across seven USD-M majors and still found
  only nine candidates, confirming that strict Daily gates, not BTC alone,
  were the primary operational bottleneck.
- EXP-0015 corrected the role of Daily evidence from eligibility veto to
  observable quality context while preserving the 4H setup identity, 1H
  execution, structural stop, Daily target, RR, and cost rules. After removing
  duplicate ownership of the same 1H entry, it produced 63 candidates (about
  31.5/year), of which 60 passed the unchanged cost veto.
  This variant is nominated for causal outcome replay only; it has no live or
  profitability authority.
- EXP-0016 replayed those candidates with 24-hour limit validity and
  conservative 1H ambiguity rules. Fifty trades closed at -0.2052R expectancy,
  0.753 profit factor, and 23.10R signal-level max drawdown. The research gate
  failed; the result is diagnostic and cannot enter production.
- EXP-0017 verified the Daily-bias label against its exact break provenance and
  timestamp prefixes: zero label mismatches, zero prefix failures, 4.67-day
  median age, and no context older than 30 days. The adverse aligned-trade
  outcome is therefore not explained by leakage or staleness. Daily direction
  remains descriptive while entry-path MFE/MAE is audited next.
- EXP-0018 found that 11 of 39 stopped trades had already reached a causally
  observed +1R and four had exceeded +1.5R before stopping. This nominated a
  single-factor breakeven test; the share never reaching +0.5R was 48.7%, just
  below the registered entry-redesign threshold.
- EXP-0019 rejected breakeven-after-1R. It reduced max drawdown from 23.10R to
  17.89R and rescued 11 losses, but cut four target winners, reduced profit
  factor from 0.753 to 0.671, and worsened second-half expectancy. Research now
  returns to 4H reclaim and 1H entry-quality alpha rather than exit tuning.
- EXP-0020 applied the previously registered 0.50 sweep-reclaim ratio without
  threshold search. It retained 74% of closed trades, improved signal-level max
  drawdown from 23.10R to 15.96R, and improved second-half expectancy, but net
  expectancy remained negative at -0.1940R. Strong reclaim is nominated only
  as the research base for causal 1H entry-confirmation work.
- EXP-0021 compared that frozen strong-reclaim base as a passive limit with a
  later closed 1H retrace-and-rejection market confirmation. The confirmation
  variant retained 23 closed trades (62.2%), improved net expectancy from
  -0.1940R to +0.1962R, profit factor from 0.758 to 1.313, and signal-level max
  drawdown from 15.96R to 5.05R. It is nominated for a separately registered
  prospective replay only: the sample is small, the history is already
  observed, and modeled market fills exclude latency/slippage.
- Telegram integration follows the pure lifecycle contract and begins in
  shadow mode; the current live decision path remains unchanged until explicit
  validation and approval.
- EXP-0022 registered the prospective protocol and installed an append-only
  delivery collector. Binance quote capture starts concurrently with Telegram,
  records lifecycle/reason and timing facts, and has no veto authority. Legacy
  live rows test the plumbing but cannot count as evidence for the frozen HTF
  model; the first matching checkpoint requires 30 forward confirmations.
- The frozen strong-reclaim plus 1H rejection model is now connected as a
  Telegram-isolated live shadow pipeline. It consumes only complete hourly
  bars, records idempotent lifecycle events, admits no warm-up candidate as a
  new forward signal, and restores only journal-proven active candidates after
  restart. Its context buffer is seeded from hash-verified EXP-0014 histories
  and is independent of the shorter production/dashboard buffer.
- An explicit `HTF_SHADOW_ONLY` runtime mode now isolates this collector from
  legacy strategy scans, legacy outcome mutation, Telegram, and execution-side
  metadata calls. This completes the first operational-isolation step; it does
  not yet provide real-quote HTF fills or forward outcome tracking.
- Fresh-quote capture is now attached to new HTF confirmations. It records
  adverse entry drift, live RR, confirmation age, quote latency, and attributed
  lifecycle status asynchronously with no decision authority. Prospective
  outcome tracking is now attached to `ACTIONABLE` observations: immutable
  shadow plans use the observed quote, append 1H MFE/MAE, apply explicit fees,
  restore safely after restart, and close conservatively on same-bar ambiguity.
  Human-readable aggregate reporting remains the next incomplete step.

## Execution realism and operational reliability track

This track is part of the validation path and does not grant live-order
authority. It precedes any production-readiness decision:

1. **Reliability hardening — implemented:** singleton process locking prevents
   two collectors from writing the same live journal; fresh-quote assessment
   and an actionable shadow trade plan commit atomically; restart reconciliation
   reports legacy/incomplete confirmation facts with explicit reason codes.
2. **L1 telemetry — implemented:** capture best bid/ask, spread, mark/index
   price, funding and top-of-book quantity at every HTF confirmation delivery
   attempt. The facts remain observation-only and do not alter the frozen
   market-delivery classification.
3. **Lightweight depth — implemented:** capture a bounded 20-level book
   snapshot and estimate visible fill fraction, order-size/top-level ratio and
   book-walk slippage for registered 1k/10k/50k USDT reference notionals on
   both sides. L2 is execution context, not a competing alpha strategy.
4. **Cost stress — implemented:** project each identical closed prospective
   trade under 1x/2x/3x spread, two-sided book-walk slippage, commissions and
   holding-period funding. Incomplete visible depth produces no invented net R.
5. **Paper execution state machine — implemented for market IOC shadow:**
   journal immutable NEW, PARTIALLY_FILLED, FILLED, CANCELED, REJECTED and
   EXPIRED-capable transitions against a post-decision visible-depth snapshot.
   Partial visible execution cancels the unknown remainder rather than assuming
   a full fill. Venue acknowledgement reconciliation remains for demo/live API.
6. **Portfolio/inventory risk — implemented in shadow:** after strategy and
   per-trade approval, serialize concurrent decisions and cap normalized open
   thesis risk at 1R per symbol, 2R per direction/shared-beta cluster and 3R
   total. Vetoed candidates remain journaled but cannot enter paper execution.
   Static cluster membership is a safety hypothesis, not measured correlation.
7. **Large-order scheduling — suitability implemented:** classify each
   candidate-side reference notional as `DIRECT_MARKET`, `TWAP_CANDIDATE`, or
   `VETO_INSUFFICIENT_DEPTH` from the post-decision book walk. TWAP is nominated
   only when direct impact is material; no TWAP order or slicing is submitted.

## Current HTF continuation plan

The complete, ordered, and restart-safe continuation plan is recorded in
[`docs/FORWARD_RESEARCH_PLAN.md`](FORWARD_RESEARCH_PLAN.md). Step 14's
observation-only Forward Shadow Report / Dashboard is implemented. The active
forward gate is **Step 15: Forward operational-quality checkpoint**. Under the
two-lane contract in [`docs/PARALLEL_VALIDATION_TRACKS.md`](PARALLEL_VALIDATION_TRACKS.md),
offline feature census and preregistered ablation engineering may proceed in
parallel, but cannot modify or replace the running forward baseline. Telegram,
TWAP, venue-reconciliation, forward-edge, challenger promotion, and limited-live
steps remain evidence-gated. EXP-0023 is complete as an audit with no feature
promotion. EXP-0024 is also complete offline: all CSD, iFVG, and controlled-union
challengers failed at least one preregistered acceptance check, so the H1
rejection baseline remains unchanged. EXP-0022B forward collection continues
independently. EXP-0025 subsequently nominated only two descriptive metadata
labels—Daily value-location alignment and high source-FVG middle-body
fraction—for a future registered forward observation. Neither is a gate,
score, or production change; OB/breaker overlap and FVG-width results were
insufficiently populated. EXP-0026 then nominated elevated 1H confirmation
relative volume only as forward metadata; 4H MSS-volume cohorts were
under-populated. No absolute-volume rule, eligibility filter, or collector
decision change was introduced. EXP-0027 then assigned every frozen confirmed
trade to one outcome-independent identity: 6 Daily-aligned trend-continuation
trades and 17 Daily-opposed HTF liquidity-reversal trades. Their sharply
different development outcomes require separate research reporting, not an
inverted gate or a claim of edge. The running EXP-0022B baseline remains
unchanged. EXP-0028 now collects append-only forward hourly return facts for
the registered 60-symbol cohort and enforces a 90-day/three-window readiness
gate before any rolling correlation or BTC-beta estimate. The first checkpoint
is collecting with no model estimate; the static shared-beta cluster and every
existing portfolio R cap remain authoritative.

EXP-0029 now defines and tests the two-stage notification projection without
wiring Telegram: one early `WATCHLIST/ARMED` phase, one entry-capable
`ACTIONABLE` phase, and one non-reopenable terminal phase. `MISSED` is always
`do_not_chase`. External sending remains closed until Step 15 reaches 30 real
forward confirmations with at least 90% quote capture and Telegram mutation is
separately enabled. The running shadow baseline and all trading decisions are
unchanged.

The forward universe is now capacity-gated rather than count-maximized.
EXP-0022C keeps the original 60 contracts as an immutable nested core and adds
40 eligible, registration-time liquidity-ranked contracts. Indexed causal
structure/sweep detection plus a latest-bar FVG prefilter reduced the measured
all-100 serial strategy scan to 35.396 seconds; the steady-state sample scanned
11/100 symbols in 4.225 strategy seconds. Historical EXP-0027 outputs remained
exact. EXP-0028B starts a distinct 100-symbol dependence panel, while every
portfolio R cap and the conservative shared-beta cluster remain unchanged.

The end of the registered EXP sequence is an explicit planning checkpoint, not
an idle period. [`docs/POST_EXPERIMENT_PLANNING_GATE.md`](POST_EXPERIMENT_PLANNING_GATE.md)
defines the evidence required for the next ranked reliability/research/
execution plan. Forward collection continues while causal performance,
observability, replay, and data-quality work proceed in the parallel lane.

Long-run Step 15 collection now has an observation-only supervisor contract,
atomic one-minute heartbeat, exited/stale child restart policy, and a limited-
user Windows logon task installer. The existing live-runner singleton lock
prevents duplicate collectors. Panel and supervisor freshness are reported by
the unified checkpoint bundle; neither mechanism changes strategy decisions or
grants Telegram/real-order authority.

EXP-0030 preregisters the Step 23 TWAP necessity gate. It keeps the $1k, $10k,
and $50k tiers separate and requires sufficient genuine forward confirmations,
depth capture, scheduling decisions, paper terminal coverage, and clean
reconciliation before deciding whether any tier warrants a paper TWAP
ablation. Insufficient visible depth is a capacity veto rather than assumed
sliceable liquidity. The initial checkpoint is collecting; no TWAP execution
logic or authority exists.

EXP-0031 implements and audits the pure Step 24 venue-order reconciliation
contract. Stable client/venue identity, cumulative-fill monotonicity, duplicate
suppression, sequence-gap queries, snapshot recovery, terminal-state closure,
and acknowledgement timeout without blind resubmission are deterministic and
tested. The contract audit makes no external request and submits no order.
Actual demo interaction remains separately authorization- and evidence-gated.

EXP-0032 registers the Step 25 forward-edge readiness gate. It keeps playbooks
and reference notionals separate, requires 50 genuinely forward closed trades,
positive net expectancy, profit factor above one, bounded chronological
drawdown, complete attribution, clean gap reconciliation, and a qualifying
1x/2x/3x cost-stress tier. Its initial zero-sample result is correctly
collecting and authorizes no edge claim. The parallel strategy-improvement
protocol is documented in
[`docs/STRATEGY_RESEARCH_PROGRAM.md`](STRATEGY_RESEARCH_PROGRAM.md); nominated
features remain observation-only until separately registered evidence exists.

EXP-0033 implements the first strategy-improvement data contract without
changing the baseline. At each causal confirmation it can append playbook,
Daily value-location, source-FVG body, and H1 relative-volume labels with
source policy versions and explicit `LIVE`/`RECOVERED` quality. A metadata
failure is isolated from strategy, risk, portfolio, execution, and delivery.
Forward stratified analysis requires 30 live confirmations and at least 95%
capture; no label is promoted at collection time.

EXP-0034 preregisters the subsequent forward attribution report. It evaluates
only three frozen, single-label contrasts inside each playbook and withholds
comparative deltas until both arms satisfy count, symbol-diversity,
concentration, and chronological-half checks. Fifty closed forward trades and
95% metadata coverage are minimum global gates. Readiness opens descriptive
review only; feature nomination and production promotion remain forbidden.

EXP-0035 implements the research trial ledger and classifies every experiment
manifest. It retains failed, negative, baseline, and inconclusive trials and
separates observed configurations from descriptive and future-forward
questions. The ledger exposes prior search without pretending its counts are
independent tests. Probability of backtest overfitting remains unestimated
until a validated strategy-by-time-block return matrix exists.

EXP-0036 preregisters the SR-05 forward context-stability diagnostic before any
eligible outcome exists. It uses existing append-only journal facts to label
fixed UTC blocks, L1 spread context, capacity-specific depth routes, and a
strictly causal 24-hour volatility-change state. Playbooks and $1k/$10k/$50k
capacity tiers remain separate, unavailable data is never backfilled from the
future, and performance stays hidden until the frozen arm-quality gates pass.
The diagnostic is read-only and cannot create a regime veto or modify the
frozen forward strategy.

EXP-0037 closes the long-run strategy-liveness blind spot. The collector now
writes one immutable observation per symbol/hour stating whether the full HTF
engine ran, the causal latest-FVG prefilter intentionally skipped it, source
data was not ready, or the pipeline failed. The checkpoint and supervisor
require a recent healthy 100-symbol strategy panel independently of the return
panel; persistent staleness follows the existing fail-safe restart policy.
This telemetry is observation-only and does not alter the frozen strategy.

EXP-0038 registers a trader-supplied intraday liquidity playbook without
changing that strategy. Daily directional bias, London DR/IDR, Asia liquidity
raids, supply/demand or imbalance returns, wick rejection, and 1m/5m CHoCH are
treated as one separate ICT playbook, not as extra votes in the HTF score. Its
source semantics and minute-data feasibility must be resolved before any
ablation. A successful later candidate still requires chronological OOS and an
isolated forward shadow before user-reviewed promotion.

The Yusuf Trades source audit now catalogs 12 relevant videos and preserves
their rule conflicts. It nominates 5m/15m reaction as the default hypothesis,
keeps 1m CHoCH as a legacy challenger, fixes initial signal risk at 0.5%, and
flags FX/gold/index-to-crypto transfer as unproven. Exact visual definitions
and crypto-specific OOS evidence still block implementation.

EXP-0038 causal definitions v1 now registers timestamp/provenance contracts,
reason codes, and outcome-blind clock interpretations. A DST test proves that
Europe/London is converted causally rather than hard-coded as UTC. Ten visible
semantic fields remain unresolved, so replay, ablation, shadow activation, and
production authority remain fail-closed.

The first outcome-blind BTC annotation is complete for session ranges and Asia
high/low raids. It found 61 complete Asia ranges and retained both London clock
interpretations without choosing a winner. No trade or outcome fields were
computed. Supply/demand, wick, and CHoCH rules must be adjudicated before the
funnel can extend beyond base events.

EXP-0038 entry semantics v1 now freezes two separately attributed location
families, an objective wick morphology, and a close-confirmed MSS definition of
CHoCH. Generic discretionary reaction and correlated vote stacking are banned.
The data layer can now causally aggregate complete 1m bars into 5m bars. Only
blind entry-fact annotation is authorized next; trade plans and outcomes remain
closed.

The blind entry-fact extension found at least one location/confirmation fact in
41 of 43 single-sided BTC raid opportunities. This is classified as definition
saturation, not edge. Threshold mining and outcome access remain prohibited;
the next pass added source-backed quality labels without gating the population.

EXP-0038 quality-label annotation is now complete for the first causal touch of
each FVG/order-block and 5m/15m stratum. Freshness was highly concentrated at
four hours or less, while displacement and preceding-liquidity labels divided
the sample more evenly. DR/IDR overlap differed materially between the two
unselected clock interpretations, so event frequency cannot choose the clock.
No composite, hard gate, outcome, or runtime change was introduced. The current
43-opportunity BTC-only population is insufficient for credible multi-arm
outcome attribution; the next research dependency is versioned multi-symbol
minute data, not retrospective threshold selection.

The EXP-0038 minute dependency is now materialized as a frozen 10-symbol
Binance USD-M cohort. BTC, ETH, BNB, SOL, XRP, ADA, DOGE, LINK, AVAX, and LTC
each contain exactly 525,600 closed 1m bars over one common 365-day interval,
for 5,256,000 rows total. Independent validation found zero gaps, duplicates,
ordering defects, malformed OHLCV rows, or availability-time violations. Six
development and four held-out symbols were assigned before outcome access.
The next step is multi-symbol blind event/funnel annotation; outcome replay and
entry-route ablation remain closed.

EXP-0038 multi-symbol blind annotation is complete. Across the fixed cohort it
found 2,643 single-sided raid opportunities and at least one entry fact in
2,509 (94.93%). Development and held-out incidence were 94.55% and 95.49%,
respectively, confirming that definition saturation is not BTC-specific. The
route and location counts overlap and cannot be stacked as confidence. Quality
labels remain descriptive, no clock was selected, and no outcome was accessed.
Before route ablation, the remaining daily-bias, structural invalidation,
target-room, expiry, and missed-entry semantics require a blind feasibility
contract.

That contract is now valid. EXP-0038 uses closed UTC Daily bars and confirmed
strict swings for trend alignment, a causal 1m reference price at confirmation
availability, structural thesis invalidation, unselected 2R/3R target arms, and
terminal `MISSED`/`EXPIRED` states. The reference price is not a fill claim and
the opposite Asia boundary is a descriptive room label rather than a hard gate.
The ten-symbol blind trade-plan feasibility annotation is complete and valid.
It reduced 2,643 base opportunities to 721 Daily-aligned opportunities and 142
distinct opportunities with at least one structurally valid plan. Development
contributed 83 and held-out contributed 59 without outcome access. The report
records 131 distinct confirmation timestamps, a 24.93-hour median interarrival,
and a 434.57-hour maximum system drought. The 360 valid route/location variants
remain overlapping research arms, not 360 independent trades. Outcome replay,
route selection, risk sizing, forward activation, and production remain closed.

Immediately after that blind feasibility checkpoint, complete the
roadmap-wide audit defined in `RISK_REGISTER.md` before outcome-driven EXP-0038
work advances. The audit covers completed and planned stages and records data,
causality, statistical, regime, portfolio, execution, operational, governance,
and human-intervention failure modes with explicit evidence-to-close. It is a
review gate, not permission to retune definitions from outcomes or alter the
running HTF shadow strategy.

That initial roadmap-wide audit is now complete in
`ROADMAP_RISK_AUDIT.md`. It does not authorize outcomes: RA-01 end-to-end
causality, RA-02 anomaly/data quality, RA-03 experiment-family/interaction
freeze, and RA-04 executable OOS protocol remain mandatory before any EXP-0038
performance field is opened. Paper/live-only controls remain attached to their
later readiness gates and do not silently become strategy filters.

RA-01 is now valid. On BTC 1m data, 120/240/330-day prefix runs exactly matched
the corresponding completed opportunities produced with the full future suffix:
zero mismatches across 481 cutoff comparisons, with every registered route and
Daily state exercised. RA-02 is also valid: all 5,256,000 frozen minute rows
passed hard integrity checks without deletion or rewriting. The audit retained
83 extreme close jumps, 214 extreme intrabar ranges, 5 open discontinuities,
73 stale-OHLC runs, and 1 zero-volume bar as suspect labels; 19 extreme
timestamps were isolated to one cohort symbol. These are corroboration flags,
not automatic bad-tick deletions or strategy filters. RA-03 is now frozen too:
the opportunity—not each overlapping plan variant—is the analysis unit; five
route arms crossed with 2R/3R create ten confirmatory cells, with deterministic
deduplication, Holm family control, weekly dependence clusters, and a seven-day
chronological embargo. RA-04 is now frozen as well: chronological boundaries,
funding and 1x/2x/3x costs, pessimistic intraminute ordering, anomaly
quarantine, weekly-cluster uncertainty, and accept/reject/inconclusive gates
are explicit. Outcomes remain unopened. The next task is to version the
required historical funding data and implement the one preregistered OOS replay.

That final dependency is now prepared without outcome access. The ten-symbol
Binance USD-M funding cohort contains 10,950 timestamped, hash-pinned rows with
valid boundary/internal coverage and no duplicates, ordering errors, nonfinite
rates, or non-positive mark prices. The write-once replay implementation is
synthetically tested and freezes effective-N, weekly bootstrap, funding-sign,
slippage/commission, barrier, anomaly-quarantine, and conditional held-out
access details. It must be committed and pushed as the pre-outcome checkpoint
before the real replay is executed.

The pre-outcome package was sealed and pushed at commit `4be07d4`, after which
the immutable replay was executed exactly once. Its validated terminal decision
is `INCONCLUSIVE`: zero of ten development-OOS cells passed all gates. Cell
counts ranged from 6 to 19 versus the frozen minimum of 30, and all cells also
showed negative 2x-cost mean/lower-bound expectancy and profit factor below one.
No candidate was locked, held-out outcomes were never opened, and no forward,
baseline, sizing, production, or live authority changed. EXP-0038 is closed
without promotion. A revised London/Asia thesis requires a newly registered
hypothesis and genuinely untouched future evidence; post-outcome threshold or
route repair is prohibited.

EXP-0039 then performed the bounded aggregate post-mortem without rerunning
EXP-0038, opening held-out outcomes, or reading raw paths. Every tested cell was
below the sample and effective-N gates, but weakness was not merely a sample or
3x-cost artifact: all ten cells were already negative at base 1x costs, all
were stop-dominated, neither fixed target rescued a route, and the controlled
union increased frequency without improving on the best standalone route. The
least-negative observation was `CHOCH_5M|3R` at -0.1659 R under 1x costs and
-0.3237 R under 2x costs. No revised challenger was nominated. The next
strategy task returns to MI-01 mechanism identity: define a materially different
ICT thesis before registering any new outcome-bearing experiment.

EXP-0040 completes that MI-01 charter without opening data outcomes. It
nominates `HTF_BREAKOUT_RETEST_CONTINUATION`: Daily-aligned 4H acceptance beyond
confirmed external liquidity, followed by the first causal 1H imbalance retest
and the existing closed-H1-rejection entry control. This is mutually exclusive
with the incumbent's close-back-through sweep/reclaim identity and independent
of London/Asia session ranges. A known external-liquidity destination and
material net target room are mandatory identity facts, protecting against
friction-dominated "sinek isirigi" trades. Its causal semantics and seven-symbol
outcome-blind feasibility pass are now valid: 6,336 4H structure breaks narrowed
to 277 cost-approved plans and 31 closed-H1 confirmations, with a 34-hour median
interarrival and 532-hour maximum drought. Three real BTC prefixes preserved all
83 eligible terminal facts. These are candidate-supply and causality facts, not
edge evidence. The cost-aware chronological OOS protocol is now sealed, but its
count-only preflight found only 3 eligible development-OOS confirmations versus
30 required and 5 held-out confirmations versus 20 required. Outcomes therefore
remain closed and thresholds remain unchanged. The next gate is an outcome-blind
expansion over the existing hash-pinned 100-symbol historical cohort, with a
partition frozen before annotation. No engine or runtime implementation is
authorized.

The frozen 80/20 expansion has now passed that count-only gate: development OOS
contains 68 confirmations across 45 symbols and held-out contains 144 across all
20 symbols, with low single-symbol concentration. Full blind annotation produced
4,203 plans and 622 confirmations at 1,248 distinct timestamps; median system
interarrival is 8 hours and maximum drought is 100 hours. Outcomes remain
unopened. Protocol v2 preserves the original 30/20, cost, execution, and
uncertainty gates and is blocked on a hash-pinned 100-symbol funding cohort.
That funding cohort is now valid: 116,928 timestamped records across all 100
symbols satisfy the registered coverage and integrity rules. The write-once
replay implementation is also sealed before outcome access. Synthetic tests
cover next-contiguous-open entry, missed gaps, stop-first/adverse-gap exits,
complete 720-hour paths, funding sign/window, 1x/2x/3x costs, deterministic
UTC-week clustering, effective N, and a development-first held-out file lock.
The pre-outcome package was committed at `d809e77` and the immutable replay ran
exactly once. It returned `INCONCLUSIVE`: all 68 development confirmations were
executed, but mean net R was -0.1498/-0.2305/-0.3112 at 1x/2x/3x, the 2x lower
bound was -0.6435R, profit factor was 0.7433, max drawdown was 19.98R, and 53
exits were stops. Development failed the frozen gates, so held-out files were
never loaded. EXP-0041 then completed the bounded aggregate-only post-mortem.
The 68 trades, effective N 61.98, 45-symbol breadth, and 5.88% maximum
concentration passed sample-quality gates, so insufficient N is not the primary
explanation. Weakness was present at 1x costs and worsened by an equal 0.0807R
at each stress step; stop share was 77.94%, profit factor remained below one,
and drawdown failed. These are symptoms, not proof that a wider stop, earlier
entry, subgroup, or regime filter would work. EXP-0040 is closed without rescue
and held-out stays sealed. The next gate is a materially new outcome-blind
mechanism charter with an explicit novelty matrix, causal timeline,
falsification rule, supply target, and architectural pre-mortem.

EXP-0042 now freezes that next question as `D1_FVG_REBALANCE_CONTINUATION`.
Unlike the incumbent, it does not begin with a 4H sweep/reclaim; unlike
EXP-0038, it has no session-raid identity; unlike EXP-0040, it does not require
acceptance beyond an external breakout. It begins with the first mitigation of
a fresh Daily FVG belonging to a still-valid Daily structure leg and requires
closed 4H re-displacement. The charter limits the family to one primary
candidate, registers two falsification-only controls, preserves 30/20 supply
gates, tags all prior-playbook overlaps, and records causal, data, execution,
statistical, portfolio/complexity, and operational failure modes. Next is
causal semantics plus prefix/timestamp-boundary tests; outcomes remain closed.
That semantics gate is now complete. The contract binds each gap to the unique
latest same-direction Daily break known at creation, admits only the first
partial post-creation 4H touch, requires a 4H directional close through a swing
known before the confirmation bar opened, expires after an inclusive 24-hour
window, and uses the next contiguous H1 open. Full mitigation, missing bars,
Daily invalidation, unavailable destinations, and missed opens remain explicit
non-trades. Boundary and future-suffix tests pass. Next is the 100-symbol
outcome-blind feasibility, overlap, drought, and concentration audit; no return
outcomes or runtime behavior may be opened or changed.

The 100-symbol blind audit now passes its frozen supply gates. It records 43
development-window confirmations across 34 symbols and 93 held-out-window
confirmations across all 20 reserved symbols; maximum single-symbol shares are
6.98% and 8.60%. Six real prefix comparisons match exactly, all source H1
streams are contiguous, median interarrival is 44 hours, and maximum drought is
488 hours. Of 6,339 partial first touches, only 439 reached closed 4H
re-displacement and 393 retained a next-H1 executable reference. This attrition
is a mechanism diagnostic, not permission to loosen rules. Overlap tags found
48 incumbent same-bar events and seven EXP-0040 events without changing
eligibility; EXP-0038 event-level coverage is unavailable and explicitly not
assumed zero. Next is the preregistered null/control and cost-aware
chronological OOS protocol. PnL and held-out outcomes remain closed.

The EXP-0042 OOS protocol is now frozen pre-outcome. It preserves the 80/20
symbol split and existing time windows, uses conservative next-H1 execution,
the inherited 1.5 live-RR veto, stop-first ambiguity, adverse stop gaps, a
720-hour contiguous path, timestamped funding, and 1x/2x/3x costs. The primary
gate is the one-sided 95% UTC-week cluster-bootstrap lower bound of mean net R
at 2x cost, accompanied by effective N, profit factor, drawdown,
concentration, and 3x survival. Stale-second-touch and causally earlier matched
no-FVG events are falsification-only controls; they cannot replace or promote
over the single primary candidate. Development must pass every gate before any
held-out price or funding file is loaded. Next is a hash-sealed replay
implementation with synthetic behavior tests; real outcomes remain forbidden.

That implementation was hash-sealed without real outcome access. The
identity-specific planner exactly reproduces all 393 blind primary plans across
100 symbols, while shared and already-tested execution/funding/statistical
primitives are reused by hash rather than duplicated. Synthetic coverage locks
next-open and 1.5-RR veto behavior, stop-first/adverse-gap exits, target fills,
720-hour contiguity, funding windows/signs, 1x/2x/3x costs, weekly clustering,
effective N, both controls, adequate-negative rejection, insufficient-N
inconclusiveness, write-once output, and development-first held-out access. An
immutable-result validator was sealed in advance. After explicit user approval,
the one permitted write-once replay completed and independently validated. Its
development decision is `INCONCLUSIVE`: 41 of 43 plans failed the inherited
1.5 live-RR execution gate, leaving only two executed observations across two
symbols (effective N 2.0), both stops. That is far below the registered 30
executions, effective N 20, and four-symbol minimums, so it is neither evidence
for promotion nor an adequate-sample rejection. Held-out outcomes remained
mechanically closed. No baseline, shadow, production, or live-order authority
changed. Next is a bounded development-only execution-geometry diagnostic;
threshold tuning, stop/target rescue, replay, and held-out access are forbidden.

EXP-0043 freezes that bounded diagnostic before detailed geometry access. It
reconciles exactly 43 EXP-0042 development plans into the already immutable 41
RR vetoes and two execution passes, then decomposes only causal entry geometry:
raw and post-slippage RR, structural risk distance, destination room, and the
directional confirmation-close/next-H1-open gap. It cannot read exits, funding,
PnL, MFE, MAE, or any held-out price/funding file. Its four exclusive classes
are diagnostic labels, not alternative strategies. The contract, runner,
validator, tests, source data, parent protocol/result, and trial ledger are
hash-pinned; all 505 tests pass. Next is commit/push followed by one write-once
development-only diagnostic run.

That EXP-0043 run is complete and immutable. All 43 plans reconcile: 41 were
below 1.5R before slippage and only two passed. No veto was caused by slippage.
Raw RR median/p90 were 0.1918/0.5856; 38 of 43 plans were below 0.5R. Median
structural risk was 838.14 bps versus only 137.02 bps of causal destination
room. The confirmation-close/next-H1-open median gap was zero and modeled
slippage eroded only 0.0030R at the median. The bottleneck is therefore frozen
stop-to-destination geometry, not entry-gap latency or friction. Held-out,
funding, exit, PnL, MFE, and MAE remained unopened. EXP-0042 is not rescued.
Next is a materially new outcome-blind mechanism charter whose count-only
feasibility also preregisters executable payoff-geometry supply.

EXP-0044 now freezes that new question as
`D1_EXTERNAL_LIQUIDITY_REVERSAL`. The identity begins with the first causal raid
and closed-4H reclaim of a previously confirmed Daily external swing against
the latest confirmed Daily structure direction. It then requires closed 4H
reversal displacement/structure and one frozen H1 FVG-retrace/rejection entry
control. Invalidation remains beyond the raid extreme and the target is the
nearest opposing Daily external swing already known at entry creation. It is
separated from the incumbent, London/Asia reversal, breakout acceptance, and
Daily-FVG continuation families; overlaps are tags and possible falsifiers.
Unlike earlier feasibility gates, outcomes cannot open unless the blind
100-symbol funnel contains at least 30 development and 20 held-out plans that
still have 1.5R after frozen adverse slippage, with breadth, concentration, and
drought checks. Exact causal event ordering, expiry, duplicate suppression,
missing-data behavior, and prefix invariance are now frozen and covered by
synthetic boundary tests. The next gate is deterministic outcome-blind
annotation of the existing hash-pinned 100-symbol cohort, measuring the frozen
30-development/20-held-out post-slippage plan supply, symbol breadth,
concentration, drought, and prior-playbook overlap. No price outcome or runtime
authority has been opened. That sealed annotation is now complete and blocked:
only five development and one held-out post-slippage 1.5R plans survived,
versus 30/20 required. Median structural risk was 775.46 bps against 423.41 bps
median destination room; the six eligible plans had a 2,231-hour maximum
drought. All prefix, continuity, hash, and reconciliation checks passed. No
outcome protocol may be written and EXP-0044 cannot be repaired on this cohort.
EXP-0044 is therefore closed without rescue.

EXP-0045 now freezes the next materially different outcome-blind identity as
`D1_DEALING_RANGE_VALUE_REPRICING_CONTINUATION`. It follows the latest
confirmed Daily direction, forms a causal Daily dealing range from confirmed
extrema, and requires an internal closed-4H displacement that remains inside
that external range. The earliest impulse-owned directional 4H FVG must lie in
the correct Daily value half; only its first partial repricing may reach one
closed-H1 rejection entry route. Full mitigation invalidates the location
thesis, so the structural stop is the owned FVG distal edge and the target is
the nearest same-direction Daily external swing already known at entry. This
is one symmetric long/short candidate, not a raid, breakout-acceptance,
Daily-FVG, session, or EXP-0044 rescue variant. Blind feasibility again requires
at least 30 development and 20 held-out plans retaining 1.5R after frozen
adverse slippage, with breadth, concentration, and drought gates. The next
gate is to freeze exact causal semantics and prefix-invariance tests before any
cohort annotation. Outcomes, runtime changes, and production promotion remain
closed.

Those causal semantics are now frozen and hash-bound. Directional Daily range
endpoints must be uniquely confirmed before the 4H impulse opens; their frozen
midpoint cannot repaint. The impulse breaks only a pre-open internal 4H swing
and closes strictly inside the range. Its directional FVG becomes available at
the following 4H source-bar close and must lie wholly in discount for longs or
premium for shorts. Only the first partial H1 repricing in the unchanged range
lifecycle can reject; full mitigation, a non-rejecting first touch, direction
change, an at/outside-range 4H close, missing H1 data, or the reused inclusive
24-hour expiry terminates the thesis. Tests cover timestamp boundaries,
long/short symmetry, distal-stop/causal-target geometry, adverse-slippage RR,
deduplication, and future-suffix invariance. No cohort data or outcome was
opened. The next gate is to freeze the write-once 100-symbol blind protocol.

That protocol is now frozen before annotation. It preserves the hash-pinned
EXP-0022C cohort, registration-rank 80/20 split, unchanged count windows,
30-development/20-held-out post-slippage 1.5R gates, breadth/concentration
limits, and outcome prohibition. Every funnel stage uses the same causal 4H
impulse/FVG lifecycle unit and must reconcile monotonically to a unique
terminal reason. Geometry, drought, timestamp clustering, wrong-half and
equilibrium-span controls, missing data, prior-playbook overlap, dataset hashes,
and six real prefix comparisons are mandatory. The fuzzy stale-second-
repricing control is deferred rather than defined after counts. The next gate
is the single write-once 100-symbol annotation; no exit or return may be read.

That annotation is now complete, reconciled, and
`BLIND_FEASIBILITY_BLOCKED`. Its monotone funnel is 26,855 internal 4H
displacements, 8,870 owned directional 4H FVGs, 1,534 correctly value-located
FVGs, 1,188 first repricings, 167 H1-confirmed structurally valid plans, and 62
post-slippage 1.5R plans. The fixed windows contain only six development plans
versus 30 required and ten held-out versus 20. Breadth, concentration,
continuity, unique-key, lifecycle reconciliation, and all six prefix gates pass.
Median raw/live RR is 0.9556/0.9367, median risk/room is 211.18/196.71 bps,
and maximum eligible-plan drought is 1,142 hours. No outcome was read. EXP-0045
is closed to range, value, entry, stop, target, expiry, subgroup, or count-window
repair on this cohort. The next strategy gate is a bounded research-budget
review, not automatic nomination of another near-duplicate mechanism.

That bounded review is now complete. EXP-0040, EXP-0042, EXP-0044, and
EXP-0045 failed through distinct combinations of negative realized edge,
payoff-geometry attrition, opportunity-supply collapse, and excessive drought;
their causal and data-integrity controls generally passed. The accumulated
evidence does not justify another autonomous HTF nomination or a rescue grid.
Autonomous nomination is paused. The next research cycle reserves exactly one
primary slot for a user-nominated, materially distinct ICT strategy, with one
frozen configuration and at most two falsification controls. It receives an
experiment identifier only after no-data intake clears novelty, causality,
structural invalidation, causal destination, expected payoff, frequency, and
complexity preflight.

There are eight conditional gates before any limited-live review: strategy
intake/charter, causal semantics/prefix tests, 100-symbol blind supply/payoff
preflight, cost-aware chronological OOS, isolated forward shadow, 30 genuine
forward confirmations and operational quality, 50 closed forward trades with
1x/2x/3x cost stress, and demo-venue reconciliation plus explicit user live
approval. A failure at an earlier gate closes the proposal, so these are not
eight guaranteed implementation projects. The active baseline and existing
shadow collector remain unchanged throughout.

The reserved user slot is now occupied by the Scalper Tolga/Visivero-inspired
`DERIVATIVE_SQUEEZE_VOLUME_CONTINUATION` submission. Source reconstruction
found a materially distinct leverage-crowding/participation question but also
found that the submission mixes squeeze continuation with post-squeeze
exhaustion reversal. They cannot be tested as a union. The recommended primary
identity is `ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL`, matching the public
CVC/ARB descriptions that wait for OI/divergence and price reversal evidence
rather than trading an extreme funding sign immediately. This is a conditional
intake pass, not EXP-0046 registration. The next gate freezes exactly one branch
and audits reproducible point-in-time funding, basis, OI, spot/perp notional,
taker flow, ratio, listing, and trading-rule data. Visivero may later be a
comparison source but cannot be a canonical dependency without public,
testable field and timestamp semantics. The active HTF shadow is unchanged.

That single branch is now frozen for data collection and causal tests. Funding
uses the current per-hour rate against 90 settled, interval-normalized baseline
observations and enters only the 5%/95% tails. Producing those 90 values requires
91 raw settlements; empirical nearest-rank thresholds are frozen at ranks 5
and 86. Contract OI must have a positive
one-hour log change at or above its past-only 30-day 75th percentile. Its 8,640
comparison changes require 8,653 consecutive 5m source observations once the
one-hour lag and current endpoint are included. The first
5m wick raid/reclaim of a preconfirmed 4H swing owns the event; at least one
raid-to-MSS bar must exceed the prior seven-day 90th percentile of perpetual
quote volume. A close-confirmed 5m MSS within six bars and the first causal 5m
FVG partial-retrace/rejection lead to the next contiguous 5m-open reference.
Stop is one tick beyond the raid extreme and target is the nearest already-
known 1H, then 4H, swing in the trade direction; 12 bps reference round-trip
friction plus funding must leave 1.5R. One funding episode can produce one plan.
No outcome or experiment ID was opened.

The accompanying data audit blocks historical full-cohort replay. Binance
returned old funding/5m candles but rejected 5m OI beyond approximately 30 days;
the repository has 100-symbol 1H data and ten-symbol 1m data, not continuous
100-symbol 5m OI. Bybit returned older OI/funding but matches only 92 current
cohort symbols and cannot be silently joined to Binance facts. Current Binance
metadata matches 99/100 because `STGUSDT` is no longer a trading perpetual.
Visivero remains non-reproducible from public material. The next gate is a
separate observation-only derivatives sidecar with no strategy or order
authority; EXP-0046 remains unassigned until sufficient data and causal tests
exist.

The V1 sidecar contract and implementation now pass their first clean live
smoke. They use a separate SQLite database and lock, hash-pinned 100-symbol
membership, append-only immutable facts, compressed content-addressed raw
payloads, per-request provenance, one weighted budget, attributable gaps,
atomic health, and verified backups. The accepted smoke produced coherent
99-symbol kline/OI panels, coverage for all 99 eligible symbols across the
required families, 297 funding facts, zero unresolved gaps, and explicit
`STGUSDT` ineligibility. It made no strategy or order decision. Next is an
independent persistent supervisor/scheduled-task gate plus natural-boundary and
restart recovery proof; only then may the 30-day/91-raw-settlement warm-up clock be
treated as operational evidence.

The first causal-test increment is now implemented outside every runtime path.
It normalizes each funding fact by its adjacent observed settlement interval,
normalizes the current indicative rate from the latest settlement to the next
scheduled settlement, freezes empirical nearest-rank percentiles, returns
explicit unavailability reason codes, and ignores unavailable/future suffixes.
Synthetic variable-interval, tie, 91-to-90 warm-up, and prefix-invariance tests
pass. This is feature evidence only: no price outcome, episode annotation,
EXP-0046 registration, strategy decision, or order authority was opened.

The second outcome-free causal increment now implements contract-OI buildup as
a pure feature. It uses exactly 8,640 past-only one-hour log changes, empirical
nearest-rank 75%, 8,653 fully continuous 5m contract-OI observations, explicit
unavailability reasons, and ignores quote-value OI and future suffixes. The
readiness threshold was corrected before annotation from 8,640 panels to 8,653.
It remains disconnected from strategy/runtime and opens no outcome, EXP-0046,
or order authority.

The third outcome-free causal increment implements the perpetual quote-volume
participation measurement as a pure feature. A closed candidate bar is compared
with 2,016 strictly earlier, contiguous, available 5m bars; it is deliberately
excluded from its own empirical nearest-rank 90% baseline, so 2,017 raw bars
are required. Boundary ties qualify, while missing/late facts fail closed and
future suffixes or unrelated OHLC/taker fields cannot change the observation.
Raid-through-MSS aggregation remains a later price-chain task. No outcome,
runtime decision, EXP-0046, or order authority was opened.

The fourth outcome-free causal increment reuses the existing strict 2-left/
2-right `SwingDetector` for 4H targets and adds deterministic cross-timeframe
raid ownership. Only 4H swings confirmed by episode start and directionally
beyond the reference price are selectable; nearest-distance ties resolve by
latest confirmation/event/index. Every 5m bar through the declared boundary
must be available and contiguous. The first strict trade-through owns the sole
attempt: reclaim on that close confirms the raid, while a close beyond the
level terminates it and cannot be rescued by a later reclaim. Long/short
symmetry, missing/late data, confirmation boundaries, and future suffixes are
tested. No runtime, outcome, EXP-0046, or order authority was opened.

The fifth outcome-free causal increment implements the closed-5m post-raid MSS
primitive. For every one of the next six bars it selects the latest matching
internal swing already confirmed at that candidate bar's open: swing-low for a
bearish reversal after an upside squeeze, swing-high for the symmetric bullish
case. Only a strict close through the anchor qualifies; wick penetration or an
equal close does not. The raid bar is excluded from the six-bar count, complete
continuity is mandatory, and no-break/no-anchor deadline states are separately
terminal. Anchor timing, latest-anchor behavior, symmetry, exact expiry,
missing/late data, and future suffixes pass. It is not wired to runtime and
opens no outcome, EXP-0046, entry, or order authority.

The sixth outcome-free causal increment implements earliest directional FVG
ownership over the inclusive raid-through-MSS window. It reuses the shared
three-candle `FVGDetector`, so availability remains the third source-bar close.
Only reversal-direction gaps whose complete source triples lie inside the
contiguous window are candidates; the earliest owns the episode and later gaps
cannot replace it. Missing/late bars fail closed, no gap remains explicit, and
future/post-MSS suffixes or duplicate events cannot rewrite ownership.

The seventh outcome-free causal increment implements the owned FVG's first
post-availability retrace/rejection lifecycle. The first six closed 5m bars are
the complete eligibility window. A close beyond the owned raid extreme has
precedence; full mitigation then precedes partial-touch classification. A valid
rejection must close strictly back beyond the FVG proximal edge, not merely
print a directionally coloured candle. A non-rejecting first touch is terminal,
later touches cannot repair it, and missing/late bars fail closed. Entry remains
unopened; the next causal task is ownership of the next exactly contiguous 5m
open after a confirmed rejection.

The eighth outcome-free causal increment owns that next exactly contiguous 5m
open as an observation-only reference. Its event time is the confirmed
rejection bar's availability boundary; in closed-bar preflight its evidence is
not considered available until the exact next bar closes. Missing or late exact
bars are terminal data unavailability and later bars cannot substitute. Only
the open price enters the reference: the same bar's high/low/close/volume and
future suffix are excluded, preventing path outcomes from leaking into entry
ownership. This is not a live-fill claim or runtime wiring. Next is the
structural stop/tick-rounding primitive; target and payoff remain unopened.

The ninth outcome-free causal increment implements that structural stop. It
uses the latest instrument snapshot available by reference-entry event time;
that fact must be eligible, `TRADING`, and chronologically valid. Decimal-only
arithmetic floors the bullish owned raid low to the venue grid then subtracts
one tick; bearish stops ceil raid high then
add one tick. Missing/invalid metadata and non-positive price/distance fail
closed, while future metadata cannot rewrite the result. ATR and universal-bps
stops remain forbidden. This is observation-only; next is causal target
ownership, with payoff and outcomes still closed.

The tenth outcome-free causal increment implements target ownership. It selects
the nearest directionally valid external 1H swing already confirmed by entry
event time; only an empty valid 1H pool permits the 4H fallback. This is strict
timeframe priority rather than global distance. Target price must lie strictly
beyond entry, equal-distance ties resolve by latest confirmation/event/index,
and future or late-confirmed swings cannot rewrite the result. No valid level is
explicit `NO_CAUSAL_DESTINATION`. Next is Decimal gross/net payoff geometry and
the frozen 1x room veto; path outcomes remain closed.

The eleventh outcome-free causal increment implements Decimal payoff geometry
and the frozen 1x room veto. Raw structural risk and causal-target reward produce
gross R. Each 2 bps adverse-slippage leg is applied to its own entry/target
price and each 4 bps fee to that adverse execution notional; 12 bps remains the
flat-price round-trip reference rather than an entry-notional shortcut. Net
target-path reward is divided by raw structural risk and must be at least 1.5R,
inclusive. Invalid geometry and insufficient room remain attributable. No
holding path or funding is read. Next is deterministic 2x/3x cost stress over
the same frozen geometry; outcomes remain closed.

The twelfth outcome-free causal increment implements deterministic 1x/2x/3x
cost stress over the identical causal geometry. Both fee and adverse-slippage
legs scale by the registered multiplier; the 1x point must reconcile exactly
with the eligibility calculation. Total cost is monotonic non-decreasing and
net R monotonic non-increasing. Each arm reports 1.5R survival, but 2x/3x never
rewrite the frozen 1x eligibility status. Funding and holding paths remain
unread. Next is one-episode/one-plan lifecycle assembly, terminal precedence,
and deduplication before any annotation or outcome access.

The thirteenth outcome-free causal increment assembles the complete primitive
chain into one immutable symbol/funding-episode record. Episode creation now
requires an explicit prior `CENTRAL` state; complete central settlements reset
only at fact availability. The earliest causal terminal event wins and frozen
precedence resolves equal-time conflicts, so later expiry cannot rewrite an
earlier decision. Unreclaimed first raids and failed raid-to-MSS participation
have explicit terminal reasons. Exact terminal-record redelivery collapses,
conflicting facts
under one episode key fail closed, and one episode emits at most one reference
plan. Synthetic complete-chain, terminal, expiry, broken-chain, deduplication,
and future-suffix tests pass without cohort annotation or outcomes. Next is the
pure funding episode transition/reset state machine that produces canonical
episode starts for this assembler; runtime and EXP-0046 remain closed.

The fourteenth outcome-free causal increment implements that funding episode
transition/reset state machine. Funding-tail facts now retain separate 5m event
and availability times. Only a contiguous ready `CENTRAL -> TAIL` transition
creates a canonical episode; persistent-tail repeats, gaps, late/reordered
facts, and future suffixes cannot create another. Expiry and lifecycle terminal
facts disarm the symbol. Indicative central observations alone cannot rearm it:
one complete central settlement must become available strictly after
terminality, while expiry wins a same-time reset. Exact redelivery collapses,
conflicts fail closed, input ordering is deterministic, and the canonical start
is now the lifecycle assembler's only start contract. Next is to freeze the
outcome-blind 100-symbol annotation/preflight contract and synthetic runner
seal without executing it against the incomplete real warm-up cohort.

The independent scheduled supervisor is now installed and running. Singleton
enforcement, two natural 5m cycles, exact-process controlled restart, schema-v2
fact migration, post-restart 99/99 panels, zero gaps, and restore-ready backup
all pass. Restart testing also found and fixed a funding redelivery identity
bug without rewriting first-receipt provenance. This begins provisional warm-
up collection. The next operational gate is the first genuine 24-hour
attestation covering heartbeat continuity, panel continuity, gap/recovery
history, disk growth, and the next daily verified backup. It cannot be closed
early by a synthetic clock.

That gate now has a frozen, read-only evaluator. The derivatives checkpoint is
included in the unified forward bundle and measures the contiguous post-V2
epoch from `2026-09-26T14:00:00Z`. Its first integrated reading was healthy at
11/288 required 5m panels, with a corrected 3/91 minimum raw funding
observations. Continue
natural collection; do not backfill this 24-hour operational attestation or
promote the candidate from warm-up counts.

During this natural wait, supervisor classification was hardened without
touching strategy logic: fresh-but-damaged collection state is now reported as
`DEGRADED` with attributable reasons, while only genuine liveness/authority
failure is restart-eligible. This prevents silent data-quality failure and
avoids restart loops that cannot repair historical gaps.

The same deployment revealed a skipped-boundary scheduler defect. Bounded
catch-up now records and recovers older exact kline/OI targets as `RECOVERED`,
while the newest target is reserved for LIVE collection. After a real multi-
hour sleep exposed the original one-hour horizon, the scan was extended oldest-
first from the frozen forward epoch up to a hard 30-day bound, while retaining
the one-target-per-cycle rate limit. It cannot fetch or invent pre-epoch
observations. The
checkpoint separately reports total completeness, recovered panels, and the
contiguous LIVE suffix. Consequently the genuine 24-hour attestation restarts
after the last recovered panel rather than counting repaired history as live
uptime. This is an evidence reset, not lost research data.

The readiness evaluator is now invoked automatically every 15 minutes by the
already-isolated derivatives supervisor. Its bounded result is durable in the
same append-only event journal, while failures are recorded rather than used as
automatic restart or promotion authority. This closes the manual-only
monitoring gap without adding another scheduled task.

The sealed metadata-only launch dry run now follows each successful periodic
readiness checkpoint in that same supervisor. It atomically replaces only the
ignored latest status report, remembers the prior state across supervisor
restarts, and journals only launch-status transitions or evaluation failures.
Its result cannot affect worker restart decisions, strategy state, annotation,
the write-once result, or orders. The automation code is hash-pinned and fails
closed; OI, volume, funding, and genuine 24-hour LIVE warm-up remain natural
evidence gates rather than parameters to relax.

The deployed first loop refreshed the launch report after its readiness
checkpoint while retaining `BLOCKED` solely on natural warm-up. It restored the
prior persisted status across the controlled supervisor restart, so no duplicate
transition event was emitted; worker health and order authority were unchanged.

The unified read-only forward checkpoint now also surfaces that persisted
launch status, its freshness and blocker codes, planned input identity, and
explicitly closed authority fields. It does not re-run the evaluator. A fresh
`BLOCKED` result is displayed as collection evidence and does not become an
edge gate; only missing, stale, malformed, or authority-unsafe observability
requests operational attention.

The Forward Shadow API and dashboard now reuse the same compact read-only
sealed-launch projection. The page shows report freshness, current status,
planned cutoff, blocker codes, and closed annotation/order authority without
invoking launch evaluation or coupling display state to strategy, restart, or
execution behavior.

The dashboard also projects the latest supervisor-produced derivatives
readiness checkpoint without rebuilding it on HTTP requests. Genuine 24-hour
LIVE continuity, 30-day OI, volume baseline, funding, complete/missing panels,
gaps, database, worker/supervisor, backup, freshness, and closed authority are
visible together. `RECOVERED` history remains excluded from LIVE duration.

The roadmap-wide risk inventory is now reconciled in
`RISK_CONTROL_TRACEABILITY.md`. Every one of the 22 registered concerns has an
explicit present control, residual limitation, and owner gate: 6 are
implemented/monitored, 4 are partially active, 12 are intentionally deferred,
and none are unowned. Deferred execution, capital, regime, and external-risk
controls remain blocked from production until their named evidence gates.

Extended-soak operations telemetry now augments both existing supervisors with
observation-only process RSS/handle sampling and availability-based stream-age
facts. The derivatives REST adapter also exposes cumulative attempts,
successes, 418/429 responses, network retries, terminal failures, weighted-
budget waits, and a coarse HTTP-Date clock-offset sample. These facts are
visible through the read-only checkpoints but cannot alter restart or trading
decisions. The local heartbeat explicitly reports that no off-host dead-man
observer exists; host-wide outage coverage therefore remains an open operations
gate rather than a false healthy claim.

A versioned read-only soak-trend checkpoint now evaluates the append-only
samples without waiting passively or inventing elapsed history. It requires 24
real hours, five samples per collector, bounded attestation gaps, three same-
process deltas, and a process/session transition. It distinguishes process
resets from counter regressions and checks daily RSS/handle growth, clock drift,
and request-error increments. `COLLECTING` is informational; only real
`WARNING` evidence requests operational attention, and neither state can alter
strategy, restart, or order authority.

The next outcome-free operations checkpoint freezes a provider-neutral off-host
dead-man contract without provisioning infrastructure. Its exact-field signed
payload excludes trading/private data, the independent receiver rejects stale,
future, tampered, or replayed delivery, silence incidents deduplicate, and
recovery requires two healthy deliveries plus explicit acknowledgment. The
endpoint and secret remain absent and runtime truth remains `LOCAL_ONLY` until
the user approves an independent receiver and the registered failure drills
pass.

HTF public REST observability now closes its prior unknown-counter gap without
changing request behavior. The shared adapter persists atomic per-process
attempt/success, HTTP 418/429, other HTTP, network, parse, terminal-failure,
retry-policy, and rate-budget-state facts plus aged coarse HTTP-Date clock
evidence. The supervisor validates a unique inherited spawn identity, actual
worker PID, and closed authority before projection, including Windows launcher/
worker chains. No retry, throttler, restart rule, strategy decision, or order path
was introduced; the absent HTF weighted budget remains an explicit later
operations gate.

After that blind checkpoint, strategy work follows the mechanism-level queue in
`STRATEGY_MATERIAL_IMPROVEMENT_PLAN.md`: playbook separation, location hierarchy,
entry timing, structural payoff geometry, executable net edge, portfolio
contribution, regime durability, and capital scaling. Cosmetic threshold tuning
and correlated vote stacking are not roadmap items.

Exit development follows `TARGET_AND_EXIT_RESEARCH.md`. Fixed 2R/3R remain
controls while causal opposing-liquidity destinations, intervening obstacles,
net-R room, time expiry, and later partial/trailing policies are evaluated as
separate arms. No target is moved or selected using future extrema.

`THESIS_INTEGRITY_AND_ABSTENTION.md` adds a later observation-only integrity
layer: every actionable plan must preserve one causal chain from playbook
identity through execution, while `WAIT`, `NO_TRADE`, missing data, vetoes, and
missed entries remain distinct. Rejected candidates stay in shadow for
counterfactual study; repeated forward reviews require frozen sequential
evidence rules before they can influence promotion.

`OPPORTUNITY_FREQUENCY_GOVERNANCE.md` makes opportunity supply a visible
deployability constraint. The system must not converge to a one-or-two-trade-
per-year primary strategy or to duplicate trade spam. Blind reports include
stage counts, interarrival/drought, and concentration; breadth and independent
playbooks provide frequency without weakening setup identity.

The subsequent outcome-free `OPS-03` checkpoint deploys
`htf-public-request-resilience-v1` without altering strategy decisions. A
600-weight/minute HTF public-data share leaves IP-wide headroom beside the
derivatives collector; public GET retries are capped at three with bounded
jitter, 429 `Retry-After` is honored, 418 opens a fail-closed circuit, and a
deduplicated serial FIFO preserves all 100 recovery symbols. Synthetic
budget-boundary, 429, 418, network-storm, reconnect-deduplication, and visible-
overflow and adapter-level fault tests pass. Controlled deployment completed
200/200 requests, serial history repair, 100/100 warm-up, and 100-symbol
WebSocket connection without rejection, retry, wait, or terminal failure. The
first natural post-deployment H1 close then completed with 100/100 market and
strategy coverage and no missing/bad status. Public-data `OPS-03` is therefore
operationally accepted; account/order throttling stays deferred to the demo/live
execution gate.

The next parallel breadth checkpoint answers the user's request to search every
reliable altcoin without weakening evidence. Core-100 remains immutable while
`reliable-altcoin-discovery-v1` inventories every active non-stable Binance
USD-M USDT perpetual. The first census found 525 contracts, of which 137 new
symbols passed only the provisional 180-day/$5m snapshot screen; 289 remain
observe-only and one fixed core symbol (`STGUSDT`) is absent from active venue
inventory. Reliability requires longitudinal liquidity, H1 continuity, quote/
L1/depth capture, spread, and $10k slippage gates before a prospective fixed
epoch may be proposed. The provisional 236-symbol scan projects to three stream
shards and 944 nominal/2,832 conservative startup weight, so capacity and
sharding must be proven in isolation before deployment. This can accelerate
opportunity discovery, but correlated same-time signals still count as clustered
evidence and no recovered or post-hoc symbol can satisfy an existing forward
gate retroactively.

The first two-shard read-only connection smoke passed with 100/36 configured
symbols, sub-1.2-second connects, 933 total messages, and no unexpected symbol;
it is explicitly insufficient for 24-hour continuity. Daily census automation
is installed for 03:10 Europe/Istanbul and its first atomic observation-only run
completed successfully. The 14-snapshot longitudinal evaluator is now chained
to that task. It rejects duplicate UTC dates, never fabricates missing days,
keeps liquidity and execution-quality admission separate, and can only produce
a fixed-epoch review candidate. Its first real state is 1/14 days with zero
admissions. The next breadth gate is an extended isolated soak covering per-
symbol silence, 24-hour reconnect, full-process resources, storage growth, and
recovery budget.

The isolated `reliable-altcoin-shard-soak-v1` harness is now implemented and
short-smoke validated on the current hash-frozen 135-symbol/two-shard plan.
Natural 24-hour evidence is collecting; the smoke itself grants no readiness.
The post-gate architecture is explicitly named Discovery Shadow: a separate,
fixed-epoch, canary-staged, observation-only lane with churn quarantine and
timestamp-clustered independence reporting. It cannot mutate Core-100 or emit
orders/actionable alerts.

Parallel strategy scouting now records one non-duplicative future question in
`STRATEGY_SCOUTING_CROSS_MARKET_V1.md`: whether an ICT liquidity raid is broad
price discovery or a temporary perp-only dislocation. The active FR/OI
exhaustion candidate remains first. The cross-market idea is queue-only and
requires a separate 10-symbol spot/perp data-feasibility pilot before it can
receive an experiment identifier; no result, baseline, Shadow, or order state
changes.

External CVD/iceberg, basis-carry, and chasing-limit suggestions are preserved
in `EXTERNAL_IDEA_TRIAGE_CVD_BASIS_EXECUTION.md` without implementation. CVD
absorption is treated as a proxy requiring trade/book provenance, not hidden-
order proof; funding carry is a separate non-zero-risk sleeve; bounded post-
only repricing is deferred to execution ablation after positive edge and demo
reconciliation. The active sequence is unchanged.

The second census day is now present, but the longitudinal gate exposed a
missing prerequisite before day 14: no producer yet exists for the required
quote/L1/depth execution-quality artifact. The outcome-free V1 contract is now
frozen over the existing 135-symbol plan. It expects four UTC buckets per day
for 14 days, penalizes every missing bucket, separates successful depth capture
from full two-sided $10,000 fillability, and caps this new serial public-data
lane at 60 request weight/minute. Pure aggregation and admission attribution
are tested. The append-only sampler, H1 accounting, atomic aggregate, and
DST-safe 15-minute UTC dispatcher are now implemented and scheduled. A bounded
two-symbol smoke made eight successful public requests: both captured
quote/L1/depth, while one passed and one failed full two-sided $10k fillability,
demonstrating the separation on real data. The next breadth gate is the first
registered 135-symbol bucket; Core-100, strategy, alerts, and order authority
remain unchanged.

The current promotion sequence is consolidated in
`LIMITED_LIVE_CRITICAL_PATH.md` and projected on the read-only Forward
dashboard. It deliberately separates the active HTF 30/50 forward gates, the
derivative candidate's natural-data -> blind preflight -> OOS -> isolated
forward path, reliable-altcoin breadth evidence, and final demo/user-approval
controls. No completed breadth or collector-health gate substitutes for
strategy edge evidence, and no lane can grant automatic live-order authority.

Prospective lifecycle health now reconciles every open shadow plan with the
latest eligible closed-H1 strategy evaluation for its symbol. New plans may
explicitly wait for their first eligible bar; once such a bar exists, a missing
trade observation becomes `OPEN_TRADE_OBSERVATION_OVERDUE`, requests
operational attention, and remains incapable of changing strategy or order
state. This closes the silent-open-position seam without adding a timeout exit
or modifying the frozen strategy.

The reliable-altcoin isolated soak has now passed its frozen 24-hour
infrastructure gate. Its valid `LOCAL_SOAK_READY_FOR_REVIEW` transition is
recognized as healthy by the unified read-only projection, while unknown,
warning, stale, coverage-deficient, missing-bucket, failed-task, and degraded
states still fail visible. This completion does not admit a symbol or deploy
Discovery Shadow: the independent 14-day census and 56-bucket execution-quality
rotation remain collecting, and all strategy/order authority remains false.

Operational reporting now separates present health from immutable incident and
soak-acceptance history. Recovered attestation gaps and non-complete collection
runs remain attributable, but cannot permanently represent a fresh, reconciled
collector as currently failed. A current alarm still fails closed on stale or
unsafe heartbeats, stale/latest-warning soak evidence, invalid event records,
latest non-complete collection, unresolved gaps, incomplete panels, storage or
backup failure. Historical interruptions continue to reset the independent
contiguous-LIVE gate and therefore never shorten evidence collection.

Post-forward strategy evolution is now governed explicitly by
`STRATEGY_EVOLUTION_PROTOCOL.md`. A weak or failed result does not restart the
entire project: valid causal data, adapters, execution, risk, portfolio,
journal, and operations evidence is reused. Candidate-specific edge is never
transferred. Inconclusive strategies continue unchanged; execution-only and
risk-only questions take the shortest isolated evidence path; one materially
revised mechanism must re-earn blind feasibility, untouched OOS, and forward
evidence; broadly negative families are retired rather than rescued. The
revision budget is one primary material hypothesis plus at most two frozen
falsification controls, with every trial retained in the search ledger.

The protocol now has a machine-readable observation-only registry at
`configs/strategy/strategy_portfolio_registry_v1.json`. It records one
incumbent-but-unproven HTF champion, one derivative-crowding challenger still
in data warmup, and five retired research families. Fail-closed validation
prevents duplicate champions/challengers, hidden edge transfer, automatic
promotion, authority expansion, and outcome-history deletion. This adds
governance visibility only; the active research order, frozen baseline, and all
order permissions are unchanged.

External derivative-crowding suggestions are now dispositioned in
`EXTERNAL_IDEA_TRIAGE_DERIVATIVE_CROWDING_V2.md`. Fixed z-score and volume-SMA
thresholds, BTC direction, OI/price quadrants, and simultaneous clusters enter
first as causal descriptive fields, not stacked hard gates. V1's existing
funding-tail/OI-percentile/volume-percentile, structural-stop, and net-1.5R
contracts remain frozen. The 56-bucket breadth audit is not replaced by an
assumed TWAP; Binance's 30-day history limit remains covered prospectively by
the existing sidecar. Lightweight outcome-blind candidate cards may be scoped
in parallel, while only one challenger per family may consume outcome evidence.

The derivative descriptive-context contract is now frozen and synthetically
implemented in `DERIVATIVE_CROWDING_DESCRIPTIVE_CONTEXT_V1.md`. It defines a
past-only robust funding z-score, exact prior-20-bar volume ratio, exact
one-hour price/OI quadrant, causal BTC 4H/D1 context, and trailing five-minute
candidate-cluster counts. Missingness and zero baselines/dispersion remain
explicit. The module is not wired to the candidate population, strategy,
portfolio, runtime, or orders; natural OI/funding/volume/LIVE collection is
still the next evidence gate.

The larger institutional idea batch is triaged in
`INSTITUTIONAL_IDEA_TRIAGE_V3.md`. Existing funding, causality, gap,
survivorship, execution, correlation, capacity, decay, and kill-switch work is
not duplicated as new features. New microstructure questions are compressed
into one future ten-symbol feasibility family; opaque composite scores,
automatic Kelly risk increases, pre-sweep contagion entries, and ungrounded
liquidation maps are excluded from the active sequence.

The immediate parallel checkpoint is frozen in
`DERIVATIVE_DATA_MATURITY_REVIEW_V1.md`. Before any write-once annotation it
reports collection maturity, integrity, outcome-blind regime representation,
and research authority independently. Reaching a calendar date cannot satisfy
these gates. A valid but regime-narrow month may support a properly scoped
blind supply review, never a broad durability or live-readiness claim.

That maturity checkpoint now has an executable read-only projection. It
reconciles the current readiness checkpoint with the metadata-only sealed
launch dry run and reports four independent lanes. Natural launch blockers
cannot be bypassed by loosening the projection config. While collection is
incomplete, regime status remains `NOT_EVALUATED`; no candidate row or outcome
is read. The first real projection is `COLLECTION_INCOMPLETE` with integrity
and research authority safe and only the four registered natural blockers.

The candidate-independent regime-summary semantics and runner are now frozen.
They read only BTCUSDT closed 5-minute facts from the exact verified immutable
backup, require exact UTC-day continuity, use a rolling prior-14-day baseline,
and describe daily direction, 4H direction balance, realized variance, and
quote-volume participation. `BROAD/NARROW/UNAVAILABLE` remain scope labels with
no candidate, outcome, filter, sizing, or order authority. The first real run
is correctly `UNAVAILABLE` at 3/28 complete contiguous days; the parent maturity
report remains `NOT_EVALUATED` until natural collection itself is mature.

The bounded microstructure feasibility design is now frozen in
`MICROSTRUCTURE_DATA_FEASIBILITY_PILOT_V1.md` and a fail-closed versioned
config. Its immutable ten-symbol cohort is BTC, ETH, BNB, SOL, XRP, ADA, DOGE,
LINK, AVAX, and LTC on Binance Spot/USD-M. The primary panel is 48 hours of
continuous aggregate-trade, BBO, one-second top-20 depth, and perpetual mark
data; a two-symbol 100 ms diff-depth stage is capacity stress only. Candidate-
triggered capture, outcomes, strategy/runtime decisions, automatic phase
promotion, alerts, and orders are prohibited. Provenance, clock, continuity,
gap, storage, memory, queue, reconnect, and disk-stop rules are frozen before
collector code exists. The next gate is a read-only host/resource preflight
and explicit review before implementing only the two-symbol canary.

The first real host preflight is implemented and fail-closed. CPU (16 logical
cores), total RAM (16,948,453,376 bytes), and disk reservation pass: free disk
is 592,559,984,640 bytes versus 142,077,982,356 required after the 100 GiB
floor, 20 GiB pilot cap, existing 30-day growth, and 10 GiB runtime reserve.
Available RAM was only 2,312,560,640 bytes versus the frozen 4 GiB minimum, so
the terminal result is `INSUFFICIENT_HOST_CAPACITY`. Existing collectors were
fresh and authority-safe; derivative backfill was still active. No threshold
was relaxed and no source probe, collector, data capture, or runtime change was
authorized. Re-run the same preflight after unrelated memory-heavy applications
are closed; canary implementation remains blocked until it passes.
