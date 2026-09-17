# ADR-0002: Separate event time from availability time

- Status: Accepted
- Date: 2026-09-17

## Decision

Market facts carry `event_time` or interval boundaries plus `available_at`. Decisions consume only facts whose `available_at <= decision_time`. UTC is canonical; session/calendar definitions are versioned.

Adapters and datasets must document availability assumptions. Replay can model delay and corrections without hiding lookahead.
