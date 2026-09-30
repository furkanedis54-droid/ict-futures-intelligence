# Derivatives Observation Sidecar Contract V1

Status: **PERSISTENT OBSERVATION-ONLY COLLECTION ACTIVE; 24-HOUR ATTESTATION PENDING**

This component closes the data-availability prerequisite for the frozen
`ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL` research branch. It is a market-
data recorder, not a strategy or trading process.

## Hard isolation

- Authority is `OBSERVATION_ONLY`; strategy decisions, Telegram mutation,
  paper orders, and real orders are all forbidden by validated configuration.
- The sidecar uses `data/derivatives_sidecar.sqlite3` and
  `data/derivatives_sidecar.lock`. It neither opens nor migrates the active HTF
  journal and it is not supervised by the existing HTF supervisor.
- Universe membership is hash-pinned to the fixed EXP-0022C cohort. A missing
  or delisted contract remains an ineligible member and is never replaced.
- Stored facts are immutable. Re-observing an identical primary key is
  idempotent; different content for that key raises instead of rewriting it.

## Collected families

1. Closed Binance USD-M 5m perpetual klines: OHLC, base/quote volume, trade
   count, and taker-buy base/quote volume.
2. Binance 5m open-interest history in contract units and quote value. Contract
   OI is the frozen eligibility input; quote value is descriptive.
3. Current mark, index, basis, indicative funding, interest rate, and next
   funding timestamp.
4. Settled funding rate and settlement mark price. The current implementation
   polls this append-only endpoint hourly; deduplication is by symbol and
   settlement event time.
5. Daily listing and trading-rule snapshots for all 100 frozen symbols,
   including explicit ineligibility.

Every observation separates exchange event time, local receipt time, and the
conservative time at which the fact became available to this collector. The
compressed raw response is retained by original-body SHA-256, preserving exact
reconstruction without storing repeated payloads.

## Operations and failure policy

- One process-wide sliding-window request budget governs every endpoint. The
  default is 600 declared weight per 60 seconds, below the venue ceiling.
- Requests use bounded retries and jittered exponential backoff. HTTP 418 opens
  the circuit and terminates the collector; HTTP 429 honors `Retry-After`.
- Missing or malformed symbol facts produce attributable gap events. A later
  matching observation appends a recovery event rather than deleting history.
- SQLite runs in WAL mode with full synchronous durability. The sidecar emits
  an atomic heartbeat containing family watermarks, coverage, unresolved gaps,
  database size, authority flags, and the last collection result.
- A one-shot run creates an online SQLite backup, verifies `quick_check`, checks
  every required table, calculates SHA-256, and records a restore-ready status.
  Persistent scheduling/supervision is isolated under its own task and lock.

## Retention and expected growth

The database retains all V1 facts while the 8,653-panel OI and 91-raw-settlement
funding warm-up is established. The OI total contains 8,640 prior-30-day change
endpoints, the one-hour lag source, and the current observation. Kline and OI each add at most 28,800 symbol-interval
facts per day for a 100-symbol cohort. Raw payloads are compressed and
content-addressed. Disk growth is exposed in every heartbeat; no automatic
destructive retention is enabled before measured growth and backup integrity
are reviewed.

## Research boundary

Collection does not assign EXP-0046 and does not calculate funding tails, OI
percentiles, entries, exits, returns, or labels. Blind annotation remains
blocked until all hard-gate families have 8,653 consecutive 5m panels (the
exact 30-day OI comparison source window), funding
has 91 raw settlements per eligible symbol (producing 90 interval-normalized
baseline values), and gap, duplicate,
timestamp, coverage, backup, and future-prefix tests pass.

The first live run must be an explicit one-shot operational smoke check. A
persistent scheduled task may be installed only after that run demonstrates
correct 100-member inventory, expected venue ineligibility, healthy storage,
bounded request behavior, and a verified backup.

That smoke gate passed on `2026-09-25T23:14:55Z`: the fixed inventory was
100/100, 99 contracts were eligible, `STGUSDT` remained explicitly ineligible,
and kline/OI/premium/funding symbol coverage was complete. Kline and OI each
formed one coherent 99-symbol time panel, 297 settled funding facts were
captured across all 99 symbols, unresolved gaps were zero, `quick_check=ok`,
and the restore probe passed. An earlier smoke exposed cross-boundary OI skew;
that non-admissible run was moved intact to `data/quarantine/` and the client
was corrected to request the run-frozen OI timestamp explicitly before the
clean smoke was accepted.

The independent `ICT Derivatives Sidecar Supervisor` scheduled task was then
installed and started on 2026-09-26. It uses its own supervisor lock,
heartbeat, append-only event journal, logs, and exact command ownership. Two
natural scheduled boundaries (`13:45Z` and `13:50Z`) completed with 99/99
kline/OI coverage, zero failures, and zero unresolved gaps. A concurrent second
collector was rejected by the sidecar singleton lock. Controlled task restart
created new supervisor/child processes and the post-restart `14:00Z` target
completed with 99/99 coverage, zero failures, zero gaps, and a verified backup.

The restart proof exposed a repeated-funding delivery bug: first-receipt
provenance had incorrectly participated in the immutable economic-fact hash.
V2 storage now keeps `received_at`, `available_at`, quality, and raw-response
hash outside semantic identity. Re-delivery is idempotent and preserves the
first receipt; an actual rate/mark change for the same symbol/settlement still
fails closed. Existing fact hashes migrated deterministically under SQLite
`user_version=2`, followed by `quick_check=ok` and a clean live cycle.

