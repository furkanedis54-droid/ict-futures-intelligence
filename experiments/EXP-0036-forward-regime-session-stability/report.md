# EXP-0036 - Forward Regime and Session Stability

Status: **COLLECTING_FORWARD_CONTEXT_EVIDENCE**

- Closed forward trades: 0 / 50
- Context-attributed closed trades: 0
- Ready playbook/dimensions: 0
- Regime veto authorized: **False**
- Promotion authorized: **False**

## Context coverage

- `metadata`: N/A
- `utc_block`: N/A
- `spread`: N/A
- `volatility`: N/A
- `depth_1000_usdt`: N/A
- `depth_10000_usdt`: N/A
- `depth_50000_usdt`: N/A

## Playbooks

- `TREND_CONTINUATION`: WAIT_SAMPLE (0 closed)
- `HTF_LIQUIDITY_REVERSAL`: WAIT_SAMPLE (0 closed)

## Readiness checks

- `minimum_closed_forward_trades`: WAIT
- `minimum_metadata_coverage`: WAIT
- `minimum_context_coverage`: WAIT
- `all_named_playbooks_populated`: WAIT
- `at_least_one_ready_dimension`: WAIT

UTC block, spread, capacity-specific depth route, and causal 24-hour volatility
change remain observation-only diagnostics. Arm performance is hidden until
the frozen sample-quality gates pass. This report changes no decision.
