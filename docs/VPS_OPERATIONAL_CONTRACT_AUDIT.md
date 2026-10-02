# VPS Operational Contract Audit

Status: **PASS — read-only static contract audit**

This audit covers the prepared chain from staging installation planning through
the 48-hour local/VPS evidence comparison. It grants no installation, service,
migration, cutover, strategy, paper-order, or real-order authority.

## Audited chain

1. Host admission and hash-pinned install plan.
2. Prepared-only installation command checklist.
3. Read-only post-install unit/hash/systemd attestation.
4. Prepared-only activation and reverse-order rollback review.
5. Read-only post-activation service/runtime/database health.
6. Paired local/VPS proposal and immutable start attestations.
7. Native-LIVE-only 48-hour evidence export and comparison.

The executable audit is `scripts/run_vps_operational_contract_audit.py`. It
checks nine versioned policies as one graph: artifact paths, policy identities,
unit membership, activation/rollback order, database paths, universe sizes,
48-hour interval math, evidence/comparison paths, and every false authority
boundary.

## Defects found and closed

- The VPS host proposal previously required fresh runtime heartbeats but did
  not consume the post-activation health report. A healthy-looking VPS proposal
  could therefore bypass the installation/activation proof chain. VPS
  proposals now require a fresh, exact-revision post-activation report, retain
  its file SHA-256, and the paired plan carries that hash into start review.
  The local canonical proposal explicitly marks this VPS-only proof as not
  applicable.
- `systemctl show NeedDaemonReload` previously treated an empty successful
  response like `no`. The collector now accepts only explicit `yes` or `no`;
  command failure or any other output becomes unknown and blocks attestation.
- Pair validation now independently rechecks the projected health age and exact
  readiness-key set rather than trusting a precomputed `safe` flag.

## Current proof

The real static audit passes all 13 cross-contract checks with zero blockers.
The full deterministic suite passes 1,078 tests with deprecation warnings
treated as errors.
This does not mean a VPS has been installed or accepted. Windows remains the
canonical collector, real orders remain disabled, and every future mutating
operation still needs the documented prerequisites and explicit user approval.

No further offline VPS orchestration layer should be added before a real VPS
exists or new operational evidence reveals a concrete gap.
