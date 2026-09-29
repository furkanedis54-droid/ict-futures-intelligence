# Forward Shadow Long-Run Operations

The 100-symbol forward collector runs with observation-only authority. The
supervisor does not enable Telegram or real orders and cannot change strategy,
risk, portfolio, or execution decisions.

## Reliability chain

1. Windows Task Scheduler starts the supervisor at user logon and restarts the
   supervisor process after an unexpected exit.
2. The supervisor starts exactly the immutable EXP-0022C collector command.
3. The collector's existing OS lock prevents duplicate live runners.
4. The supervisor writes `artifacts/shadow-supervisor/heartbeat.json` atomically
   every minute.
5. An exited collector is restarted. A running collector is restarted only
   after either the latest complete 100-symbol return panel or the latest
   healthy 100-symbol strategy-evaluation panel is more than 2.5 hours old for
   three consecutive checks. The hourly strategy panel has an independent
   4,500-second startup grace so a start just after an hourly close cannot
   create a restart loop; the return-panel grace remains 1,800 seconds.
6. Startup reconciliation retains `LIVE` versus `RECOVERED` provenance. A
   restart never turns recovered observations into live evidence.
7. SQLite writes wait up to 30 seconds for transient read locks during large
   restart reconciliation. Persistent database failures still terminate the
   child and remain visible through the supervisor restart counter and logs.
8. Sparse operational transitions are durably appended to the versioned
   `data/forward_shadow_supervisor_events.jsonl` audit. Supervisor/collector
   starts, panel-health changes, restart reasons, and graceful stops survive
   supervisor restarts; routine one-minute heartbeats are not duplicated.
9. The newest observed hourly panel is matched against every symbol in the
   frozen 100-symbol universe. Missing symbols, observed count, and coverage
   are included in the heartbeat. Changes in the missing-symbol set append a
   `SYMBOL_COVERAGE_CHANGED` event, including recovery to full coverage, only
   after a three-minute panel-settlement window prevents in-flight hourly rows
   from creating false disruption history.
10. Every six hours, and immediately after each supervisor or collector start,
    a durable `HEALTH_ATTESTATION` records collector state, panel health, latest complete
    and observed hours, symbol count, missing count, and coverage. This bounded
    cadence provides positive long-run liveness evidence without copying every
    one-minute heartbeat.
11. Before strategy evaluation starts, each symbol's recent REST warm-up is
    causally bridged to the hash-pinned HTF history. The bounded/paginated REST
    repair runs under the warm-up concurrency limit, preserves recovered-source
    provenance, and fails that symbol closed if even one expected hourly bar is
    absent. This prevents a restart from leaving a hidden timestamp hole that
    keeps return collection fresh while the strategy panel loops on errors.
11. At supervisor start and every 24 hours, SQLite's online backup API creates
    a crash-consistent journal copy under `data/shadow-journal-backups/`. The
    copy must pass `PRAGMA quick_check` before atomic publication and before
    expose all 18 required forward tables. The restore probe records per-table
    row counts, critical event-time watermarks, size, page count, and SHA-256
    before retention removes anything. Fourteen verified copies are retained. A
    failure leaves the collector active, becomes operational attention, and is
    retried after one hour.

Install or refresh the current-user scheduled task:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install_shadow_supervisor_task.ps1 -StartNow
```

For a planned supervisor code/config reload, do not call `Stop-ScheduledTask`
directly. Windows may terminate the supervisor before its Python cleanup block
runs, leaving the healthy singleton collector as an orphan. Use the scoped
restart command, which removes only this repository's exact frozen shadow
collector command before starting the task again:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/restart_shadow_supervisor_task.ps1
```

The task uses `pythonw.exe`, runs with limited current-user privileges, starts
when a logon trigger was missed, wakes the computer when Windows permits it,
and requests up to 999 one-minute task restarts. `IgnoreNew` prevents duplicate
task instances.

## Health evidence

- `scripts/run_forward_checkpoint_bundle.py` reports panel freshness and missing
  symbols independently of process IDs. EXP-0037 separately proves that the
  strategy pipeline itself visited all 100 symbols, distinguishing full scans,
  intentional FVG-prefilter skips, missing sources, and pipeline errors.
- The same bundle and `/forward` dashboard expose the independent Reliable
  Altcoin lane: 135-symbol soak coverage, message/H1 progress, 14-day census,
  closed/captured/missing execution-quality buckets, and latest bucket health.
  Missing, stale, malformed, or authority-unsafe artifacts request operational
  attention but cannot change Core-100, strategy, admission, or order state.
- Forward capture rates and the 30-confirmation operational gate use only
  confirmations observed `LIVE`. Replayed `RECOVERED` confirmations remain
  visible as a separate funnel-quality count and never produce a false
  `CONFIRMATION_WITHOUT_QUOTE` reconciliation issue.
- `artifacts/shadow-supervisor/heartbeat.json` reports supervisor/collector PIDs,
  restart count, current action, return-panel health, and strategy-pipeline
  health. It also includes the observation-only extended-soak contract: child
  RSS, handles/file descriptors, and availability-based market/strategy stream
  age. Missing request/clock sources and the absent off-host dead-man observer
  remain explicit rather than being reported as healthy.
- `data/forward_shadow_supervisor.log` records restarts.
- the JSONL operational audit provides cumulative session and restart history;
  the checkpoint bundle reports restart requests over 24 hours, seven days,
  and the complete retained history, plus malformed-line detection.
- the same audit reports symbol-coverage disruptions over 24 hours, seven days,
  and retained history, together with the most recent missing-symbol set.
- health-attestation status includes its current age, 24-hour/seven-day counts,
  maximum observed interval, and the number of intervals exceeding the six-hour
  cadence plus a three-heartbeat tolerance.
- `artifacts/shadow-supervisor/backup-status.json` and the heartbeat expose the
  last verified backup, size, page count, age, retention count, and integrity
  result. Each checkpoint re-hashes the retained file and verifies that its
  path remains inside the configured backup directory. The audit retains
  backup successes, failures, and overdue intervals.
- supervised collector stdout/stderr remain under `data/`.

Backups are recovery artifacts, not alternate writable journals. Never replace
the live database while the supervisor or collector is running. A restore is an
explicit incident operation: first preserve the damaged source, stop the owned
process tree, verify the selected copy read-only, and obtain user approval
before replacement. The unit contract exercises an actual restore read.

No local design can collect while the computer is powered off, guarantee an
internet connection, or report an outage when the whole machine is offline.
After a long power/network outage, recovered and unresolved gaps remain explicit.
True off-machine alerting requires a separately authorized remote monitor.
These local copies protect against journal corruption and accidental file
damage, but do not by themselves guarantee off-machine disaster recovery.