The service is now collecting warm-up evidence. The first 24-hour supervisor,
gap, and daily-backup attestation remains pending and must be observed rather
than simulated. Until it passes, persistent operation is provisional and no
blind annotation clock is certified complete.

## Read-only readiness checkpoint

`configs/operations/derivatives_sidecar_readiness_v1.json` pins the first clean
post-migration target (`2026-09-26T14:00:00Z`) as the operational epoch.
`scripts/run_derivatives_sidecar_checkpoint.py` reads SQLite with `mode=ro` and
checks exact 5m kline/OI alignment, a gap-free contiguous prefix, frozen
inventory, funding coverage, current heartbeat authority/freshness, verified
backup integrity, schema/quick-check state, and disk capacity. It is also
embedded as `parallel_collectors.derivatives_sidecar` in the unified forward
checkpoint bundle. A sidecar health failure raises operational attention, but
warm-up progress is not an edge gate and cannot authorize annotation.

The first integrated observation at `2026-09-26T15:01:28Z` found 11/11
post-epoch panels complete for all 99 eligible symbols, zero unresolved gaps,
zero non-complete post-epoch runs, fresh supervisor and worker heartbeats, a
verified backup, and SQLite `quick_check=ok` at schema V2. This is only 11/288
panels for the 24-hour attestation and a corrected minimum raw-funding count of
3/91; the
gate remains `COLLECTING_24H_ATTESTATION`. The early disk projection is
provisional because fixed startup/page-allocation overhead dominates a sample
of roughly one hour; it must be recomputed after the genuine 24-hour window.

The independent supervisor also distinguishes liveness from data quality. A
stale, unsafe, or non-terminal heartbeat remains restart-eligible. A fresh
heartbeat carrying a degraded run, request failures, unresolved gaps, an
unverified backup, failed SQLite quick-check, or the wrong storage schema is
reported as `DEGRADED` with explicit reason codes but is not placed in a blind
restart loop. The durable health-change event and unified checkpoint make the
condition visible for diagnosis while the collector continues recovery work.

The readiness checkpoint now validates the append-only supervisor event
journal as well as the current heartbeat. It reports session/child starts,
restart requests, health transitions, authority violations, invalid records,
and six-hour attestation gaps. A fresh final heartbeat therefore cannot conceal
an interrupted durable history.

Current operational health and historical evidence are reported separately.
An old attestation gap or terminally degraded collection run remains immutable
and visible under historical continuity/incident counters, but it does not
permanently make a recovered collector appear currently broken. Current health
requires fresh safe heartbeats, a fresh latest supervisor attestation, a latest
complete collection run, zero unresolved gaps, complete current panels, valid
SQLite state, a verified fresh backup, and safe disk capacity. Historical
interruptions still reset the independent contiguous-LIVE suffix and therefore
cannot satisfy or shorten the 288-panel gate.

Controlled deployment restart exposed a separate scheduler hole: if one
collection cycle finished after the next 5m boundary, the loop could jump to
the newest target without recording the skipped target. The collector first
used a bounded 12-interval window, which covered scheduler overruns but not a
multi-hour computer sleep. Its scan is now bounded by both the frozen forward
epoch (`2026-09-26T14:00:00Z`) and Binance's 30-day OI horizon. It explicitly
records missing kline/OI facts, fetches the oldest exact recoverable boundary,
and appends recovery events. At most one complete target is repaired per cycle
so recovery cannot starve the newest LIVE panel or create a reconnect storm.
Recovered facts retain late receipt/availability time and
`quality=RECOVERED`; they never become `LIVE`. The OI gap key was also corrected
to its actual OI event timestamp (`kline target + 5m`). The catch-up upper bound
excludes the newest closed target, which always belongs to the immediately
following normal live cycle.

The first sleep/resume exercise on `2026-09-27` produced approximately ten
hours without natural collection. Both independent supervisors detected stale
children after resume and requested scoped restarts. HTF startup recovery
replayed the missed hourly bars with `RECOVERED` provenance. The derivatives
backlog remains observation-only and drains oldest-first under the one-target-
per-cycle budget. Repaired panels improve research completeness but preserve
their historical label and never count toward the contiguous LIVE uptime gate.

The incident preserved every immutable fact. Targets `15:25Z`, `15:40Z`, and
`15:45Z` were recovered during deployment; the latter two exposed and verified
the catch-up upper-bound correction. The operational 24-hour gate uses the
contiguous all-LIVE suffix, not total/recovered completeness, so its clock
honestly restarts after the last recovered panel. The 30-day completeness view
continues to expose recovered panels separately.

Readiness is no longer dependent on a manual terminal check. The existing
independent supervisor evaluates the same read-only checkpoint every 15 minutes,
atomically refreshes the ignored latest report, and appends a compact
`READINESS_ATTESTATION` to its durable event journal. The record includes
checkpoint/health status, latest common target, total/missing/recovered panels,
the contiguous LIVE suffix, unresolved gaps, failed runs, SQLite health, disk
safety, and observation-only authority. Evaluation exceptions append
`READINESS_ATTESTATION_FAILED` rather than crashing or restarting the collector.
These events are operational evidence only and cannot change trading decisions.

The same heartbeat now carries the V1 extended-soak telemetry defined in
`EXTENDED_SOAK_TELEMETRY.md`: child RSS/handle counts, sidecar and successful-
request ages, cumulative REST attempts/successes/418/429/network retry/terminal
failure counts, rate-budget waits, and a coarse HTTP-Date clock-offset sample.
Threshold warnings remain observation-only and do not change the existing
restart decision. The local process explicitly reports `LOCAL_ONLY` until an
independent off-host dead-man observer is separately authorized and verified.
