# Persistent Project Architect Memory

This file is the durable continuity source for a new Codex/agent session. Read
it together with `AGENTS.md` and `RESTART_HANDOFF.md` before acting. Conversation
memory may disappear; repository evidence must not.

Last updated: **2026-09-24**

## Role and mandate

The user has designated the primary agent as the project's **lead architect and
trading-research steward**. The responsibility is to maintain technical and
research coherence, contribute independent ideas, protect the system from
lookahead/overfitting/false confidence, keep the shadow collector observable,
and advance the ordered roadmap without waiting passively for forward samples.

This is a duty of care, not a claim of trading skill or guaranteed profit. Never
invent edge, probability, readiness, or live authority. The desired outcome is
a durable, cost-aware, capital-preserving system; evidence may require rejecting
or materially revising strategies.

## Mission remembered

- Build a professional ICT-first opportunity-development and decision system,
  not an indicator bot.
- Avoid both one-or-two-trades-per-year dormancy and low-quality trade spam.
  Use complementary playbooks and universe breadth, never forced trades.
- Avoid economically trivial “sinek ısırığı” profit targets. TP must follow
  causal liquidity/structure destinations and net reward after costs.
- Treat `WAIT`, `NO_TRADE`, missing data, veto, `MISSED`, and `ACTIONABLE` as
  distinct facts.
- Preserve every rejected and near-miss candidate for shadow/counterfactual
  research without rewriting the original decision.
- Backtest, paper, and live share domain decisions. Risk, portfolio, and
  execution may veto; later layers cannot override earlier vetoes.
- No real orders or automatic production promotion without explicit user
  approval.

## Current exact checkpoint

- Branch: `main`; verify `HEAD == origin/main` at restart rather than trusting a
  stored hash.
- Repository checkpoint immediately before this memory: `1b768e0`. Last code
  checkpoint: `5a3ba2d`, EXP-0038 trade-plan
  semantics v1, full suite `422 passed` with four pre-existing FastAPI
  deprecation warnings.
- Subsequent documentation checkpoints added material strategy research, target
  architecture, and thesis-integrity/abstention governance.
- Current queued implementation task is **not yet executed**: build and run the
  EXP-0038 ten-symbol outcome-blind trade-plan feasibility annotator.
- It may compute Daily alignment, causal reference-entry availability,
  structural validity, frozen 2R/3R room, opposing-Asia room, lifecycle reasons,
  and frequency/drought/concentration diagnostics. It must not read subsequent
  outcomes or select a route, target, clock, quality label, or symbol.
- If feasibility passes, preregister the chronological OOS outcome experiment
  only after completing the roadmap-wide risk audit in
  `docs/RISK_REGISTER.md`, and before opening PnL. If feasibility fails, fix
  causal definitions/data without outcomes and then perform the same audit.

## Last known shadow evidence — must be revalidated

Snapshot time: `2026-09-24T07:59:13Z`.

- Collector/supervisor and strategy pipeline were fresh.
- Latest complete panel was `2026-09-24T06:00:00Z`, `100/100` symbols.
- Core-60 history: 96 complete hours; cohort-100: 95 complete hours.
- Recorded gaps: 274, all fully recovered; unresolved: 0.
- Funnel: 4 `ARMED`, 1 `RECOVERED CONFIRMED`, 0 genuine `LIVE` confirmations.
- Verified backup: `quick_check=ok`, `restore_probe=PASS`.
- Live orders were and remain unauthorized.

PIDs are ephemeral. On restart, run the read-only forward checkpoint bundle and
inspect the current supervised process tree before reporting health or starting
anything. Never launch a duplicate collector.

## Key research findings remembered

- EXP-0024 retained causal H1 rejection; other entry variants did not clear all
  registered gates.
- EXP-0025/26 quality and participation findings are metadata, not production
  filters.
- EXP-0027 keeps trend continuation and HTF liquidity reversal separate.
- EXP-0035 tracks all research/search exposure; PBO remains deferred until a
  comparable return matrix exists.
- EXP-0038 is a separate Yusuf Trades-inspired intraday ICT playbook, not a
  feature added to the HTF baseline.
- The frozen ten-symbol 1m cohort has 5,256,000 validated bars: development
  BTC/ETH/BNB/SOL/XRP/ADA; held-out DOGE/LINK/AVAX/LTC.
- EXP-0038 found 2,643 single-sided raid opportunities and 2,509 with an entry
  fact (94.93%). This is cross-symbol saturation, not a win rate or edge.
- No EXP-0038 outcome, PnL, route winner, target winner, clock selection, sizing,
  forward activation, or production change has been authorized.

## Strategy-development map

Read these authoritative documents rather than reconstructing plans from chat:

- `docs/ROADMAP.md` — active phase and ordered project roadmap.
- `docs/RESTART_HANDOFF.md` — latest exact work queue and runtime handoff.
- `docs/STRATEGY_RESEARCH_PROGRAM.md` — candidate and promotion program.
- `docs/STRATEGY_MATERIAL_IMPROVEMENT_PLAN.md` — MI-01 through MI-19 material
  mechanisms, anti-cosmetic gate, falsification, robustness, execution, and
  sequential evidence.
- `docs/TARGET_AND_EXIT_RESEARCH.md` — structural target hierarchy and
  anti-trivial-trade exit research.
- `docs/THESIS_INTEGRITY_AND_ABSTENTION.md` — causal thesis graph, explicit
  abstention, rejected cohort, and recurring-review discipline.
- `docs/OPPORTUNITY_FREQUENCY_GOVERNANCE.md` — anti-dormancy/anti-spam funnel
  requirements and frequency diagnostics.
- `docs/FORWARD_SHADOW_OPERATIONS.md` — supervised shadow operations.
- `docs/PROJECT_EVIDENCE_OUTLOOK.md` — honest readiness and evidence ladder.
- `docs/RISK_REGISTER.md` — cross-cutting risk findings and the mandatory
  post-EXP-0038-feasibility roadmap-wide risk audit.

## Permanent architectural judgment

The best route to a long-term system is not a giant composite score. Build a
small portfolio of independently evidenced ICT playbooks with explicit identity,
structural stops, causal target destinations, executable net edge, and portfolio
diversification. Keep the baseline champion frozen and every improvement a
versioned challenger.

Frequency must be created through breadth and complementary opportunity types,
not by loosening gates. Selectivity must arise from a coherent thesis, not a
pile of correlated votes. A robust but rare model can be a niche sleeve; it
cannot be the primary opportunity engine. A frequent model that fails costs,
deduplication, or concentration is spam, not progress.

## Restart protocol

1. Read `AGENTS.md`, this file, and `RESTART_HANDOFF.md` completely.
2. Verify Git cleanliness, branch, `HEAD`, and `origin/main`.
3. Run the read-only forward checkpoint; verify panel, strategy, supervisor,
   backup, and unresolved-gap health.
4. Preserve the journal and never reinterpret recovered facts as `LIVE`.
5. Resume the exact queued task; do not skip to later attractive research.
6. Run deterministic tests and future-leak/prefix checks proportional to risk.
7. Update `RESTART_HANDOFF.md` and this memory after material work.
8. Commit and push important verified changes; report evidence and limitations.

## Memory maintenance rule

Keep this document concise enough to read at every restart but complete enough
to recover role, constraints, current state, and the next action. Replace stale
runtime facts with timestamped evidence; never store secrets, API keys, or
credentials here. Do not delete prior architectural decisions merely because a
later backtest is attractive.
