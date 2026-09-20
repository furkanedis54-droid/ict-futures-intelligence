# EXP-0029 Definitions

This is a deterministic contract audit, not a messaging or trading trial.

- `EARLY`: one preparation notice for either `WATCHLIST` or `ARMED`; never an
  entry instruction.
- `ACTIONABLE`: the sole phase allowed to describe an executable entry.
- `TERMINAL`: `MISSED`, `INVALIDATED`, or `EXPIRED`; never reopens.
- `SHADOW_ONLY`: the projection is recorded/evaluated but not sent externally.
- `SEND_EXTERNAL`: possible only after both authorization gates pass; this
  experiment never exercises an external adapter.
- `SUPPRESS`: duplicate, unannounced terminal, or post-terminal projection.

The operational gate is inherited from Step 15: at least 30 genuine forward
confirmations and at least 90% quote capture. Passing that gate alone still
does not enable Telegram; mutation must be separately and explicitly enabled.
