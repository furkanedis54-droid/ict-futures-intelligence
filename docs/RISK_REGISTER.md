# Project Risk Register

This register preserves cross-cutting risks that can invalidate research,
silently degrade forward collection, or make an apparently valid trade plan
unexecutable. It complements `RISK_CONSTITUTION.md`; it does not authorize a
strategy, production, risk-limit, or live-trading change.

Last updated: **2026-09-24**

## Review order

1. Resume and complete the currently queued EXP-0038 ten-symbol outcome-blind
   trade-plan feasibility checkpoint.
2. Do not open outcomes merely to perform this review.
3. After that checkpoint, audit every completed and planned roadmap stage for
   data, causality, sampling, regime, portfolio, execution, operational,
   governance, and human-intervention failure modes.
4. Give every material finding an owner stage, severity, observable detection
   signal, mitigation, and evidence required for closure.
5. Add controls only where the risk is credible and phase-relevant; do not pull
   speculative later-phase complexity into the running baseline.

## Initial cross-cutting findings to carry into the audit

| ID | Risk | Current control | Remaining question / required evidence | Gate |
|---|---|---|---|---|
| DATA-01 | Survivorship and delisting bias | Fixed, versioned forward cohort | Build or source a point-in-time historical universe with listing/delisting and as-of liquidity membership before universe-wide historical edge claims | Before outcome-based historical edge claim |
| DATA-02 | Extreme wick, bad tick, or venue anomaly mistaken for structure/liquidity | OHLC validity, ordering, gap, and provenance checks | Preserve raw data; add suspect-event labels and cross-check trade/mark/index, volume/depth, venue status, and where justified a second venue. Never silently delete a wick | Before affected outcomes can support promotion |
| COST-01 | Multi-day funding materially changes net R | Funding is included in 1x/2x/3x stress with a conservative held-rate proxy | Replay the timestamped historical funding path and record realized forward funding; preserve paid versus received sign and interval changes | Before swing net-edge claim |
| PORT-01 | Correlated crypto signals create hidden common-beta concentration | Static 1R symbol, 2R direction, 2R shared-cluster, and 3R total shadow caps | Retain static limits until rolling correlation/beta evidence is mature; later test an explicit concurrent-position backstop and same-symbol/playbook conflict rules | Before multi-playbook paper/live authority |
| GOV-01 | Losses or missed trades provoke retrospective rule changes | Frozen configs, experiment ledger, champion/challenger discipline, explicit promotion gates | Formalize cooling-off, precommitment, approval, rollback, and a ban on emergency strategy edits; immediate intervention remains limited to operational safety/kill switch | Before discretionary production operation |
| OPS-01 | Collector appears alive while collection or the host silently fails | One-minute atomic heartbeat, independent strategy panel, restart policy, health attestations, and verified backups | Add disk-space/growth alarms, log/database retention checks, rate-limit telemetry with Retry-After-aware bounded backoff and jitter, and an off-host dead-man alert | High-priority forward-operations hardening |
| EXEC-01 | Price touches a resting TP but queue position prevents full fill | Visible-depth entry simulation, partial-fill handling, and execution vetoes | Add trade/book replay or a conservative queue model for resting exits, including volume ahead, trade-through, latency, cancel/replace, and partial fills | Before limit-TP paper/live claims |
| MODEL-01 | An unseen volatility, liquidity, regulatory, macro, or venue regime invalidates historical relationships | MI-07 regime diagnostics, MI-14 decay monitoring, MI-15 adversarial stress, explicit abstention | Add walk-forward and leave-one-regime-out checks, discontinuity/venue-failure scenarios, population-drift alarms, and a pause policy. Treat truly novel regimes as irreducible uncertainty rather than promising exhaustive historical coverage | Before capital scaling; monitor continuously |
| EXEC-02 | Latency, spread expansion, adverse selection, depth decay, funding, and partial fills consume a small positive expectancy | MI-05 capacity-tier costs, 1x/2x/3x stress, visible-depth paper execution, MI-15 tail scenarios | Measure signal-to-submit/ack/fill latency distributions, quote age, realized-vs-decision slippage, fill-weighted exits, and break-even friction. Require a margin of safety rather than accepting an edge that barely exceeds modeled cost | Before forward edge or live-readiness claim |
| RESEARCH-01 | Outcome-blind definitions still encode researcher observation and design bias | Frozen manifests, trial ledger, development/held-out symbols, MI-09 negative controls, MI-10 topology, MI-18 sequential rules | Record the provenance and degrees of freedom of each semantic choice; test placebo mechanisms, reasonable-definition neighborhoods, independent time/symbol/venue data, and reject rules whose evidence exists only at one hand-designed coordinate | Before EXP-0038 promotion |
| ARCH-01 | Multiple playbooks and decision layers create unsafe interaction or state-space bugs | Typed boundaries, terminal veto ordering, deterministic tests, separate playbook identities, portfolio caps | Define a playbook interaction matrix and invariants for opposite signals, same-symbol reservations, duplicate events, margin accounting, cancel/reconnect, and simultaneous timestamps; exercise deterministic scenario/fault replay before any multi-playbook paper/live authority | Before enabling a second playbook in shared paper/live portfolio |

## Audit dimensions for every roadmap step

- **Data integrity:** point-in-time availability, provenance, missing-not-at-
  random data, delisting, corrections, anomalies, and venue portability.
- **Causality:** event availability, closed-bar boundaries, higher-timeframe
  publication, prefix stability, and absence of future-derived labels.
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

## Closure rule

A risk is not closed because code exists. Closure requires a deterministic
test or monitored forward artifact demonstrating the control, an explicit
failure signal and response, and documentation of the residual limitation.
Historical runtime snapshots are evidence at their timestamp, not proof of
continued health.
