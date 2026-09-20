# Configuration Strategy

Configuration controls behavior; code defines validated mechanisms and invariants.

## Layers

1. Immutable checked-in defaults.
2. Named, versioned strategy/playbook/risk/execution profiles.
3. Run manifest selecting exact profile versions.
4. Local secrets/runtime endpoints outside version control.

Runtime precedence is explicit and the resolved non-secret configuration is persisted with every run. Environment variables are reserved for secrets and deployment endpoints, not hidden strategy parameters.

Planned namespaces under `configs/` are `data`, `features`, `strategy`, `risk`, `portfolio`, `execution`, and `runs`; only Phase 1 data/replay config is introduced initially.

Schemas reject unknown keys and invalid units/ranges. Safety-critical omissions fail closed. Config changes affecting outcomes produce a new version/hash. Serialization/library choice is deferred until Phase 1.

## Execution-cost feasibility settings

The shared risk veto accepts these explicit values:

| Setting | Default | Meaning |
| --- | ---: | --- |
| `commission_rate` | `0.0004` | Per-side notional commission assumption |
| `slippage_rate` | `0` | Per-side adverse slippage assumption |
| `max_stop_cost_r` | `1.0` | Veto when entry-plus-stop cost reaches this fraction of structural risk |
| `min_net_reward_r` | `1.0` | Minimum structural-target reward after entry/target costs |

Live CLI names the first two values `--assumed-commission-rate` and
`--assumed-slippage-pct`; backtest CLI uses `--commission-rate` and
`--slippage-pct`. The policy version is
`execution-cost-feasibility-v1`.

## Delivery shadow settings

EXP-0022 adds observation-only delivery settings. They cannot veto or alter a
Telegram message:

| Setting | Default | Meaning |
| --- | ---: | --- |
| `delivery_shadow_max_entry_distance_r` | `0.25` | Maximum untouched limit-entry distance classified as `ACTIONABLE` |
| `delivery_shadow_validity_hours` | `24` | Frozen opportunity lifetime used by the shadow lifecycle |

The live CLI exposes these as `--delivery-shadow-max-entry-distance-r` and
`--delivery-shadow-validity-hours`. The version is
`exp0022-delivery-shadow-v1`; changing either value requires a new version.
The same checked-in profile contains the frozen EXP-0021 HTF model and cost
parameters and is selected with `--htf-shadow-config`.

EXP-0022B expands collection capacity without changing that model. Its profile
is `configs/execution/exp0022b_delivery_shadow_60_v1.json`; the immutable
membership, registration metadata, causal 1H seed paths, bar counts, and hashes
live in `experiments/EXP-0022B-expanded-forward-cohort/manifest.json`. The 60
contracts were fixed before forward outcomes using active USDT-perpetual
status, at least 730 days of listing history, a stablecoin-base exclusion, and
registration-time 24-hour quote-volume rank. The original seven symbols remain
an explicit core subset. This current-contract cohort has survivorship and
one-day ranking limitations and is not valid evidence of historical portfolio
edge.

In `--htf-shadow-only` mode the runtime symbol list and order must exactly match
the configured preregistered universe. The seed manifest must also cover that
universe exactly and every dataset hash must match; otherwise startup fails
closed. All 60 portfolio entries deliberately remain in one conservative
shared-beta cluster until Step 21 can test measured dependence.

EXP-0022C nests that immutable 60-symbol core inside a separately registered
100-symbol cohort and adds 40 registration-time liquidity-ranked contracts.
Its profile is `configs/execution/exp0022c_delivery_shadow_100_v1.json`; seed
membership and hashes live in
`experiments/EXP-0022C-capacity-gated-forward-100/manifest.json`. The original
EXP-0022B manifest and datasets are not rewritten. All 100 symbols remain in
one conservative shared-beta cluster under
`portfolio_inventory_shadow_100_v1.json`; universe size grants no additional
risk or diversification assumption.

The 100-symbol profile enables no new strategy rule. A causal latest-bar FVG
prefilter avoids replaying the full model when a new entry candidate cannot
exist, while active opportunities still advance every hour. Indexed structure-
break and swing-sweep detectors preserve the reference outputs with lower
complexity. The measured all-symbol strategy scan is below the registered
40-second capacity boundary and the quote-age rule remains 60 seconds.

`configs/execution/exp0022b_delivery_shadow_60_v1.json` also enables
`portfolio_dependence_observation`. It journals closed 1H return facts under
`portfolio-dependence-observation-v1` with observation-only authority. This
telemetry does not replace `portfolio_inventory_shadow_60_v1.json`, change
cluster membership, or loosen any R limit.

The expanded collector writes dependence observations under cohort
`EXP-0022C-FORWARD-100-V1`. EXP-0028B applies the same 2,160-hour, three-window
readiness gate to all 100 symbols and separately requires later core-versus-
extension stability analysis. EXP-0028's original 60-symbol facts remain
attributable and are never relabeled as EXP-0028B observations.
Core-symbol return facts are append-only mirrored into both registered cohort
identities; extension-symbol facts belong only to EXP-0028B. This preserves a
continuous core panel and an independently queryable expanded panel.

On collector restart, each established cohort resumes from its latest persisted
1H return checkpoint. Contiguous closed bars present in the REST warm-up window
are replayed in timestamp order and explicitly stored as `RECOVERED`; they are
never relabeled as live observations and cannot schedule a historical quote.
The collector records the outage as a reconciliation gap. A gap older than the
warm-up window remains `UNRECOVERED` and is surfaced instead of being bridged.

`--htf-shadow-only` is an operational isolation switch, not a strategy
parameter. It disables startup notification replay, legacy PO3 signal scans,
legacy outcome mutation, Telegram dispatch, and unnecessary price-precision
discovery. The frozen HTF collector and append-only journal remain active.

The EXP-0022 profile also freezes observation-only market-delivery tolerances:

| Setting | Value | Meaning |
| --- | ---: | --- |
| `max_adverse_entry_drift_r` | `0.10` | Classify a later, worse market quote beyond 0.10R as `MISSED` |
| `max_confirmation_age_seconds` | `60` | Classify a delayed quote observation as `EXPIRED` |
| `min_live_rr` | `1.50` | Minimum RR recomputed from the fresh quote |

These labels have no Telegram, execution, or veto authority during shadow
collection. Continuous drift, live RR, confirmation age, and quote latency are
always persisted for later sensitivity analysis.

## Forward Shadow report

The local dashboard exposes a separate observation-only view at `/forward` and
its JSON contract at `/api/forward-shadow`. Both read the configured SQLite
journal and never write facts or call strategy, risk, portfolio, execution, or
Telegram authorities. The view refreshes every 30 seconds; no report setting
changes the frozen EXP-0022 policy.

Capture rates always include explicit numerators and denominators. Paper IOC
rates are per-order lifecycle-event occurrence rates, so a partially filled
order that is later canceled contributes to both categories. Cost-stress rows
remain separated by reference notional and multiplier, and incomplete visible
fills are excluded from expectancy, profit factor, and drawdown calculations.
Empty samples render missing performance as absent rather than zero.

Closed-bar gap recovery is always active in the live collector. On reconnect,
the runner compares each incoming candle with the last local candle, fetches
only closed REST bars, and replays a contiguous missing sequence before the new
live candle. Every detected gap remains visible in `collector_data_gaps` even
when all bars are recovered, because backfilled market history cannot recreate
the quote, depth, or latency observation that would have existed at the time.
