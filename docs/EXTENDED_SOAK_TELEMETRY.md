# Extended-Soak Operations Telemetry

Status: **OBSERVATION-ONLY V1**

## Purpose

Long-running collectors can remain present while memory, handles, data flow,
clock alignment, or request behavior degrades. This contract makes those facts
observable without changing strategy, portfolio, execution, restart, Telegram,
annotation, or order decisions.

The telemetry is embedded in the existing supervisor heartbeat. It does not
create a third watchdog, scheduled task, external dependency, or trading path.
The current sample is refreshed with the normal heartbeat, while a compact full
sample is also preserved in the existing six-hour append-only health
attestation so RSS/handle/clock/request trends survive process restarts.

## Contract

`extended_soak_telemetry` has schema version 1 and contains:

- `process`: child PID, RSS, private/virtual bytes where available, handle/file-
  descriptor count, source, and threshold evaluation;
- `streams`: named timestamps, ages, and `FRESH`, `STALE`, or `UNAVAILABLE`
  state based on data availability rather than socket-open state;
- `clock`: signed venue-minus-local offset and provenance when a measurement is
  available;
- `requests`: cumulative attempts, successes, HTTP 418/429, other HTTP errors,
  network retries, terminal failures, and weighted-budget waits where the
  adapter exposes them;
- `dead_man`: whether an independent off-host observer exists;
- explicit authority fields proving that the observation cannot alter restart
  decisions or submit an order.

Missing measurements are `UNAVAILABLE`; they are never silently converted to
zero or healthy.

## Current sources and limits

### HTF forward collector

- Process RSS and handle/file-descriptor counts come from the operating-system
  process API.
- Market-panel and strategy-pipeline ages use their latest complete
  `available_at` facts. An open WebSocket is never treated as proof of flow.
- Every active public REST route now passes through one instrumented boundary.
  An atomic process-local snapshot records attempts, successes, HTTP 418/429,
  other HTTP errors, network and parse failures, terminal failures, the actual
  zero-retry policy, and the fact that no rate budget is configured.
- The supervisor gives each spawn a unique non-secret launch identity and
  accepts only a snapshot that inherits it, while retaining the actual worker
  PID. This remains correct across Windows venv launcher/worker PID chains.
  Missing, malformed, stale, authority-unsafe, or prior-spawn evidence fails
  closed without changing restart decisions.
- A response `Date` header supplies coarse venue-minus-local clock evidence.
  Its observation time and age are explicit; an old measurement becomes
  `STALE`, never silently current. Raw offset, request round trip, and a
  conservative whole-second-Date plus half-RTT uncertainty are retained; the
  warning threshold applies only to offset remaining outside that uncertainty.
  This remains coarse REST evidence rather than execution-latency or precise
  venue-time reconciliation.

### Derivatives sidecar

- Process metrics use the same operating-system adapter.
- Sidecar-heartbeat age and last successful venue-request age are separate
  streams.
- The shared REST client counts attempts, successes, 418/429 responses, other
  HTTP errors, network retries, terminal failures, and rate-budget waits.
- Clock offset uses the HTTP `Date` response header and is labeled
  `HTTP_DATE_HEADER_COARSE`. It is a drift alarm, not millisecond execution-
  latency evidence and not a substitute for later venue timestamp
  reconciliation.

## Thresholds

Each existing supervisor config declares explicit thresholds. V1 warns at:

- child RSS at or above 2 GiB;
- child handle/file-descriptor count at or above 4,096;
- stream age beyond the supervisor's existing stale-data boundary;
- absolute coarse clock offset above 2 seconds;
- any observed HTTP 418, HTTP 429, or terminal request failure.

These are operational warning thresholds, not trading parameters. A warning is
persisted in the heartbeat and compact health attestation but cannot restart a
healthy process by itself. Existing stale/exit policy remains authoritative.

## Dead-man boundary

A heartbeat written by the monitored host cannot report that the entire host,
power supply, network, or filesystem has disappeared. Therefore V1 reports
`LOCAL_ONLY` and `OFF_HOST_DEAD_MAN_ABSENT`. `can_detect_host_wide_outage` stays
false until the user deliberately provisions an independent receiver.

This gap keeps `OPS-01` and `OPS-02` partial. Adding an external service will be
a separate infrastructure decision with explicit ownership, credentials,
delivery testing, and user approval; it is not fabricated merely to mark this
document complete.

## Evidence and safety

- Pure threshold tests cover healthy, warning, missing-source, and local-only
  cases.
- The process sampler is best-effort and typed; collection failure becomes an
  observable `UNAVAILABLE` fact.
- REST tests cover successful clock/request telemetry and a 429 retry followed
  by success.
- Supervisor policy tests retain observation-only authority.
- HTF public-request tests cover successful persistence, 429/network failure,
  zero retry, absent rate budget, launch mismatch, staleness, malformed evidence,
  unsafe authority, and clock-age classification.
- Forward and derivatives checkpoints expose the supervisor-produced telemetry
  without rebuilding it or using it as an edge gate.

## Trend checkpoint

`scripts/run_operational_soak_checkpoint.py` reads only the append-only health
attestations under the frozen
`configs/operations/operational_soak_trend_v1.json` policy. It requires, per
collector:

- at least 24 real elapsed hours and five persisted samples;
- no attestation gap beyond six hours plus three heartbeat intervals;
- at least three deltas from the same supervisor session and child PID;
- evidence spanning a supervisor/process transition;
- no invalid/regressed counters, telemetry warnings, excessive clock offset,
  request rejection/failure increments, or excessive RSS/handle growth.

Cumulative request counters are differenced only within the same session and
PID. A reset caused by a real restart is not misclassified as lost evidence.
The local ready state is deliberately named
`LOCAL_SOAK_READY_OFF_HOST_GAP`; it cannot close the off-host dead-man risk.
`COLLECTING` does not become an edge or operational failure, while `WARNING`
requests operational attention without gaining restart or order authority.
The unified forward checkpoint exposes this report as `operational_soak`.

## Off-host contract checkpoint

`docs/OFF_HOST_DEAD_MAN_CONTRACT.md` and the pure reference primitives in
`src/adapters/off_host_dead_man.py` now freeze the provider-neutral delivery
boundary: an exact-field HMAC-signed freshness envelope, strict timestamp and
sequence replay checks, independent receiver state, stable incident
deduplication, two-message recovery proof, and explicit recovery
acknowledgment. The non-secret policy is recorded in
`configs/operations/off_host_dead_man_v1.json`.

This is deliberately not a deployment. Endpoint, key ID, and secret reference
remain null, no network request is made, and local telemetry must continue to
say `LOCAL_ONLY` until an independently hosted receiver and the registered
failure drills are explicitly approved and pass.

## Deployed HTF request-resilience checkpoint

The `OPS-03` public-data checkpoint is active and tested in
`HTF_PUBLIC_REQUEST_RESILIENCE.md`. It defines a 600-weight/minute HTF share,
three-attempt bounded public-GET retry policy, `Retry-After` floor, 418 circuit,
and deduplicated serial 100-symbol recovery queue. Schema-v2 telemetry now
reports the active policy, budget utilization/waits, HTTP/network retries,
terminal failures, circuit opens, and circuit rejections. The first controlled
deployment completed 200/200 startup requests and 100/100 warm-up with no
rejection, retry, wait, or failure. The first natural post-deployment H1 panel
also completed with 100/100 market and strategy coverage. This adds no restart
or trading authority.
