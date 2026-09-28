# HTF Public-Request Resilience Contract

Status: **ACTIVE, TESTED, DEPLOYED**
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

## Active public-data contract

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

## Deployment evidence and authority

The adapter now assigns explicit route weights, acquires the shared HTF budget
before every venue attempt, applies the bounded retry/circuit policy, and emits
schema-v2 atomic telemetry that separates attempts, retries, terminal failures,
circuit opens/rejections, and budget waits. Startup history bridges use the
bounded deduplicated FIFO one symbol at a time.

The focused adapter/policy/supervisor/warm-up suite passes 45 tests and the full
suite passes 776 tests. The controlled deployment on 2026-09-28 completed
100/100 warm-up with 10,000 recent candles and zero failures, recovered every
one of the 100 history bridges in serial order, then connected the 100-symbol
WebSocket. Runtime telemetry recorded 200/200 successful requests, configured
600-weight/minute policy, zero budget waits, zero 418/429/other HTTP/network/
parse/terminal failures, and no retry or circuit event.

This changes only public market-data request behavior. Strategy, portfolio,
execution, Telegram, restart, account, and order authority remain unchanged;
real-order submission is false. Account/order limits and staged account-state
recovery remain a separate mandatory demo/live gate. A natural post-deployment
H1 panel then completed at `2026-09-28T20:00:00Z` with 100/100 market rows,
100/100 strategy evaluations, no missing or bad status, fresh telemetry, and
real orders false. This closes the public-data deployment proof; it is not
permission to weaken any evidence gate.
