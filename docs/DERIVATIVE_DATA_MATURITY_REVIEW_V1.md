# Derivative Data Maturity Review V1

Status: **FROZEN REVIEW PLAN - OUTCOMES CLOSED**

Date: **2026-10-01**

## Purpose

This review prevents the end of a calendar warm-up from being mistaken for a
representative or profitable sample. It runs before the single write-once
derivative-crowding annotation and cannot alter V1 semantics, thresholds,
cohort membership, costs, strategy decisions, or orders.

## Four independent findings

The review must report each lane separately:

1. `COLLECTION_MATURITY`: frozen OI, volume, funding, and contiguous-LIVE gates.
2. `DATA_INTEGRITY`: database/backup validity, unresolved gaps, quality states,
   duplicate/conflicting facts, clock lag, inventory changes, and missingness.
3. `REGIME_REPRESENTATION`: candidate-independent market-condition coverage.
4. `RESEARCH_AUTHORITY`: source hashes, write-once path, outcomes closed, and
   observation-only authority.

A green lane cannot compensate for a red lane. October 31 is not a launch date.

## Outcome-blind regime description

Use only causal BTCUSDT and cohort-wide market facts that are independent of
candidate success. Freeze definitions before the review:

- BTC 4H and D1 structural state;
- realized-volatility bucket based on past-only distribution;
- cohort median spread/liquidity state where comparable capture exists;
- UTC clock block and funding-settlement proximity;
- market-wide participation state from past-only cohort distribution.

Report duration, observation count, transitions, longest uninterrupted spell,
and missingness for each state. Do not calculate strategy return, win rate,
MFE/MAE, expectancy, or a best-performing regime.

## Interpretation

- `BROAD`: several materially different states and transitions are observed.
- `NARROW`: collection is valid but dominated by one state.
- `UNAVAILABLE`: data/provenance cannot support the description.

These are scope labels, not strategy gates. A `NARROW` result may proceed to
the already-frozen blind supply review when every readiness condition passes,
but any later performance conclusion is explicitly conditional on that regime.
It cannot support capital scaling until genuine forward evidence covers unseen
conditions. `UNAVAILABLE` cannot be silently interpreted as neutral.

No arbitrary promise is made that one month contains every market regime.
Independent episode count, symbol/time concentration, chronological OOS, later
forward evidence, and leave-one-regime-out analysis remain separate safeguards.

## Gap-contamination rules

- Missing OI, funding, taker flow, volume, quote, or book data is never zero or
  last-value filled across a reconnect or settlement boundary.
- Rolling windows require exact causal continuity; otherwise the measurement
  reports its registered unavailable state.
- Recovered gaps remain historically visible. Recovery restores current
  operation but does not rewrite the original availability timestamp.
- Point-in-time ineligible/delisted symbols remain in the cohort accounting
  with reason codes and cannot be replaced after observation.
- A derived metric must carry source window, event time, availability time,
  venue, units, quality, and policy version.

## Research freeze

Before annotation, record:

- code/config/data hashes and exact input cutoff;
- the complete feature and descriptive-field list;
- all missingness policies and trial-family membership;
- the maximum two existing falsification controls;
- confirmation that no V3 microstructure backlog item was wired into V1;
- confirmation that outcomes and held-out results remain unread.

After this freeze, no new context field, threshold, symbol, regime definition,
or execution assumption may enter the same annotation. A material change needs
a new preregistered challenger and untouched evidence.

## Terminal outcomes

- `READY_FOR_EXPLICIT_BLIND_ANNOTATION_REVIEW`: every existing readiness and
  integrity condition passes; regime scope is reported, not hidden.
- `COLLECTION_INCOMPLETE`: a frozen natural warm-up gate remains open.
- `DATA_INTEGRITY_BLOCKED`: continuity, provenance, inventory, backup, or
  missingness is unsafe.
- `RESEARCH_FREEZE_BLOCKED`: hashes, authority, write-once state, or outcome
  isolation is unsafe.
- `REGIME_REPRESENTATION_UNAVAILABLE`: natural collection is mature but the
  frozen outcome-independent regime summary is absent or unusable.

No terminal state authorizes annotation automatically. The existing launch
manifest and explicit review remain controlling. No state grants paper/live
orders or makes an edge claim.

## Executable projection checkpoint

The first projection implementation evaluates collection, integrity, and
research-authority lanes from the existing readiness checkpoint and metadata-
only launch dry run. While any natural collection gate remains open, regime
status is explicitly `NOT_EVALUATED`; it is never guessed from an incomplete
sample. Once collection is mature, a separate frozen, outcome-independent
regime summary is mandatory. `BROAD` and `NARROW` are scope labels and may only
reach explicit review; neither automatically authorizes annotation.

## Frozen regime-summary semantics

`DERIVATIVE_REGIME_SUMMARY_V1` uses only BTCUSDT closed 5-minute bars from the
exact verified immutable backup and its attested cutoff. A UTC day is usable
only with all 288 exact event-time slots available by the cutoff. A missing day
breaks the contiguous run; days are never bridged or forward-filled.

The first 14 complete contiguous days form a rolling past-only baseline. Each
later complete day receives:

- daily `UP/DOWN/FLAT` delivery from its open to close;
- descriptive 4H `UP_DOMINANT/DOWN_DOMINANT/MIXED` state from six exact blocks;
- realized-variance `HIGH/LOW/EQUAL` versus the prior-14-day median;
- quote-volume participation `HIGH/LOW/EQUAL` versus the prior-14-day median.

No ATR, outcome, candidate, PnL, best threshold, or future bar is used. `BROAD`
requires at least 14 evaluation days, two states with at least 20% share in
each primary family, at least four combined signatures, no signature above 60%,
and at least three signature transitions. Otherwise a valid sample is
`NARROW`; fewer than 28 contiguous complete days is `UNAVAILABLE`. These are
scope labels only and cannot qualify, veto, rank, size, or execute a trade.

## Durable observation refresh

The replaceable regime and maturity reports are refreshed in dependency order
by `run_derivative_research_observability_refresh.py`. Its independent Windows
task runs every six hours, uses a single-instance lock, and writes a fail-closed
heartbeat plus append-only event facts. It does not run inside or modify the
hash-pinned derivatives collector/supervisor/launch chain. A failed, missing,
or stale refresh heartbeat is visible as operational attention; ordinary
natural warm-up remains `COLLECTION_INCOMPLETE`, not an incident.
