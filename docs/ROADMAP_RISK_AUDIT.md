# Roadmap-Wide Risk Audit

Status: **completed initial audit; RA-01–04 closed; OOS replay setup next**

Audit date: **2026-09-25 (Europe/Istanbul)**

Current state reconciliation is maintained in
`RISK_CONTROL_TRACEABILITY.md`. The original audit below remains historical
evidence of the pre-outcome review; the traceability map records which controls
are now implemented/monitored, partial, or deferred to a named later gate.

This audit reviews completed and planned work without opening EXP-0038
outcomes. It does not change the frozen HTF shadow strategy and does not grant
paper, Telegram, demo-order, or live authority.

## Decision

The architecture is suitable to continue research, but EXP-0038 outcome access
is not yet authorized. Four bounded assurance packages must close first:

1. **RA-01 — end-to-end causality proof — CLOSED:** prove prefix invariance and exact
   availability for every session, raid, location, swing, MSS, Daily trend,
   reference-entry, invalidation, room, and lifecycle output used by the blind
   feasibility pipeline. BTC's 261 opportunities exercised every route and
   Daily state; 120/240/330-day prefixes produced zero future-suffix mismatches.
2. **RA-02 — closed:** all 5,256,000 frozen minute rows passed hard integrity
   checks. The preregistered audit preserved every raw row and attached suspect
   labels to extreme ranges/jumps, open discontinuities, stale OHLC runs, and
   zero activity. A suspect label is not proof of a bad tick; materially
   dependent promotion evidence requires external corroboration.
3. **RA-03 — closed:** the distinct single-sided opportunity is the analysis
   unit; overlapping plan variants cannot inflate N. Five route arms crossed
   with 2R/3R form exactly ten confirmatory cells, with deterministic location
   and controlled-union precedence, Holm family control, weekly dependence
   clusters, and a seven-day chronological embargo.
4. **RA-04 — closed:** the executable OOS protocol freezes chronological
   boundaries and embargo, two-axis development/held-out evidence, 1x/2x/3x
   costs, timestamped funding, adverse entry/stop behavior, stop-first same-bar
   ambiguity, anomaly quarantine, weekly-cluster uncertainty, metrics, and
   accept/reject/inconclusive rules.

Point-in-time delisting coverage remains necessary before a market-wide or
universe-selection edge claim, but does not prevent a clearly scoped frozen-
cohort experiment. Historical L1/queue data are unavailable; therefore the OOS
study may test a conservative reference-execution model, never claim realized
fillability, capacity, or live expectancy.

## Phase audit

| Area | Existing protection | Principal residual risk | Required gate | Priority |
|---|---|---|---|---|
| Constitution and architecture | Typed layer boundaries, terminal veto order, no live authority | Documentation/code drift and accidental authority expansion | Contract tests and explicit user approval | Ongoing |
| Market-data foundation | UTC, `event_time`/`available_at`, closed-bar aggregation, gaps/checksums | Survivorship, bad ticks, point-in-time listing state, venue corrections | RA-02 now; point-in-time universe before broad edge claim | P0/P1 |
| Structure/liquidity/location engines | Confirmed-right-bar swings, close-confirmed MSS, provenance | Hidden suffix dependence or a location resolved with future knowledge | RA-01 prefix and boundary matrix | P0 |
| Playbook/state machine | Separate identities and attributable lifecycle outcomes | Definition/design bias, route overlap, opposite/simultaneous playbooks | RA-03 and MI-20 interaction matrix | P0 before outcomes; paper before sharing capital |
| Backtest/baseline validation | Shared logic, pessimistic ambiguity, immutable runs | Small effective N, repeated search, dependent trades, benign costs | Trial-family freeze, chronological OOS, embargo, uncertainty | P0 before outcomes |
| Context/features | Feature families, no direct promotion, forward metadata | Double counting, missing-not-at-random data, regime-conditioned mining | Ablation within playbook; coverage and redundancy tests | Before promotion |
| Risk/portfolio | Per-symbol/direction/cluster/total R caps, later-layer veto | Crisis correlation, shared collateral, liquidation and stale account state | Stress/collateral model before demo/live sizing | Paper/live |
| Trade management/execution | Structural stops, visible-depth IOC partial fills, reconciliation contract | Touch-is-fill, queue position, adverse selection, latency and mark/last mismatch | Queue/markout and trigger-source evidence | Paper/live |
| Forward shadow operations | Heartbeat, panel and strategy freshness, restart, recovery provenance, backups | Disk/RAM growth, 429/418 storms, clock drift, host-wide outage | Resource/rate/clock telemetry and off-host dead-man | High-priority parallel reliability |
| Advanced validation | Trial ledger, negative controls, topology and sequential plan | Multiple testing, non-stationarity, novel regimes, edge decay | MI-09/10/14/18 with untouched data | Before promotion/scaling |
| ML/meta-labeling | Explicitly deferred | Leakage, calibration error, tiny effective sample | Keep blocked until sufficient OOS forward data | Deferred |
| Paper/demo | Pure paper state machine and offline venue reconciliation | Real acknowledgement, cancel/reject, account rate limits and state desync | Demo evidence, throttler, reconnect reconciliation | Before real-order code |
| Limited live | Explicit user approval and kill-switch requirement | Counterparty, custody, regulation, operational and human intervention | Current legal/product review, capital cap, runbook, kill switch | Before any live authority |

