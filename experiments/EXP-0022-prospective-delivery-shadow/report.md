# EXP-0022 - Prospective Delivery Shadow

Status: **COLLECTING — NO HTF PROSPECTIVE RESULT YET**

The protocol and append-only collector are installed. For every newly
dispatched live signal, the collector starts a Binance USD-M quote request in
parallel with Telegram delivery, classifies the frozen plan through the
delivery lifecycle, and records detection latency, quote latency, current
price, signed entry distance in R, stage, reason code, setup type, entry policy,
and policy version.

These observations are shadow-only. A missing quote, database error, or
unfavourable lifecycle label cannot suppress, delay, or rewrite the existing
Telegram decision.

The current live runner still produces the legacy strategy. Those observations
may verify the delivery plumbing, but they do not count as forward evidence for
the EXP-0021 HTF market-confirmation model.

The frozen EXP-0021 model now also runs as a separate shadow pipeline over
closed hourly data. It writes idempotent `ARMED`, confirmation, cost-rejection,
invalidation, and expiry events to `htf_shadow_events`; it never calls the
Telegram notifier. Only candidates created on the newest closed hourly bar are
admitted. After restart, a prior candidate is restored only when its journal
history contains `ARMED` and no terminal event, preventing warm-up history from
entering the prospective sample.

Its analytical history is independent of the 500-bar production display
buffer. The seven-symbol universe is seeded from the hash-verified EXP-0014 1H
datasets and then extended with newly closed live bars. A missing or mismatched
seed disables useful HTF accumulation for that symbol but cannot affect the
legacy live strategy or Telegram delivery.

The first operational HTF report is due after 30 matching forward
confirmations; an edge review requires at least 50 closed matching trades.

## Operational mode

The runner now exposes `--htf-shadow-only`. In this mode the legacy PO3/limit
strategy, its outcome checker, startup notification replay, Telegram dispatch,
and exchange precision lookup are bypassed. Only closed-bar ingestion, the
frozen HTF pipeline, and append-only shadow journaling run. Normal live mode is
unchanged.

Recommended seven-symbol collector command:

```powershell
& '.\.venv\Scripts\python.exe' -m src.cli.live_runner `
  --symbols BTCUSDT ETHUSDT BNBUSDT SOLUSDT XRPUSDT DOGEUSDT ADAUSDT `
  --interval 1h `
  --htf-shadow-only
```

## Fresh confirmation quote

Every newly confirmed HTF market candidate now schedules an independent
Binance USD-M price request. The resulting immutable record contains modeled
entry, fresh quote, adverse drift in R, live RR, confirmation age, quote
latency, lifecycle stage, and reason code. Quote capture runs asynchronously;
failure cannot undo the confirmation event or invoke Telegram/execution.

The pre-registered observation labels use 0.10R maximum adverse drift, 60
seconds maximum confirmation age, and 1.50 minimum live RR. No forward quote
observations have yet been summarized, so this is infrastructure rather than a
feasibility result.

## Prospective outcome tracking

An `ACTIONABLE` fresh-quote assessment now opens an immutable hypothetical
trade at the observed quote, never at the earlier modeled candle close. Each
later closed 1H candle appends an observation with cumulative MFE and MAE.
Structural stop and target exits include both entry and exit commission in net
R. If the same 1H candle touches both stop and target, the outcome is attributed
as `SAME_BAR_STOP_TARGET_AMBIGUITY` and conservatively realized as a stop.

Open shadow positions are restored from journal facts after restart. Terminal
positions cannot reopen, and repeated processing of the same candle is
idempotent. No real order, Telegram message, breakeven rule, partial exit, or
intrabar path assumption is introduced.
