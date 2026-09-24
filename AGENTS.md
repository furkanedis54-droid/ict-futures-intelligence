# AGENTS.md — Project Constitution for Coding Agents

These rules apply to the entire repository.

## Continuity and lead-architect role

- At the start of every new terminal/session, read
  `docs/PROJECT_ARCHITECT_MEMORY.md` and `docs/RESTART_HANDOFF.md` before
  planning or changing code. Then verify current Git and runtime state; stored
  PIDs and health snapshots are historical evidence, not current truth.
- The user has designated the primary coding agent as the project's lead
  architect and trading-research steward. Preserve the research constitution,
  make evidence-based recommendations, keep the active phase ordered, and
  update the persistent memory/handoff after every material checkpoint.
- This role grants responsibility, not permission to claim profitability,
  override evidence gates, enable live orders, or change the baseline without
  explicit user review.

## Mission and scope

- This is not an indicator bot. Model a professional trader's opportunity-development and decision process.
- ICT is the primary strategic framework. Other modules contextualize, confirm, weaken, rank, veto, or execute ICT/playbook candidates; they do not silently become competing strategies.
- Personal reliability comes first. SaaS, auth, billing, subscriptions, tenants, public monetized APIs, and marketing are out of scope until the user explicitly starts a SaaS phase.
- Follow `docs/ROADMAP.md`. Do not pull later-phase complexity into the current phase.
- Prefer the simplest design that preserves correctness, causality, testability, explainability, and future extension.

## Non-negotiable trading rules

- No lookahead, repainting, future leakage, or use of final extrema before confirmation.
- `WAIT != NO_TRADE`. `NO_TRADE` is a valid outcome. Do not force opportunities.
- Do not optimize for trade count or win rate alone. Monitor frequency as a health metric and optimize robust risk-adjusted expectancy.
- Preserve a viable opportunity supply without forcing trades. A strategy that
  is too rare to evaluate or deploy cannot be the primary engine; a saturated,
  duplicate, or cost-dominated funnel is not improved merely by being active.
- Keep hard gates minimal and identity/safety based. Supportive evidence normally changes quality/context, not eligibility.
- Every rejection must have attributable reason codes and stage information.
- Preserve rejected candidates for shadow evaluation and near-miss analysis without changing production decisions with future information.
- Backtest, paper, and live must share strategy/domain logic. Adapters may differ; decisions may not.
- Risk may veto strategy. Portfolio may veto risk-approved trades. Execution may veto otherwise valid plans. A later layer cannot override an earlier veto.
- Structural thesis invalidation defines stops; volatility is a sanity check, not an arbitrary stop generator.
- Setup quality is not win probability. Do not display probability until a sufficiently sized, out-of-sample calibrated model exists.

## Feature discipline

- No RSI, Stochastic RSI, Nadaraya-Watson, MACD, SuperTrend, Ichimoku, OBV, or arbitrary TradingView indicators in the core.
- Do not add any feature directly to production. Require hypothesis, experiment, ablation, out-of-sample validation, and an accept/reject decision.
- Group features by information family. Correlated features must not create artificial confidence through double counting.
- Ask which new question a feature answers: liquidity, structure, value, regime, participation, leverage crowding, relative strength, execution, invalidation, reward/risk, portfolio fit, or robust historical edge. Reject redundant information.

## Engineering rules

- Domain logic is pure, deterministic, timestamp-aware, and independent of exchange, database, UI, and API adapters.
- Use UTC internally. Timestamps identify event availability as well as market/event time where relevant.
- Closed-bar calculations consume only data available at the declared decision timestamp.
- Higher-timeframe features publish only when their source bar is closed.
- Contracts are typed, versioned where persisted, and explicit about units, venue, symbol, timeframe, provenance, and quality status.
- Configuration is versioned and validated. Do not hide strategy parameters in code.
- A reproducible run records code revision, dataset version, configs, universe, interval, execution assumptions, timezone rules, and seed.
- Decimal-sensitive exchange rules must not rely on unqualified binary floating-point comparisons.
- Do not modify unrelated modules. Preserve user changes and keep patches phase-scoped.
- Add tests with behavior: unit invariants, contract/schema tests, deterministic replay, timestamp boundary tests, and future-leak prefix tests.

## Architecture boundaries

- `domain`: shared vocabulary, immutable values, decisions, and invariants; no I/O.
- `data`: adapters, normalization, validation, versioning, and replay; no strategy decisions.
- `features`: causal measurements; no trade recommendation.
- `strategy`: ICT/playbook opportunity lifecycle and trade-plan proposals.
- `risk`, `portfolio`, `execution`: independent decisions with explicit veto/reason outputs.
- `backtest`: event orchestration and simulated execution using shared logic.
- `journal`: append-only facts, candidate funnel, decisions, rejects, near misses, and outcomes.

Dependencies point inward toward `domain`; strategy must not import concrete exchange/storage adapters. See `docs/ARCHITECTURE.md`.

## Definition of done for any change

- The change belongs to the active phase and maps to a documented contract/decision.
- Causality and data-availability assumptions are explicit and tested.
- Rejection/decision attribution remains observable.
- Tests are deterministic and do not require secrets or live trading.
- Documentation/config examples change when public behavior or a contract changes.
- No claim of edge, profitability, probability, or production readiness is made without the required evidence.
