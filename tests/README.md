# Tests

Phase 1 currently covers domain contracts and candle validation. Run with
`.venv\Scripts\python.exe -m pytest tests/unit` after installing pytest in the
project environment. Replay and future-leak prefix suites follow in later tasks.
See `docs/TESTING.md`.

The validator checks a single symbol/timeframe stream without modifying input.
It returns the first error, checking candle integrity before ordering and spacing.
Fixed durations use positive integers with `s`, `m`, `h`, `d`, or `w` suffixes;
calendar months are unsupported. Empty streams fail validation, while a single
candle has no spacing to check. `TIMESTAMP_GAP` includes missing, duplicate, and
short intervals. Full decision-time availability checks belong to the later
replay layer; this validator checks only `available_at >= event_time`.
