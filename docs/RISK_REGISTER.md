# Project Risk Register

This register preserves cross-cutting risks that can invalidate research,
silently degrade forward collection, or make an apparently valid trade plan
unexecutable. It complements `RISK_CONSTITUTION.md`; it does not authorize a
strategy, production, risk-limit, or live-trading change.

Last updated: **2026-10-01**

The initial roadmap-wide audit was completed on **2026-09-25** and is recorded
in `ROADMAP_RISK_AUDIT.md`. The audit identified four pre-outcome assurance
packages: RA-01 end-to-end causality, RA-02 anomaly/data-quality review, RA-03
experiment-family and interaction freeze, and RA-04 executable OOS protocol.
Other open risks remain attached to their paper, live, scaling, or continuous
operations gates rather than blocking unrelated offline research.

The current control state for every registered risk is reconciled in
`RISK_CONTROL_TRACEABILITY.md`. That map distinguishes implemented/monitored
controls, partial active controls, and later controls deferred to a named gate;
it does not turn a research hypothesis into a production feature.

RA-01 is now closed: a real BTC 1m end-to-end audit compared 120-, 240-, and
330-day truncated prefixes with the same opportunities computed in the
presence of the full suffix. All 481 cutoff opportunity comparisons matched,
all registered routes and Daily states were exercised, and the future-suffix
mismatch count was zero. RA-02 is also closed: a preregistered audit found zero
hard integrity failures across 5,256,000 minute rows, retained all raw data, and
recorded suspect anomalies for later external corroboration. RA-03 now freezes
one observation per route arm per distinct opportunity, ten route/target cells,
deterministic overlap resolution, Holm multiplicity control, weekly clusters,
and a seven-day fold embargo. RA-04 freezes the chronological split, execution
friction, timestamped funding, ambiguity, anomaly quarantine, uncertainty, and
decision rules. Outcomes and runtime authority stayed closed; the required
funding dataset and replay implementation are next.

## Review order

1. Preserve the sealed/inconclusive historical results and do not reopen held-
   out outcomes or weaken evidence gates.
2. Continue natural HTF and derivatives collection while outcome-free
   reliability work proceeds in parallel.
3. Keep each risk attached to its named research, paper, demo, live, scaling,
   or continuous-operations gate.
4. Require an observable signal, deterministic test or monitored artifact,
   response, and residual limitation before a control is called closed.
5. Review `RISK_CONTROL_TRACEABILITY.md` after every material checkpoint; do
   not pull speculative later-phase complexity into the running baseline.

## Initial cross-cutting findings to carry into the audit

