# VPS Migration Runbook

Status: **prepared, not executed**
Authority: **observation-only infrastructure migration**

This runbook moves the existing Forward Shadow and derivatives collection
lanes to an Ubuntu VPS without changing strategy decisions, candidate
eligibility, portfolio decisions, paper orders, Telegram mutation, or real
order authority.

The full prepared-policy graph is continuously checked by
`python -B scripts/run_vps_operational_contract_audit.py`; see
[`VPS_OPERATIONAL_CONTRACT_AUDIT.md`](VPS_OPERATIONAL_CONTRACT_AUDIT.md).
The audit must be `PASS` before generating the final paired-host proposals.

## Host envelope

The core collectors can run on a smaller disk, but the frozen microstructure
pilot has an independent capacity reservation. Use the larger envelope so the
VPS does not pass ordinary collection and then fail the already-registered
pilot:

- Ubuntu 24.04 LTS, x86_64 preferred; ARM64 requires a full dependency/test
  proof before cutover.
- 4 vCPU and 8 GiB RAM minimum.
- **200 GB usable SSD/NVMe minimum; 256 GB recommended.**
- At least 4 GiB available memory at microstructure-pilot admission time.
- At least 133 GiB free disk at pilot admission time. The exact check remains
  the versioned `microstructure-host-preflight-v1` calculation; this rounded
  number is not a replacement for that check.
- Public outbound HTTPS/WebSocket access, SSH key authentication, UTC clock,
  and working NTP synchronization.

The earlier 100 GB estimate is sufficient only for the current core collector
growth. It is not sufficient for the frozen 100 GiB free-space floor plus the
20 GiB pilot reservation, current 30-day database growth, and the 10 GiB
runtime reserve. Do not purchase a 75-100 GB plan if the same VPS will host the
microstructure pilot.

## Frozen service layout

- Repository: `/opt/ict-futures-intelligence`
- Service account: `ictshadow` (no interactive password)
- Python: repository-local `.venv`, Python 3.12+
- Mutable paths: `data/` and `artifacts/` only
- Long-running services:
  - `ict-forward-shadow.service`
  - `ict-derivatives-sidecar.service`
- Six-hour read-only timer:
  - `ict-derivative-observability.timer`

The supplied systemd units run the existing supervisors. `KillMode=control-group`
ensures that stopping a unit also stops its supervised child, avoiding the
orphan-process failure mode seen with direct Windows task termination.

## Admission sequence

1. **Provider and host proof**
   - Confirm paid plan, CPU/RAM/disk, Ubuntu release, architecture, public IP,
     NTP state, and available disk.
   - Test the required public market-data REST/WebSocket endpoints from the
     VPS before copying canonical data.
   - Do not place exchange API secrets on the host; current collectors use
     public observation endpoints.
   - Run `python -B scripts/run_vps_host_admission.py`. Only
     `READY_FOR_STAGING_INSTALL_REVIEW` permits an explicit installation
     review; it does not install files, start services, migrate data, or grant
     trading authority.
   - Then run `python -B scripts/prepare_vps_staging_install_plan.py` within 15
     minutes. Only `READY_FOR_EXPLICIT_INSTALL_REVIEW` proves that the current
     clean Git revision and the four systemd unit hashes match the accepted
     host. This second command also performs no installation or service action.
2. **Immutable software proof**
   - Clone the exact `main` revision and verify `HEAD == origin/main`.
   - Create `.venv`, install the local package and test dependencies, and run
     the complete deterministic test suite.
   - Record OS, architecture, Python version, Git revision, package set, and
     systemd unit hashes.
   - After `READY_FOR_EXPLICIT_INSTALL_REVIEW`, run
     `python -B scripts/prepare_vps_staging_execution_checklist.py`. Only
     `READY_FOR_EXPLICIT_COMMAND_REVIEW` may present install commands for user
     review. The output contains structured `argv` arrays with every command
     marked `executed=false`; the runner never invokes them.
   - The checklist revalidates install-plan age/hash, exact Git revision, all
     four unit hashes, application root, and service-user syntax. Blocked or
     drifted input emits an empty command list. Service enable/start, database
     copy, secrets, rollback, and deletion are deliberately excluded.
   - Any future execution of a listed mutating install command requires a
     separate explicit user approval on the admitted VPS. Generating the
     checklist is not that approval.
   - Service activation is a third, separately hash-bound review. Run
     `python -B scripts/prepare_vps_staging_service_activation_review.py`
     only after an installation attestation reports the exact checklist hash,
     Git revision, four installed unit hashes, successful `systemd-analyze`
     verification, no pending manager reload, and all activatable units
     inactive and disabled.
   - Missing, stale, mismatched, already-active, or authority-unsafe evidence
     emits no commands. `READY_FOR_EXPLICIT_ACTIVATION_REVIEW` only presents
     structured, unexecuted `argv` arrays; it does not authorize or invoke
     `systemctl`.
   - The prepared activation order is derivatives, Forward Shadow, then the
     observability timer. Each unit is started and checked before its enable
     command is presented. The observability service itself is timer-driven
     and is not enabled directly. The prepared rollback order is the exact
     reverse and preserves every database and artifact.
   - Activation, rollback, canonical-role change, stopping the local host,
     data migration, strategy changes, and paper/real orders all require
     later, explicit and separate authority. The current review runner cannot
     perform any of them.
   - Generate the prerequisite observation with
     `python -B scripts/run_vps_staging_post_install_attestation.py`. It reads
     and hashes the four installed unit files and uses only
     `systemd-analyze verify`, `systemctl show`, `systemctl is-active`, and
     `systemctl is-enabled`. It never calls install, daemon-reload, start,
     enable, stop, or disable.
   - `INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW` requires the exact fresh
     checklist hash/revision, matching installed hashes, successful unit
     verification, no pending daemon reload, and every activatable unit still
     inactive and disabled. Any other state fails closed and cannot feed the
     activation review.
   - After separately approved activation, run
     `python -B scripts/run_vps_staging_post_activation_health.py`. This final
     read-only acceptance requires the three activated units to be active and
     enabled, both supervisor heartbeats plus strategy pipeline to be fresh,
     both SQLite databases to pass read-only `quick_check`, and Telegram/real
     orders to remain false.
   - `READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW` is only a health review
     result. It does not start the 48-hour window, change canonical role, stop
     the local host, migrate data, or authorize orders.
