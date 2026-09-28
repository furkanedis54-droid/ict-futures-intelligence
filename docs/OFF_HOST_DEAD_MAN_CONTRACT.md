# Provider-Neutral Off-Host Dead-Man Contract

Status: **CONTRACT FROZEN; DEPLOYMENT UNPROVISIONED**

## Decision

The local supervisors cannot prove that their host, power, network, or disk is
still present. A later, explicitly approved deployment will therefore send one
minimal signed freshness message every 60 seconds to an independently hosted
receiver. Three minutes of receiver-observed silence opens one incident.

This checkpoint defines and tests the contract only. It does **not** provision
a receiver, select a vendor, transmit project data, create credentials, alter a
supervisor, restart a collector, or authorize paper/real orders. Until a real
receiver and failure drills pass, runtime telemetry must continue to report
`LOCAL_ONLY` and `OFF_HOST_DEAD_MAN_ABSENT`.

## Trust and failure boundary

The receiver must be outside the monitored machine and outside its immediate
power/network failure domain. Prefer a separate provider/account or an
independently powered notification path. A process, container, or second task
on the same host does not qualify.

The design detects missing delivery caused by host, power, network, supervisor,
or emitter loss. It does not prove correctness of strategy decisions and does
not protect against compromise of both the emitter and its signing secret.
Transport encryption remains mandatory even though messages are signed.

## Minimal signed envelope

The reference primitives are in `src/adapters/off_host_dead_man.py`. The payload
contains only:

- schema/contract version;
- stable emitter and collector-group identifiers;
- a durable, strictly increasing sequence;
- UTC emission and source-observation timestamps;
- `HEALTHY`, `DEGRADED`, or `UNSAFE` source status;
- a SHA-256 digest identifying the local evidence snapshot;
- the invariant `real_order_submission=false`.

Paths, PIDs, symbols, signals, positions, balances, API keys, venue credentials,
and raw health reports are forbidden by the exact-field validator. Canonical
JSON is authenticated with HMAC-SHA256. The envelope adds only `key_id`,
algorithm, and signature. TLS is still required in deployment.

## Secret boundary and rotation

- No secret or endpoint belongs in Git, config examples, logs, payloads, or
  health artifacts.
- The emitter receives a minimum 256-bit secret from a runtime secret store;
  the independent receiver obtains it through a separate administrative path.
- `key_id` identifies but never contains a secret. Rotation requires a bounded
  dual-key acceptance window at the receiver, a verified first delivery under
  the new key, then revocation of the old key.
- Signature failures are receiver security events and must not be retried as if
  they were ordinary network loss.

## Receiver state and deduplication

The receiver persists state independently of the monitored host:

`AWAITING_FIRST_DELIVERY -> HEALTHY/SOURCE_DEGRADED -> INCIDENT_OPEN -> RECOVERY_PENDING_ACK -> HEALTHY/SOURCE_DEGRADED`

- Invalid signatures, wrong identities, stale/future timestamps, unexpected
  fields, and non-increasing sequences fail closed.
- The incident identifier is deterministic from the last accepted delivery, so
  repeated silence checks update one incident instead of paging repeatedly.
- A recovered connection does not auto-close the incident. Two consecutive
  healthy deliveries are required, followed by explicit acknowledgment of the
  matching incident identifier.
- Source `DEGRADED`/`UNSAFE` is never rewritten as healthy. It is distinct from
  receiver-observed silence.
- The receiver's receipt time, not the emitter's claim alone, drives the
  three-minute silence timer.

## Delivery semantics

Delivery is at-least-once; receiver sequence checks make it idempotent. The
emitter must durably advance its sequence before sending and must not reuse a
sequence after restart. Network retries reuse the exact signed envelope. A new
health sample receives a new sequence. Backlog replay beyond the 120-second age
limit is rejected rather than presented as current liveness.

The external notification channel must not depend on the monitored host. Alert
delivery failures at the receiver are separate incidents. No receiver response
may change strategy, portfolio, execution, supervisor restart, or order state.

## Required deployment drills

All drills need timestamped receiver evidence and must pass before
`off_host_dead_man_configured` can become true:

1. valid delivery, signature verification, and durable sequence restart;
2. emitter process stop and alert within 180 seconds plus transport allowance;
3. host network isolation and full host/power shutdown;
4. invalid signature, wrong emitter, replay, stale payload, and future-clock
   rejection without closing an incident;
5. duplicate delivery and repeated silence evaluation without duplicate pages;
6. receiver restart with incident/state persistence intact;
7. two-message recovery followed by explicit matching acknowledgment;
8. signing-key rotation and revocation;
9. notification-channel failure and escalation-path verification.

## Promotion gate

The contract becomes deployed evidence only after the user approves a concrete
receiver, failure domain, endpoint, secret store, notification owner, retention
policy, and any operating cost. Then implementation must pass the drills above
and a continuous observation window. Contract completion alone does not close
`OPS-01`/`OPS-02`, does not prove strategy edge, and does not authorize live
trading.