| ID | Risk | Current control | Remaining question / required evidence | Gate |
|---|---|---|---|---|
| DATA-01 | Survivorship and delisting bias | Fixed, versioned forward cohort | Build or source a point-in-time historical universe with listing/delisting and as-of liquidity membership before universe-wide historical edge claims | Before outcome-based historical edge claim |
| DATA-02 | Extreme wick, bad tick, or venue anomaly mistaken for structure/liquidity | RA-02 preserves raw rows and labels extreme range/jump, open discontinuity, stale OHLC, zero volume, and cohort-isolated events | Cross-check materially affected evidence against trade/mark/index, volume/depth, venue status, and where justified a second venue. Never silently delete a wick | Before affected outcomes can support promotion |
| COST-01 | Multi-day funding materially changes net R | Funding is included in 1x/2x/3x stress with a conservative held-rate proxy | Replay the timestamped historical funding path and record realized forward funding; preserve paid versus received sign and interval changes | Before swing net-edge claim |
| PORT-01 | Correlated crypto signals create hidden common-beta concentration | Static 1R symbol, 2R direction, 2R shared-cluster, and 3R total shadow caps | Retain static limits until rolling correlation/beta evidence is mature; later test an explicit concurrent-position backstop and same-symbol/playbook conflict rules | Before multi-playbook paper/live authority |
| GOV-01 | Losses or missed trades provoke retrospective rule changes | Frozen configs, experiment ledger, champion/challenger discipline, explicit promotion gates | Formalize cooling-off, precommitment, approval, rollback, and a ban on emergency strategy edits; immediate intervention remains limited to operational safety/kill switch | Before discretionary production operation |
| OPS-01 | Collector appears alive while collection or the host silently fails | One-minute atomic heartbeat, independent strategy panel, restart policy, health attestations, and verified backups | Add disk-space/growth alarms, log/database retention checks, rate-limit telemetry with Retry-After-aware bounded backoff and jitter, and an off-host dead-man alert | High-priority forward-operations hardening |
| EXEC-01 | Price touches a resting TP but queue position prevents full fill | Visible-depth entry simulation, partial-fill handling, and execution vetoes | Add trade/book replay or a conservative queue model for resting exits, including volume ahead, trade-through, latency, cancel/replace, and partial fills | Before limit-TP paper/live claims |
| MODEL-01 | An unseen volatility, liquidity, regulatory, macro, or venue regime invalidates historical relationships | MI-07 regime diagnostics, MI-14 decay monitoring, MI-15 adversarial stress, explicit abstention | Add walk-forward and leave-one-regime-out checks, discontinuity/venue-failure scenarios, population-drift alarms, and a pause policy. Treat truly novel regimes as irreducible uncertainty rather than promising exhaustive historical coverage | Before capital scaling; monitor continuously |
| EXEC-02 | Latency, spread expansion, adverse selection, depth decay, funding, and partial fills consume a small positive expectancy | MI-05 capacity-tier costs, 1x/2x/3x stress, visible-depth paper execution, MI-15 tail scenarios | Measure signal-to-submit/ack/fill latency distributions, quote age, realized-vs-decision slippage, fill-weighted exits, and break-even friction. Require a margin of safety rather than accepting an edge that barely exceeds modeled cost | Before forward edge or live-readiness claim |
| RESEARCH-01 | Outcome-blind definitions still encode researcher observation and design bias | Frozen manifests, trial ledger, development/held-out symbols, MI-09 negative controls, MI-10 topology, MI-18 sequential rules | Record the provenance and degrees of freedom of each semantic choice; test placebo mechanisms, reasonable-definition neighborhoods, independent time/symbol/venue data, and reject rules whose evidence exists only at one hand-designed coordinate | Before EXP-0038 promotion |
| ARCH-01 | Multiple playbooks and decision layers create unsafe interaction or state-space bugs | Typed boundaries, terminal veto ordering, deterministic tests, separate playbook identities, portfolio caps | Define a playbook interaction matrix and invariants for opposite signals, same-symbol reservations, duplicate events, margin accounting, cancel/reconnect, and simultaneous timestamps; exercise deterministic scenario/fault replay before any multi-playbook paper/live authority | Before enabling a second playbook in shared paper/live portfolio |
| MICRO-01 | Passive fills are adversely selected: an order fills because toxic flow is moving through it | Fill/depth capture and MI-05 execution-aware edge | Measure short-horizon post-fill markout, spread at decision/fill, book imbalance change, fill latency, and subsequent adverse excursion by route and capacity. Reject passive routing that improves quoted price but worsens executable net expectancy | Before passive limit/TWAP promotion |
| MICRO-02 | Flash crash or order-book vacuum makes normal slippage and depth assumptions invalid | MI-15 adverse execution and static risk caps | Stress with removed top levels, widening spread, delayed/cancelled acknowledgements, stale mark/index, price-band behavior, and pessimistic stop execution. Define fail-closed stale-book and maximum-deviation policies | Before live order authority |
| STAT-01 | Filters reduce effective sample size while repeated variants create false discoveries | Trial ledger, held-out split, MI-09/10/18, minimum forward sample gates | Report stage-by-stage sample attrition, independent episode count, symbol/time concentration, search-family size, uncertainty intervals, and multiplicity-aware comparisons. A high bar count must never substitute for independent trade/regime evidence | Before any edge or feature-promotion claim |
| CAPITAL-01 | Cross-margin, shared collateral, liquidation cascades, or stale margin state create losses beyond nominal per-trade R | Shadow-only authority and portfolio exposure caps; no live permissions | Prefer isolated-risk boundaries where venue/product permits; model maintenance margin, liquidation distance, collateral haircut, simultaneous gap loss, open-order reservation, and venue-state uncertainty. Veto when account state is stale or worst-case aggregate loss breaches policy | Before demo sizing and again before live authority |
| CAPITAL-02 | Compounding/rebalancing policy creates unintended leverage, turnover cost, or risk drift | Fixed-R research reporting and deferred sizing authority | Compare fixed-notional, fixed-fractional, high-water-mark, and bounded step-up policies only after positive forward edge. Include fees, precision, minimum notional, drawdown path, capacity, and rebalance turnover; never infer strategy edge from compounding | Before capital scaling |
| OPS-02 | Memory/resource exhaustion, persistent database contention, ghost connections, or clock drift silently corrupt operations | Supervisor restart, one-minute heartbeat, independent strategy freshness, SQLite timeout, reconciliation and backups | Monitor process RSS/handles, disk and DB growth/latency, lock/error counts, event-loop and stream age, exchange-time offset/NTP health, reconnect counts, and request rejection codes. Add bounded degradation/restart and an off-host alert; never treat an open socket as fresh data | High-priority operations hardening before unattended deployment |
| EXT-01 | Venue insolvency, custody loss, product/API restriction, or regional regulation makes execution or funds unavailable | No live authority; venue-specific provenance and portability research | Maintain a venue/custody exposure cap, withdrawal/operational runbook, legal/product eligibility check, data/export continuity, and a fail-closed venue-disable switch. Never route around a geographic or regulatory restriction; require current user/legal review before live enablement | Before holding material exchange capital or live authority |
| CAUSAL-01 | A swing, session extreme, HTF bar, FVG, CHoCH/MSS, target, or lifecycle fact is consumed before all confirming source bars are available | Separate `event_time`/`available_at`, closed-bar aggregation, confirmed-right-bar swings, existing future-leak and prefix-stability tests | For the EXP-0038 feasibility pipeline, publish a derived-fact causality matrix and add prefix-truncation/boundary tests proving that every output at decision time is identical with or without any later suffix. Fail closed when provenance or availability is incomplete | Before EXP-0038 outcomes are opened |
| OPS-03 | REST, WebSocket, and future order recovery exceed IP/account/endpoint budgets or create a synchronized reconnect storm | WebSocket receive timeout and bounded per-stream exponential reconnect backoff; no order authority | Add a shared weighted token-bucket/request scheduler, separate market-data and order budgets, bounded queues, jittered exponential backoff, `Retry-After` handling, 429/418 circuit breaking, reconnect deduplication, and staged account-state recovery for the 100-symbol universe | Before expanded polling; mandatory before demo/live orders |
| TIME-01 | A fixed UTC offset or ambiguous DST transition shifts an ICT session and changes its highs/lows | UTC domain timestamps, IANA `Europe/London` conversion, tested winter/summer London boundaries | Keep each session's named IANA timezone and calendar version explicit; add transition-day tests for DST gaps/folds and equivalent New York rules before any New York session is enabled. Never encode a seasonal offset as a constant | Before enabling each local-time session definition |
| EXEC-03 | Strategy observation, order trigger, stop, liquidation, and reconciliation use inconsistent last, mark, or index prices | L1 telemetry already persists last/book context plus mark and index snapshots; no live order authority | Version a price-source matrix per decision and order type, record the venue `workingType`/trigger basis, measure last-mark-index divergence and staleness, replay threshold-crossing disagreements, and fail closed when the configured venue trigger semantics cannot be verified | Before demo stop/trigger reconciliation and live authority |