## Active experiment audit

| Track | Audit result | Decision |
|---|---|---|
| EXP-0022/22B/22C forward collection | Recovery provenance and freshness controls work; genuine LIVE confirmation sample remains zero | Continue unchanged; no edge claim |
| EXP-0023–27 feature/playbook studies | Useful descriptive/nominated results, but small observed samples and prior search exposure remain material | No production feature or gate |
| EXP-0028/28B dependence | Static shared-beta cap is safer than premature dynamic estimates | Continue collection; do not relax caps |
| EXP-0029 notifications | Contract is safe but external mutation is evidence-gated | Keep Telegram disabled |
| EXP-0030 execution/TWAP | Depth evidence sample is not ready | No TWAP implementation |
| EXP-0031 reconciliation | Pure contract is tested; actual demo venue behavior is not | Demo phase remains closed |
| EXP-0032–34 edge/metadata/attribution | Forward denominators are not ready | Continue collecting; no probability/edge claim |
| EXP-0035 trial ledger | Search exposure is visible; PBO cannot yet be estimated | Retain ledger and multiplicity caution |
| EXP-0036 regime/session | Diagnostic only and under-sampled | No regime veto or sizing rule |
| EXP-0037 liveness | Detected stale strategy/return panels and participated in automatic recovery | Keep independent from mere process heartbeat |
| EXP-0038 intraday playbook | Blind feasibility is valid: 142 distinct feasible opportunities, no outcomes | Complete RA-01–04 before outcome protocol |

## Shadow incident observed during this audit

At `2026-09-24T21:29Z`, the supervisor heartbeat was fresh while the 100-symbol
return panel and strategy panel were stale. The supervisor requested its third
stale-child restart, recovered five missing hourly bars for all 100 symbols
with `RECOVERED` provenance, and by `2026-09-24T21:59Z` restored the return
panel to `FRESH` at full coverage. The strategy panel correctly remained
`INITIALIZING` until the next natural H1 close. This demonstrates both the value
of independent data/strategy freshness and the residual need for resource,
rate-limit, clock, and off-host monitoring.

## Closure and sequencing

The audit itself is complete; its controls are not all implemented. RA-01 is
closed with a validated real-data prefix audit and RA-02 is closed with a
preregistered, raw-preserving ten-symbol anomaly audit. RA-03 freezes the unit,
ten-cell family, overlap resolution, dependence treatment, and interaction
ordering. RA-04 freezes the executable OOS and decision contract. The next
task is to version the required funding data and implement the single
preregistered replay exactly as written; no outcome has yet been opened.
Operational hardening continues in parallel and may block paper/live readiness,
but it cannot be used to tune or select the historical strategy candidate.
