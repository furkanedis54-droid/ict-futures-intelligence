# EXP-0028 - Portfolio Dependence Readiness

Status: **COLLECTING_FORWARD_DEPENDENCE_PANEL**

- Registered/observed symbols: 60 / 60
- Observation rows: 1080
- Complete hourly panels: 18
- Panel coverage: 100.0%
- Full 720-hour windows: 0
- Recovered fraction: 38.9%
- Unrecovered gaps since registration: 0
- Operational freshness: FRESH (0.67 hours)
- Latest complete panel: 2026-09-21T00:00:00+00:00
- Latest all-LIVE complete panel: 2026-09-21T00:00:00+00:00

## Readiness checks

- `all_registered_symbols_observed`: PASS
- `minimum_complete_panel_hours`: WAIT
- `minimum_full_windows`: WAIT
- `minimum_panel_coverage`: PASS
- `maximum_recovered_fraction`: WAIT
- `no_unrecovered_gaps`: PASS
- `static_baseline_is_single_conservative_cluster`: PASS

## Decision

Continue append-only forward return collection. Keep every symbol in the conservative shared-beta cluster and retain all current R caps.

No correlation or beta was estimated. The active static portfolio policy and
all total, directional, cluster, and symbol risk caps remain unchanged. Panel
freshness is a monitor-only alarm and does not alter the preregistered readiness
decision.