## Audit dimensions for every roadmap step

- **Data integrity:** point-in-time availability, provenance, missing-not-at-
  random data, delisting, corrections, anomalies, and venue portability.
- **Causality:** event availability, closed-bar boundaries, higher-timeframe
  publication, confirmation delay, derived-fact provenance, prefix stability,
  and absence of future-derived labels.
- **Statistical validity:** sample size, selection exposure, multiple testing,
  parameter topology, chronological OOS, concentration, and uncertainty.
- **Market durability:** regime dependence, dormant periods, crowding, edge
  decay, and cross-symbol/common-beta behavior.
- **Trade economics:** fees, spread, slippage, funding, target room, adverse
  selection, capacity, queue position, and partial fills.
- **Portfolio safety:** directional/cluster exposure, concurrency, duplicate or
  conflicting playbooks, drawdown, and opportunity cost.
- **Operations:** rate limits, reconnect/recovery, stale-but-running processes,
  disk and backup health, clock/timezone behavior, and off-host alerting.
- **Governance and human factors:** immutable evidence, attributable changes,
  precommitment, cooling-off, approval boundaries, rollback, and kill switch.
- **Interaction complexity:** simultaneous and contradictory playbooks, event
  ordering, duplicate delivery, shared margin reservation, layer veto
  precedence, reconnect/replay, and state-machine recovery.
- **Capital and external dependency:** collateral mode, liquidation path,
  compounding/rebalancing, custody concentration, venue solvency/availability,
  product eligibility, and jurisdictional restrictions.

## Closure rule

A risk is not closed because code exists. Closure requires a deterministic
test or monitored forward artifact demonstrating the control, an explicit
failure signal and response, and documentation of the residual limitation.
Historical runtime snapshots are evidence at their timestamp, not proof of
continued health.

The October derivative review now explicitly separates calendar maturity,
integrity, regime representation, and research authority in
`DERIVATIVE_DATA_MATURITY_REVIEW_V1.md`. A one-month sample can be valid yet
regime-narrow; that limits external-validity claims rather than inviting
threshold repair. The broader microstructure proposals are dispositioned in
`INSTITUTIONAL_IDEA_TRIAGE_V3.md` and remain outside the frozen V1 population.
