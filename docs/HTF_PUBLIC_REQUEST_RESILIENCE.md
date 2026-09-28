# HTF Public-Request Resilience Contract

Status: **FROZEN, TESTED, NOT DEPLOYED**
Policy: `htf-public-request-resilience-v1`

## Why this checkpoint exists

The user's earlier risk audit explicitly identified API rate-limit exhaustion,
HTTP 429/418 bans, and a 100-symbol reconnect storm. This is tracked as
`OPS-03`. The running HTF collector previously exposed truthful request
telemetry but had no shared request budget or retry policy. This checkpoint
freezes and tests that missing behavior before changing the deployed process.

Binance's current USD-M documentation says request weight is IP-based, requires
clients to back off after HTTP 429, and warns that repeated violations can
produce an HTTP 418 ban lasting from two minutes to three days. Endpoint weight
rules are therefore version-sensitive venue facts, not strategy constants.

Primary references (checked 2026-09-28):

- <https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info>
- <https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/market-data/rest-api/Kline-Candlestick-Data>

## Frozen public-data contract

- Scope is idempotent Binance USD-M public market-data `GET` traffic only.
- HTF receives a process-local budget of 600 request weight per rolling minute.
  The derivatives sidecar independently uses 600. Their combined configured
  ceiling is 1,200, retaining 50% headroom against the documented 2,400 IP
  limit because other same-IP use is not centrally observable.
- Kline weight is computed from the requested `limit`: 1 below 100, 2 from
  100-499, 5 from 500-1,000, and 10 above 1,000 through 1,500.
- Public GET failures have at most three attempts. Local exponential backoff is
  1s, 2s, then terminal, with deterministic injected jitter bounded at 250ms.
- A valid 429 `Retry-After` is a floor, never shortened by local backoff.
- HTTP 418 never receives an immediate retry. It opens a fail-closed circuit
  for the venue delay, or a conservative two-minute default when absent.
- A `Retry-After` beyond the registered three-day bound is not truncated into
  a retry. It opens the bounded circuit and requires visible operational review.
- Non-transient 4xx responses are terminal. Network, 408, 429, and 5xx public
  reads may use the bounded retry policy.
- Recovery work is a 100-symbol bounded, deduplicated FIFO. One symbol is
  released at a time. Overflow raises visibly; it never silently discards a
  symbol or weakens the cohort.

## Synthetic evidence

`tests/unit/test_public_request_resilience.py` proves:

- the normal 100-symbol warm-up consumes 200 registered kline weight and keeps
  all symbols;
- a boundary burst waits for the rolling window rather than exceeding it;
- 429 honors `Retry-After` and attempt exhaustion is terminal;
- network retries have deterministic bounded exponential delays;
- 418 opens and later releases a fail-closed circuit;
- excessive `Retry-After` cannot create a hammering loop;
- duplicate 100-symbol reconnect submissions recover exactly once in FIFO
  order; and
- queue overflow is observable rather than a silent loss of opportunity supply.

## Authority and remaining gate

The checked-in config says `FROZEN_NOT_DEPLOYED`. The module is not imported by
the running HTF client, so runtime telemetry must continue to report retry
policy `NONE` and rate budget `NOT_CONFIGURED`. No strategy, portfolio,
execution, Telegram, restart, account, or order behavior changes here.

The next gate is adapter integration: bind route weights, budget, circuit, and
retry outcomes to the existing atomic telemetry; exercise adapter-level fault
tests; then perform one controlled supervisor deployment and verify that the
100-symbol panel remains complete. Account/order rate limits remain a separate
mandatory demo/live gate.
