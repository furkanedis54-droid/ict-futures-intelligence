# Signal Delivery Lifecycle

Status: **domain contract implemented; live Telegram wiring pending**.

Telegram is a delivery adapter, not a strategy or fill engine. A setup may be
valid while a manual entry is no longer executable. Those facts must never be
collapsed into one “signal sent” state.

## States and notification meaning

| State | Meaning | Telegram behavior |
| --- | --- | --- |
| `WATCHLIST` | HTF context is forming; no entry permission | Early preparation message only |
| `ARMED` | Setup confirmed; waiting for an acceptable retracement | Show zone and invalidation; say “wait” |
| `ACTIONABLE` | Untouched entry is currently executable | Send trade-plan message |
| `MISSED` | Entry traded before assessment/delivery | Do not send an entry instruction; record “do not chase” |
| `INVALIDATED` | Structural stop was touched before entry | Cancel and attribute invalidation |
| `EXPIRED` | Validity window elapsed untouched | Cancel and attribute expiry |

## Required message evidence

- setup creation and dispatch timestamps in UTC plus display timezone;
- current quote, entry and signed entry distance in R;
- structural invalidation and external-liquidity target;
- `valid_until`, policy version, stage and reason code;
- explicit limit-order semantics and “do not chase” language;
- detection, classification and delivery latency recorded separately.

## Causal ordering

At assessment time the policy consumes only candles with
`available_at <= evaluated_at`. Structural invalidation has priority over an
entry touch. A past entry touch is `MISSED`; it is never retroactively treated
as a manual fill. An untouched plan beyond the configured distance remains
`ARMED`, not `NO_TRADE`. Future suffixes cannot revise an earlier assessment.

The live adapter must eventually perform this assessment immediately before
dispatch using a fresh venue quote. Until that wiring and its shadow audit are
complete, the existing Telegram path remains the frozen 15m branch and is not
evidence that HTF signals are actionable.

## Current adapter audit

The current legacy live runner emits a signal only after a candle closes, and
the Telegram formatter labels every emitted plan as `LIMIT`. It has no path
that can produce a market-entry message and it does not yet call the delivery
lifecycle immediately before dispatch. Therefore seeing only limit messages is
expected; receiving a plan after its entry was already traded is a genuine
delivery-classification gap, not proof that market orders should be used for
every setup.

EXP-0021 introduces a separate research-only market policy: the strong 4H
setup first becomes `ARMED`; a later 1H candle must touch the frozen entry and
close back in the thesis direction; structural invalidation has priority; RR
and cost feasibility are checked again; only then may its close be modeled as
a market entry. A live implementation must additionally reject stale dispatch
quotes as `MISSED` and record latency. It must not silently convert an old
limit plan into a chased market order.
