# Testing Strategy

## Test pyramid

- Unit/property tests: invariants, timestamp boundaries, precision, causality, state transitions.
- Contract tests: schema evolution, normalization, storage round trips, reason-code completeness.
- Integration tests: deterministic ingest → validate → store → replay; later candidate → authorities → journal.
- Golden replay tests: small versioned fixtures with expected ordering and decisions.
- Mode-parity tests: identical inputs/config yield identical strategy decisions across modes.

## Future-leak automation

For `N + K` events, compute outputs through `N`, then recompute using only the `N` prefix. All outputs available within the prefix must match exactly. Repeat over cut points, timeframes, session/HTF boundaries, and stateful features. Fail on changed values, timestamps, states, or evidence.

Also test that incomplete HTF candles cannot affect closed output; delayed/out-of-order records obey policy; swing labels appear only at confirmation; corrections do not mutate pinned replay; and identical data/config/seed yields canonical-equivalent results.

Phase 1 tests data contracts and replay only; it does not invent ICT assertions before definitions exist.
