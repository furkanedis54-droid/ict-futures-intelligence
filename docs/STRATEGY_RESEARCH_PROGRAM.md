# Strategy Research Program

Status: **candidate program; no production promotion authority**

Last updated: **2026-09-26**

## Objective

Improve robust, cost-aware expectancy without replacing the ICT identity of
the strategy, mining trade count, or changing the active forward baseline from
already-observed outcomes. This program converts the completed EXP-0023 through
EXP-0027 findings into forward-observable evidence before any challenger is
allowed.

## Evidence already available

- EXP-0024 retained the causal H1 rejection entry route; CSD, iFVG, and their
  controlled union did not pass every registered acceptance check.
- EXP-0025 nominated Daily value-location alignment and high source-FVG
  middle-body fraction only as metadata.
- EXP-0026 nominated elevated H1 rejection-candle relative volume only as
  metadata. It did not justify an absolute-volume threshold.
- EXP-0027 established two different research identities. Its 6 trend-
  continuation and 17 HTF-liquidity-reversal observations are too small and
  already observed, so their outcomes cannot authorize a gate.

## Research controls

1. Maintain an append-only trial ledger containing the hypothesis, information
   family, causal timestamp, frozen thresholds, tested variants, sample, costs,
   and result. Related variants count as trials, including rejected variants.
2. Use chronological, embargoed or purged evaluation whenever labels overlap
   in time. Random folds are forbidden. Report stability by time block, symbol,
   playbook, and core-60/extension-40 membership.
3. Keep $1k, $10k, and $50k capacity tiers separate. Evaluate net results at
   1x, 2x, and 3x registered costs; incomplete book visibility is not a fill.
4. Treat session, liquidity, and volatility state first as diagnostics, not as
   eligibility gates. Cryptocurrency liquidity and volatility have documented
   intraday periodicity, so pooled averages can conceal unstable conditions.
5. Never turn the best in-sample subgroup into a rule. A candidate must survive
   a frozen out-of-sample comparison and then genuine forward observation.
6. Once a comparable return matrix exists, report a multiple-testing-adjusted
   performance diagnostic such as Deflated Sharpe and a minimum track-record
   length. Neither measure may be computed early from incomparable variants.
7. Stress sequence risk with block resampling only after the chronological OOS
   series is frozen. Preserve dependence, costs, and trade clustering; do not
   use shuffled trades to manufacture confidence.
8. Maintain champion/challenger separation. A challenger never overwrites the
   baseline, and capital can scale only through explicit paper, minimum-live,
   and review checkpoints with a kill switch.
9. Before external-validity claims, audit survivorship and delisting exposure;
   a present-day liquid universe must not impersonate the historical tradable
   universe.