3. **Non-canonical staging proof**
   - Copy only a verified database backup and its manifest/hash.
   - Keep the VPS lane explicitly non-canonical during the comparison window.
   - Run the two supervisors and observability timer for 48 hours; compare
     panel membership, closed timestamps, reason codes, row-count deltas,
     heartbeat freshness, request errors, clock offset, and database checks.
   - Choose one exact UTC-hour boundary shared by both hosts. During the final
     15 minutes before that boundary, run
     `python -B scripts/prepare_vps_staging_host_proposal.py --role
     LOCAL_CANONICAL --window-start <UTC>` locally and the same command with
     `--role VPS_NON_CANONICAL` on the VPS. Transfer the VPS proposal to the
     configured local proposal path, then run
     `python -B scripts/prepare_vps_staging_pair_plan.py` within two minutes.
   - Only `READY_FOR_START_ATTESTATION_REVIEW` proves distinct host IDs, the
     exact same clean revision/window, fresh runtime proposals, and false
     mutation/order authority. It does not itself authorize or write either
     start attestation. Copy this exact hash-bound pair plan to both hosts.
     The VPS proposal additionally requires a fresh exact-revision
     `READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW` report and carries its
     SHA-256 into the paired plan; the local proposal cannot substitute for it.
   - Then, still during the final 15 minutes, run
     `python -B scripts/start_vps_staging_window.py --role LOCAL_CANONICAL
     --window-start <UTC>` locally and the same command with
     `--role VPS_NON_CANONICAL` on the VPS. Both hosts must be clean at the
     exact same `main == origin/main` revision. This creates an immutable start
     attestation and appends its hash-bound event to the role-specific ledger;
     it does not start, stop, or reconfigure a service. The start command now
     refuses any role, host ID, revision, or UTC boundary not pinned by the
     shared pair plan.
   - The start record freezes supervisor/child PIDs, restart counts, request
     counters, data watermarks, role, host, revision, and false order authority.
     Do not overwrite an existing start record. A PID/restart change or counter
     regression during the window invalidates that comparison rather than
     silently resetting its error history.
   - After 48 complete
     hours, run the exporter on each host with the same start/end values:
     `python -B scripts/export_vps_staging_evidence.py --role LOCAL_CANONICAL
     --window-start <UTC> --window-end <UTC>` locally and the same command with
     `--role VPS_NON_CANONICAL` on the VPS. Host IDs default to the OS hostname
     and may be supplied explicitly with `--host-id`; it must exactly match the
     ID frozen at window start.
   - The exporter opens both SQLite databases read-only, binds HTF rows to the
     frozen cohort and `1h` timeframe, requires exact universe membership and
     native `LIVE` provenance, validates current heartbeats/backups/databases,
     and atomically writes the role-specific evidence file. A missing,
     duplicate, recovered, stale, unsafe, or continuity-invalid input writes
     `EVIDENCE_EXPORT_BLOCKED`; it must not be repaired or relabeled.
   - Materialize local and VPS evidence using the frozen evidence schema, then
     run `python -B scripts/run_vps_staging_comparison.py`. Only
     `READY_FOR_CUTOVER_REVIEW` means the exact 48 hourly HTF/strategy and 576
     five-minute derivative semantic digests matched with native-LIVE
     provenance. It still grants no cutover authority.
4. **Fail-closed cutover**
   - Stop both local Windows supervisors through their project-owned restart/
     stop procedure; never kill only the parent process.
   - Create and verify final local SQLite backups, then record their hashes and
     watermarks.
   - Stop staging VPS services, replace staging databases with the final
     verified copies, and start derivatives first, Forward Shadow second, and
     observability last.
   - A migration is successful only after fresh native VPS panels appear. A
     copied or recovered panel is not relabeled `LIVE`.
5. **Post-cutover acceptance**
   - Require fresh supervisor and child heartbeats, exact 100-symbol HTF
     membership, current derivative eligibility, `quick_check=ok`, verified
     backups, zero unresolved gaps, no 418/429 burst, acceptable clock offset,
     and all order-authority flags false.
   - Keep the local copy stopped but recoverable until at least seven complete
     VPS days and one restore drill pass.
6. **Rollback**
   - Stop all VPS units as one control group.
   - Preserve the VPS databases and manifests; never merge two divergent
     SQLite files by copying rows ad hoc.
   - Restore the last verified canonical local backup and restart the Windows
     tasks through project-owned scripts.
   - Record the VPS interval as an attributed operational incident/gap. Never
     synthesize missing OI, funding, volume, or depth.

## Backup and monitoring boundary

Local verified backups protect against database corruption but not total VPS
loss. Before canonical cutover, configure an encrypted off-host daily copy of
the verified backup manifests and databases, retention, a restore probe, disk
usage alarms, and an external dead-man check. The external monitor must observe
the host from outside the VPS; a timer on the same VPS cannot detect total host
failure.

No service in this package submits orders. Any future demo/live service needs a
separate user-reviewed authority change and is outside this runbook.
