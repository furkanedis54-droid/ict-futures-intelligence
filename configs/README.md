# Configuration

`operations/derivatives_sidecar_v1.json` configures the isolated public-market-
data recorder used to build the derivative-crowding research dataset. Its
authority flags must remain false, and its database/lock must remain separate
from the active HTF Shadow runtime. Its bounded recovery window may repair only
older missed 5m kline/OI targets as `RECOVERED`; the newest closed target is
reserved for the normal live cycle.

`operations/derivatives_sidecar_supervisor_v1.json` configures the independent
sidecar liveness supervisor. It may restart only the exact sidecar command and
must never share the HTF supervisor lock, heartbeat, logs, or task identity.

`operations/derivatives_sidecar_readiness_v1.json` freezes the read-only
operational epoch and the 24-hour, 30-day, 90-funding, heartbeat, backup, and
disk-safety thresholds used by `scripts/run_derivatives_sidecar_checkpoint.py`.
It also pins the durable supervisor event journal and maximum attestation gap.
It has no strategy, annotation, Telegram, paper-order, or real-order authority.

Only versioned, non-secret configuration belongs here. Concrete Phase 1 files follow the configuration-format decision. See `docs/CONFIGURATION.md`.
