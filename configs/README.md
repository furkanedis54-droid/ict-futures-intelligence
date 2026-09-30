# Configuration

`operations/derivatives_sidecar_v1.json` configures the isolated public-market-
data recorder used to build the derivative-crowding research dataset. Its
authority flags must remain false, and its database/lock must remain separate
from the active HTF Shadow runtime. Its recovery scan is UTC-floored at the
frozen forward epoch and bounded to Binance's 30-day OI horizon. It repairs at
most one older missed 5m kline/OI target per cycle as `RECOVERED`; the newest
closed target is reserved for the normal live cycle. This permits rate-safe
recovery after a long sleep/power outage without inventing pre-epoch history.

`operations/derivatives_sidecar_supervisor_v1.json` configures the independent
sidecar liveness supervisor. It may restart only the exact sidecar command and
must never share the HTF supervisor lock, heartbeat, logs, or task identity.
It also runs the read-only readiness checkpoint every 15 minutes and appends a
bounded summary to its existing durable event journal; readiness failure never
grants authority or directly restarts a healthy collector.

Both supervisor configs also freeze observation-only extended-soak thresholds
for child RSS, handles/file descriptors, data-flow age, and coarse clock drift.
The derivatives supervisor additionally projects request/rejection telemetry
from its public REST child. These warnings are visible facts and do not alter
the existing restart policy. `off_host_dead_man_configured` remains false until
an independently hosted observer is explicitly provisioned and tested.
The HTF supervisor additionally pins an ignored atomic public-request telemetry
snapshot path. The collector records cumulative public REST success/failure
counters and coarse HTTP-Date clock evidence there; the supervisor accepts it
only from the current spawn's inherited launch identity while retaining the
actual worker PID. This observation does not add retries,
throttling, restart authority, or order authority.

`operations/operational_soak_trend_v1.json` freezes the read-only 24-hour trend
gate over those append-only samples: minimum count/span, maximum attestation
gap, same-process deltas, restart evidence, RSS/handle growth, request-counter
increments, and clock-offset limits. Collection is not an edge gate and a
warning cannot restart a process or submit an order.

`operations/off_host_dead_man_v1.json` freezes the provider-neutral off-host
delivery policy without provisioning it. Endpoint, key ID, and secret reference
remain null; the checked-in contract has no credentials, network side effects,
restart authority, or order authority. `docs/OFF_HOST_DEAD_MAN_CONTRACT.md`
defines the independent-receiver, signing, replay, incident-deduplication,
recovery-acknowledgment, and failure-drill requirements.

`operations/derivatives_sidecar_readiness_v1.json` freezes the read-only
operational epoch and the 24-hour, 8,653-panel OI, 91-raw-funding, heartbeat, backup, and
disk-safety thresholds used by `scripts/run_derivatives_sidecar_checkpoint.py`.
It also pins the durable supervisor event journal and maximum attestation gap.
It has no strategy, annotation, Telegram, paper-order, or real-order authority.

`strategy/strategy_portfolio_registry_v1.json` is the machine-readable,
observation-only champion/challenger ledger. It preserves one incumbent
`CHAMPION`, at most one active `CHALLENGER` per playbook family, and the visible
history of retired candidates. `CHAMPION` means incumbent baseline only; it is
not an edge or profitability claim. The registry has no strategy, promotion,
paper-order, or real-order authority and is projected into the forward
checkpoint bundle for fail-closed governance inspection.

Only versioned, non-secret configuration belongs here. Concrete Phase 1 files follow the configuration-format decision. See `docs/CONFIGURATION.md`.