These controls respond directly to the documented risk of backtest overfitting
and repeated strategy selection described by Bailey et al. in
[The Probability of Backtest Overfitting](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253),
the time-series leakage controls discussed in the
[SMARTboost validation design](https://academic.oup.com/jfec/article/23/3/nbae028/7901240),
and the importance of explicit trading-cost modeling in
[Carrasco and Kon\u00e9](https://academic.oup.com/jfec/advance-article-abstract/doi/10.1093/jjfinec/nbad015/7176024).
Multiple-testing-adjusted performance and minimum-track-record diagnostics are
motivated by [The Deflated Sharpe Ratio](https://doi.org/10.2139/ssrn.2460551),
while the trial ledger also addresses the repeated-testing problem documented
in [Backtesting](https://www.nber.org/papers/w20592). These diagnostics quantify
uncertainty; they do not convert a weak or data-mined strategy into evidence.
The session/regime diagnostic is motivated by documented crypto-market
periodicity in
[Periodicity in Cryptocurrency Volatility and Liquidity](https://arxiv.org/abs/2109.12142).

## Ordered candidate queue

### SR-01 — observation-only strategy metadata — implemented; collecting

Persist, at the confirmation decision timestamp, the causal playbook identity,
Daily value-location label, source-FVG middle-body fraction label, and H1
relative-volume label. The contract must record provenance, availability time,
quality, policy version, and the registered cohort. It may not alter candidate
eligibility, score, risk, portfolio, execution, or notification decisions.
EXP-0033 implements this append-only contract for the fixed 100-symbol cohort.
Lifecycle facts and metadata distinguish `LIVE` from `RECOVERED`; the initial
checkpoint has zero post-registration confirmations and correctly authorizes
neither analysis nor promotion.

### SR-02 — forward stratified attribution — preregistered; collecting

Once metadata coverage is complete enough, report outcomes separately for each
playbook and one nominated label at a time. Include complement, sample size,
symbol concentration, time-block stability, costs, drawdown, and near misses.
No composite score is permitted.
EXP-0034 freezes three contrasts before forward outcomes exist: Daily
`ALIGNED` versus `MISALIGNED`, FVG-body `HIGH` versus `LOW/MODERATE`, and H1
relative-volume `ELEVATED` versus `BELOW_CONTEXT/TYPICAL`. Each contrast is
reported inside each named playbook, requires both arms to pass trade-count,
symbol-concentration, and chronological-half gates, and hides comparative
deltas until then. Readiness permits descriptive review only.

### SR-03 — one-variable challengers

Only a label with consistent incremental evidence may enter a preregistered
ablation. Prefer ranking or sizing research over a hard gate unless the feature
expresses setup identity or safety. Compare the same setup population, stop,
target, and cost assumptions.

### SR-04 — playbook-specific baselines

If sufficient forward samples confirm different behavior, evaluate trend
continuation and HTF liquidity reversal independently. Do not pool their
thresholds, expectancy, or promotion decisions.

### SR-05 — regime and session stability — preregistered; collecting

Label causal session, spread/depth, and volatility conditions to locate
fragility. Begin with observation and interaction diagnostics. A regime veto
requires separate ablation evidence and must not be inferred from a small bad
cluster.

EXP-0036 freezes this diagnostic before any post-registration closed trade. It
derives four six-hour UTC clock blocks, a 2 bps L1 spread contrast, separate
depth-route labels for the $1k/$10k/$50k tiers, and expanding versus
non-expanding 24-hour realized volatility. Volatility uses only 48 contiguous
`LIVE` hourly returns actually observed by the confirmation timestamp; later
recovery cannot relabel a trade. Playbooks and capacity tiers stay separate,
arm outcomes remain hidden behind sample-quality gates, and the experiment has
no authority to create a regime veto, challenger, score, or production change.

### SR-06 — selection-bias audit — trial accounting implemented; PBO deferred

After multiple challengers exist, quantify the full trial count and selection
risk. Use the trial ledger and a combinatorially symmetric or comparable
time-ordered robustness analysis before calling any apparent winner stable.
EXP-0035 classifies every registered experiment and preserves baselines,
failures, and inconclusive searches. The initial complete ledger records 46
observed candidate configurations, 8 observed descriptive questions, and 18
separately preregistered forward questions. These are search-exposure counts,
not independent tests. A PBO estimate remains explicitly unavailable until a
validated comparable strategy-by-time-block return matrix exists.

### SR-07 — trader-supplied intraday liquidity playbook — specification audit

EXP-0038 registers the supplied Daily-bias, London DR/IDR, Asia-liquidity,
supply/demand, wick, and 1m/5m CHoCH method as a separate ICT-aligned intraday
playbook. It is not merged into the frozen HTF baseline. Source conflicts and
the contradictory 0.5%-1% risk claims remain explicit instead of being silently
guessed. The ten-symbol minute cohort, blind funnel, quality labels, and causal
trade-plan semantics are now valid; no outcome has been opened. The ordered
protocol is source audit, data feasibility, blind
event annotation, entry-route ablation, chronological OOS replay, isolated
forward shadow, and only then risk-overlay ablation. See
[`TRADER_INTRADAY_PLAYBOOK_RESEARCH.md`](TRADER_INTRADAY_PLAYBOOK_RESEARCH.md).

### SR-08 — HTF breakout-retest continuation — outcome-blind charter

EXP-0040 nominates a materially distinct continuation question after EXP-0038
closed without a challenger. The candidate requires Daily-aligned 4H acceptance
beyond confirmed external liquidity and the first causal 1H imbalance retest;
the incumbent requires sweep/reclaim. It reuses closed H1 rejection as the
initial route control so identity and trigger are not changed together. Exact
stop precedence, location ownership, acceptance expiry, destination hierarchy,
and untouched partitions must be frozen before blind annotation. No outcome,
implementation, shadow activation, or promotion is authorized.

### SR-09 — Daily-FVG rebalance continuation — closed inconclusive

EXP-0042 tested one Daily-FVG first-rebalance continuation identity. Its single
write-once development replay was inconclusive because 41 of 43 plans failed
the frozen 1.5R execution-room gate. EXP-0043 then established without held-out
or exit access that all 41 vetoes were already below 1.5R before slippage; the
dominant defect was structural stop-to-destination compression. The family is
closed to threshold, stop, target, subgroup, or entry-route rescue.

### SR-10 — Daily external-liquidity reversal — closed at blind feasibility

EXP-0044 nominates one materially different reversal question. A previously
confirmed Daily external swing must be first raided/reclaimed on closed 4H data
against the latest confirmed Daily structure direction, followed by closed 4H
reversal structure and one frozen H1 retrace/rejection route. The stop remains
beyond the raid extreme and the target is an already-known opposing Daily
external swing. Blind feasibility required at least 30 development and 20
held-out plans that retained 1.5R after frozen adverse slippage. The sealed
replay produced only five development and one held-out eligible plan, with
compressed structural payoff geometry and a 2,231-hour maximum eligible-plan
drought. No outcome was opened; the family is closed to threshold, subgroup,
stop, target, or route rescue.

### SR-11 — Daily dealing-range value repricing — closed at blind feasibility

EXP-0045 nominates one materially different continuation question. The latest
confirmed Daily direction and a causal Daily dealing range define ordered
value; an internal closed-4H displacement must remain inside that range, own
the earliest directional 4H FVG, and place it in discount for longs or premium
for shorts. Only the first partial repricing may use one closed-H1 rejection
route. Full mitigation invalidates the location thesis, the stop remains at
the owned FVG distal edge, and the target is the nearest same-direction Daily
external swing already known at entry. The family is symmetric and excludes
external raids, external breakout acceptance, Daily FVGs, and mandatory
sessions. Blind feasibility must retain at least 30 development and 20
held-out post-slippage 1.5R plans with breadth, concentration, and drought
gates. Exact causal range pairing, ownership, boundaries, expiry, duplicate
suppression, and prefix invariance are the next gate. No outcome or runtime
authority is granted.

That semantic gate is now complete. The directional Daily range uses only
unique swing endpoints confirmed before impulse open and a midpoint that later
facts cannot rewrite. The 4H impulse breaks a pre-open internal swing while
closing strictly inside the range; its owned FVG is available only at the next
4H source-bar close and must lie wholly in the correct value half. The first
partial H1 touch is terminal: it either rejects immediately or becomes
`NO_TRADE`; full mitigation has precedence. Daily-direction change, a 4H close
at/outside the frozen range, missing H1 continuity, or the reused 24-hour
expiry also terminates the lifecycle. Distal FVG stop, causal same-direction
Daily target, post-slippage 1.5R, long/short symmetry, and future-suffix
invariance are tested. The next gate is the outcome-blind 100-symbol protocol;
no annotation has yet run and no outcome is authorized.

The 100-symbol protocol is now frozen. It reuses the hash-pinned EXP-0022C
cohort, immutable rank-based 80/20 partition, unchanged count windows, and the
30/20 post-slippage 1.5R supply gates. A single causal 4H impulse/FVG lifecycle
is the unit at every monotone funnel stage; unique keys and terminal-reason
reconciliation prevent duplicate or mixed-denominator counts. Geometry,
breadth, concentration, timestamp clustering, drought, continuity, hashes,
prefix invariance, and tag-only prior-playbook overlap are mandatory. Wrong
value half and equilibrium spanning are descriptive controls. Stale second
repricing remains deferred until separately defined, so it cannot be mined
from observed counts. The next gate is one write-once blind annotation; exits,
returns, and runtime changes remain forbidden.

The write-once replay is valid but blocked before outcomes. It produced 26,855
internal 4H displacements, 8,870 owned 4H FVGs, 1,534 correctly value-located
FVGs, 167 structurally valid H1-confirmed plans, and 62 post-slippage 1.5R
plans. Only six development plans remained in the frozen development window
versus 30 required, and ten held-out plans versus 20. Breadth, concentration,
continuity, reconciliation, and prefix invariance passed. Median raw/live RR
was 0.9556/0.9367 and maximum eligible-plan drought was 1,142 hours. No outcome
was opened. SR-11 is closed to same-population threshold or structural repair;
the next decision must review the bounded search budget and accumulated family
failures before another mechanism is registered.

### SR-12 — Bounded mechanism-search budget review — governance complete

The cross-family review of EXP-0040, EXP-0042, EXP-0044, and EXP-0045 is
complete. These families exposed different failure modes rather than a common
data-integrity defect: negative realized edge, severe structural
risk-to-destination compression, inadequate eligible supply, and long droughts.
With 60 observed candidate configurations already recorded and no open blind
candidate, further autonomous nomination would increase selection risk without
a sufficiently new hypothesis. Same-population rescue, parameter grids, and
entry unions remain forbidden.

The next cycle therefore contains one user-nominated primary candidate, one
frozen primary configuration, and at most two preregistered falsification
controls. Intake is outcome-blind and must first establish a genuinely new
market mechanism, causal event timeline, structural stop, already-known target,
plausible net payoff, viable opportunity supply, and bounded architectural
cost. Only a passing intake receives the next experiment identifier. Later
gates remain conditional and cannot alter the running baseline or grant live
authority.

### SR-13 — User derivative-crowding intake — conditional pass

The single user candidate slot is reserved by the Scalper Tolga/Visivero-
inspired submission. It is novel enough to continue because it asks whether
derivative crowding and participation identify an ICT liquidity event, rather
than renaming another Daily/4H location pattern. Public source reconstruction
also exposed two incompatible branches: squeeze continuation and post-squeeze
exhaustion reversal. The recommended primary branch is the latter; the former
is deferred and no union is authorized.

No EXP-0046 identifier has been assigned. Before registration, one branch must
freeze its causal exhaustion transition, timeframe/session, past-only funding
normalization, OI and participation definitions, structural invalidation,
causal target, expiry, and duplicate-episode policy. A data-availability audit
must prove point-in-time, reproducible history. The current system's funding-at-
confirmation snapshots are insufficient for lead/lag research, and Visivero's
public material does not expose a reproducible API or field/latency contract.
The detailed decision and broad-proposal triage are in
`DERIVATIVE_CROWDING_STRATEGY_INTAKE.md`.

The recommended exhaustion-reversal semantics are now frozen without outcomes.
The one route combines symbol-relative funding tails, contract-OI buildup,
preconfirmed 4H liquidity raid/reclaim, exceptional past-only 5m quote volume,
closed 5m MSS, and the first causal FVG retrace. It has one structural stop,
one causal target hierarchy, one episode/one-plan deduplication, fixed expiry,
and two falsification controls. Continuation, opaque vendor scores, indicators,
parameter grids, and route unions remain excluded.

The no-outcome availability audit prevents registration: Binance's long
funding/candle history is not matched by long 5m OI history, existing project
data lack continuous 100-symbol OI, and Bybit's older OI is a different venue
with only 92 current cohort matches. Therefore EXP-0046 remains unassigned.
The isolated observation-only derivatives sidecar contract and implementation
are now complete and clean-smoke validated. The accepted run retained the
fixed 100-member universe, identified 99 currently eligible Binance USD-M
perpetuals without replacement, produced coherent 99-symbol closed-kline and
exact-boundary OI panels, covered premium and settled funding, recorded zero
unresolved gaps, and verified an online backup. The first smoke exposed and
caused correction of a staggered OI-boundary defect; its facts were quarantined
and are not research-admissible. Next is isolated persistent supervision,
natural-boundary/restart proof, and gap recovery. The exact OI warm-up is 8,653
consecutive 5m observations: 8,640 prior-30-day comparison endpoints plus the
one-hour lag source and current observation. These observations and 91 raw
funding settlements per eligible symbol, yielding 90 interval-normalized
baseline observations, remain mandatory before blind
supply/payoff annotation.

Persistent collection is now active under an independent Windows scheduled
supervisor. Two natural boundaries and one controlled restart retained 99/99
kline/OI coverage with zero gaps. The restart revealed and caused correction
of semantic-versus-delivery identity for repeated funding facts; storage schema
V2 now treats delivery metadata as provenance while immutable rate/mark content
remains protected. The post-migration cycle is clean. The first real 24-hour
heartbeat/panel/backup continuity attestation is still pending, so this is
provisional warm-up evidence rather than authorization to annotate outcomes.

The provisional clock is now mechanically audited by a read-only readiness
checkpoint and surfaced inside the unified forward checkpoint bundle. The
first integrated snapshot was healthy but only 11/288 panels into the genuine
24-hour attestation and a corrected 3/91 raw-funding count at the weakest eligible
symbol. This instrumentation changes no experiment identity or strategy
decision; EXP-0046 and blind annotation remain closed.

Parallel causal primitives now cover both funding-tail and contract-OI context,
plus the quote-volume participation measurement. The latter uses a 2,016-bar
strictly prior baseline, excludes the closed candidate bar, and therefore
requires 2,017 contiguous available 5m klines. It is not yet aggregated across
a raid-to-MSS lifecycle and remains disconnected from runtime and outcomes.

The causal price chain now also reuses the existing confirmed 4H swing detector
and owns the first 5m trade-through attempt. Targets must be confirmed by
episode start and directionally beyond the reference price. The first attempt
either reclaims on its close or terminates; later bars cannot repair it.
Continuity, availability, symmetry, and future-suffix behavior are deterministic.
This remains a standalone primitive, not a registered experiment or runtime
strategy path.

The next causal price primitive is also complete: post-raid MSS checks only the
six subsequent closed 5m bars and, at each bar open, uses the latest matching
internal swing already confirmed then. Upside squeeze reversal requires a
strict close below a swing-low anchor; downside reversal is symmetric above a
swing-high anchor. Wick/equal closes do not qualify, continuity is mandatory,
and expiry versus missing-anchor terminality remains attributable. No entry or
outcome path is open.

Earliest reversal-direction 5m FVG ownership is now causal as well. It reuses
the shared detector and accepts only complete triples in the inclusive
raid-through-MSS window, available at the third source close. The earliest gap
owns the episode; later/pre-raid/post-MSS gaps cannot replace it. No eligible
gap and missing continuity are explicit outcomes.

The first post-availability retrace/rejection lifecycle is now causal too. It
observes at most six closed 5m bars, gives close-based raid invalidation and full
mitigation precedence, and permits only the first partial touch. Confirmation
requires a strict close back beyond the proximal FVG edge; candle colour alone
does not qualify. First-touch failure, expiry, missing/late data, symmetry, and
future-suffix invariance are explicit. That checkpoint opened no entry or
outcome path.

The exact next-contiguous 5m-open reference is now implemented as a separate
observation-only primitive. It binds event time to the rejection close and
audit availability to the exact next bar close, rejects missing/late exact bars
without a later substitute, and reads only the open price. Same-bar path fields
and future suffixes cannot rewrite it. It is neither a simulated/live fill nor
runtime authority. That checkpoint opened no stop, target, payoff, or outcome.

The structural stop primitive is now implemented outcome-free. It consumes the
latest instrument metadata known by reference-entry event time and requires it
to be eligible, trading, and chronologically valid. Decimal direction-aware
grid rounding places one additional adverse tick beyond the owned raid extreme.
Missing/invalid metadata, invalid distance,
symmetry, and future-metadata invariance are explicit. It does not introduce an
ATR/bps stop or live authority. That checkpoint opened no target or payoff.

Causal target ownership is now implemented outcome-free. It uses strict 1H-
then-4H priority, direction/type/strict-price eligibility, entry-time
confirmation cutoff, and deterministic recency ties. Missing, wrong-side,
equal-price, late/future, fallback, and future-suffix behavior are explicit.
No target is invented when the hierarchy is empty. That checkpoint opened no
payoff, path outcome, or runtime authority.

Decimal 1x payoff geometry is now implemented without price-path access. It
combines owned entry, stop, and target; computes raw risk/reward and gross R;
then applies each adverse-slippage and fee leg to its own execution price. The
resulting net target reward is measured against raw structural risk and the
inclusive 1.5R gate. Funding is excluded because no holding interval exists.
This is a room/feasibility decision, not a trade outcome or profitability claim.

The same frozen geometry now has deterministic 1x/2x/3x friction stress. Fee
and adverse-slippage legs scale together, 1x reconciles exactly, and cost/net-R
monotonicity is enforced. Stress survival is reporting-only: it cannot promote,
reject, or rewrite the preregistered 1x eligibility result. Funding and holding
paths remain excluded, so this still makes no realized-edge claim.

The complete causal chain now also has an outcome-free episode assembler. A
canonical key binds symbol, central-to-tail start, and tail side; earliest
terminal time precedes equal-time reason precedence. Explicit first-raid and
participation failures prevent attribution leakage. Exact terminal-record
delivery collapses, conflicting same-key records fail closed, and at most one eligible
reference plan survives per episode. A completed payoff must retain its
reporting-only cost-stress record. Synthetic chain and prefix tests do not open
the real forward cohort, EXP-0046, runtime, or orders. The next causal primitive
is the deterministic central-to-tail/rearm state machine that supplies episode
starts without repeated-tail spam.

That transition/rearm machine is now implemented outcome-free. It separates
funding-state market time from availability, requires a contiguous ready
central-to-tail pair, suppresses persistent tails, and fails closed across
missing, late, or reordered facts. Terminal and 24-hour expiry events disarm
the symbol; only a complete central settlement available strictly afterward
rearms it. Equal-time expiry beats reset. Exact redelivery, conflicting facts,
future suffixes, and input-order determinism are tested. Its canonical start is
the lifecycle assembler's sole start input. No real cohort was annotated and no
outcome, EXP-0046, runtime, or order authority was opened.

## Promotion gate

A candidate can be proposed—not automatically promoted—only when all of the
following are true:

- its question and information family are non-redundant;
- causal availability and prefix invariance are tested;
- the hypothesis, thresholds, sample rules, costs, and decision rule were
  frozen before the evaluation sample;
- chronological out-of-sample results improve the registered objective without
  unacceptable drawdown or frequency collapse;
- the result is not dominated by one symbol, short interval, or capacity tier;
- 2x and 3x cost stress and forward metadata evidence do not reverse it;
- the user reviews the evidence before any baseline change.

Failure is a retained research result, not a reason to retune the same sample.
This program feeds the post-experiment planning gate; it does not pre-commit
the later plan or grant live-order authority.

Material, mechanism-level strategy research after the current blind feasibility
step is governed by
[`STRATEGY_MATERIAL_IMPROVEMENT_PLAN.md`](STRATEGY_MATERIAL_IMPROVEMENT_PLAN.md).
That queue rejects small retrospective threshold adjustments and preserves the
current baseline as champion until the full evidence gate is passed.
