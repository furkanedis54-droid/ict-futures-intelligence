# Risk-to-Control Traceability

Status: **ACTIVE GOVERNANCE MAP**
Audit date: **2026-09-28 (Europe/Istanbul)**

This document maps every material risk in `docs/RISK_REGISTER.md` to its
current control state, evidence requirement, and remaining gap. It is a
governance inventory, not evidence that a strategy has edge or that live
trading is authorized.

## Status vocabulary

- `IMPLEMENTED_MONITORED`: a concrete control exists and is exercised by
  deterministic tests, persisted evidence, or active runtime monitoring.
- `PARTIAL_ACTIVE`: useful controls exist, but a named residual operational
  gap remains.
- `DEFERRED_NAMED_GATE`: the control belongs to a later evidence or execution
  gate and must not be pulled into production early.

## Traceability matrix

| Risk | State | Present control / evidence | Residual gap and named gate |
|---|---|---|---|
| `DATA-01` Survivorship bias | `DEFERRED_NAMED_GATE` | Frozen universes, cohort manifests, symbol-selection evidence and provenance prevent silent universe drift in current experiments. | Historical cross-sectional claims require a point-in-time universe including delistings. Must be resolved before any broad historical universe edge claim. |
| `DATA-02` Bad ticks and extreme wicks | `IMPLEMENTED_MONITORED` | Raw-bar provenance, deterministic replay and RA-02 wick-anomaly diagnostics preserve and expose suspicious observations without outcome-aware deletion. | External venue corroboration remains useful for high-impact anomalies before live execution. |
| `COST-01` Funding drag | `IMPLEMENTED_MONITORED` | Timestamped funding observations, strict availability semantics, cost-stress scenarios, and EXP-0040/0042 funding cohorts make funding an explicit evidence family. | Realized forward holding-period funding must still be reconciled against paper/demo fills. |
| `PORT-01` Correlation shock | `DEFERRED_NAMED_GATE` | Static exposure caps, portfolio veto attribution and candidate preservation prevent unrestricted correlated stacking in the current design. | Rolling correlation/beta, crisis-correlation caps and concentration stress require sufficient forward data before shared live capital. |
| `GOV-01` Human intervention and rule drift | `PARTIAL_ACTIVE` | Frozen protocols, write-once manifests, trial ledger, decision records, persistent architect memory and explicit user review prevent silent baseline changes. | A formal live-era cooling-off, rollback and emergency-change procedure is required before production authority. |
| `OPS-01` Silent failure and disk growth | `PARTIAL_ACTIVE` | Strategy/sidecar heartbeats, freshness states, gap ledgers, failure events, restart supervisors, backups, disk checks, persisted readiness reports, extended-soak stream/process telemetry, and a tested provider-neutral signed dead-man/incident contract actively cover the local and design layers. | Off-host dead-man deployment remains explicitly `LOCAL_ONLY`; an independent receiver, credentials, notification ownership, and real failure drills are required before unattended capital exposure. |
| `EXEC-01` Queue position and partial fills | `DEFERRED_NAMED_GATE` | Visible-depth capacity, IOC-style paper fills, partial-fill contracts and fill attribution avoid treating a price touch as a guaranteed full fill. | Resting-order queue-position replay and exit-order queue modeling are required before passive execution claims. |
| `MODEL-01` Regime shift and non-stationarity | `DEFERRED_NAMED_GATE` | Abstention, regime diagnostics, OOS protocols, forward checkpoints and decay-policy research keep regime claims outcome-gated. | Walk-forward stability, calibrated drift thresholds and pause semantics are required before scaling capital. |
| `EXEC-02` Backtest-to-live friction gap | `DEFERRED_NAMED_GATE` | Quote/depth capture, paper execution, cost stress, adverse-excursion and liquidity-target evidence measure several friction channels. | Latency, slippage and fill-weighted demo reconciliation must pass before any live-readiness claim. |
| `RESEARCH-01` Multiple testing and design bias | `IMPLEMENTED_MONITORED` | Hypothesis manifests, frozen splits, outcome-blind geometry stages, trial ledger, prefix tests and held-out protocols make the search process auditable. | The discipline must be repeated for every new feature family and playbook; no inherited approval is allowed. |
| `ARCH-01` Multi-playbook collision | `DEFERRED_NAMED_GATE` | Typed playbook identity, ordered risk/portfolio/execution vetoes and shared immutable contracts define separation boundaries. | Interaction matrix MI-20 and cross-playbook capital arbitration must pass before simultaneous shared-capital activation. |
| `MICRO-01` Adverse selection and toxic fills | `DEFERRED_NAMED_GATE` | Fill/depth facts and adverse-excursion fields preserve the inputs needed for later diagnosis. | Post-fill markout and toxic-flow attribution must be validated before maker-only or TWAP routing. |
| `MICRO-02` Flash crash and order-book vacuum | `DEFERRED_NAMED_GATE` | Exposure caps, stale-data vetoes, depth capture and emergency-state contracts bound part of the failure surface. | Synthetic vacuum/reconnect scenarios, cancel/replace behavior and venue stop semantics must pass before live authority. |
| `STAT-01` Degrees-of-freedom collapse | `IMPLEMENTED_MONITORED` | Funnel attrition, effective sample size, concentration, family-level trials, uncertainty labels and explicit 30/50/150-200 evidence gates expose fragile scarcity. | Sample sufficiency remains a continuing gate; feature count may not outrun independent evidence. |
| `CAPITAL-01` Liquidation and collateral cascade | `DEFERRED_NAMED_GATE` | Real orders remain disabled; risk and portfolio layers cannot be overridden by execution. | Isolated/cross-margin semantics, collateral stress and liquidation-distance checks are mandatory before demo-to-live review. |
| `CAPITAL-02` Rebalancing and compounding drag | `DEFERRED_NAMED_GATE` | Current research uses explicit fixed risk units and cost assumptions rather than claiming compounding benefits. | Fractional sizing, turnover drag and drawdown de-risking require positive forward edge and a separate scaling experiment. |
| `OPS-02` Long-run process degradation | `PARTIAL_ACTIVE` | Process/data freshness, database lock handling, SQLite integrity, atomic persistence, recovery, backups, OS RSS/handle sampling, availability-based stream age, coarse clock telemetry, append-only samples, a frozen 24-hour trend checkpoint, the provider-neutral receiver contract, and spawn-bound HTF public-request/clock telemetry cover local failure modes and the external-observer boundary. | The real trend gate is still collecting; precise venue-time reconciliation and a deployed/drilled off-host observer remain required. |
| `EXT-01` Exchange, regulatory and counterparty change | `DEFERRED_NAMED_GATE` | Venue provenance is explicit and no live authority exists. | Venue diversification, custody exposure, jurisdiction review and withdrawal/incident runbooks are required before material live capital. |
| `CAUSAL-01` Indicator lookahead and availability leakage | `IMPLEMENTED_MONITORED` | Closed-bar publication, event-availability timestamps, higher-timeframe closure rules, deterministic prefix tests and provenance enforce causal computation. | Every new playbook/feature must receive its own boundary and future-prefix tests. |
| `OPS-03` Rate-limit and reconnect storm | `PARTIAL_ACTIVE` | The derivatives sidecar has a shared weighted request budget and request telemetry. HTF records its true public REST behavior; `htf-public-request-resilience-v1` now freezes a conservative 600-weight/minute public-data budget, bounded jittered retry/`Retry-After` semantics, 418 circuit breaking, and a deduplicated serial 100-symbol recovery queue. Synthetic 429/418/network/budget/reconnect-storm tests pass, while the config truthfully remains `FROZEN_NOT_DEPLOYED`. | Bind the frozen HTF policy to the adapter and atomic telemetry, pass adapter-level faults, and verify a controlled 100-symbol deployment. Account/order budgets and staged account recovery remain mandatory separate demo/live gates. |
| `TIME-01` Session/DST drift | `IMPLEMENTED_MONITORED` | UTC storage plus IANA timezone conversion and London winter/summer boundary tests make session availability explicit. | New York transitions and venue-specific session calendars must be added before those sessions become eligible inputs. |
| `EXEC-03` Last/mark/index trigger mismatch | `DEFERRED_NAMED_GATE` | L1 observations preserve price context and live orders remain disabled, preventing an untested trigger assumption from reaching capital. | A venue-specific `workingType` matrix and last/mark/index divergence replay are required before demo/live stop validation. |

## Reconciliation

- `IMPLEMENTED_MONITORED`: **6** risks.
- `PARTIAL_ACTIVE`: **4** risks.
- `DEFERRED_NAMED_GATE`: **12** risks.
- Unowned or silently ignored risks: **0**.

The highest active operational priorities are the residuals under `OPS-01`,
`OPS-02`, and `OPS-03`: independent off-host dead-man monitoring, accumulated
soak evidence, precise venue-time/HTF request telemetry, and order-era recovery
throttling.
They improve observability and survivability; they do not authorize live
orders or alter strategy decisions.

## Audit discipline

1. Update this map whenever a risk changes state or a material control lands.
2. Link the exact test, report, or persisted runtime artifact before marking a
   risk `IMPLEMENTED_MONITORED`.
3. A deferred risk may move forward only at its named gate; urgency alone is
   not evidence.
4. No operational control substitutes for the forward edge gates: at least 30
   genuine confirmations for operational quality, 50 closed forward trades
   for the first edge review, and a larger multi-regime sample before capital
   scaling.
