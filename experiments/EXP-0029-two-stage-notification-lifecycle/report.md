# EXP-0029 - Two-Stage Notification Lifecycle

Status: **CONTRACT_READY_AWAITING_OPERATIONAL_GATE**

- Forward confirmations: 0 / 30
- Quote capture: N/A / 90%
- Operational gate ready: False
- Telegram mutation enabled: False
- External messages sent: 0

## Contract matrix

| Case | Source stage | Phase | Disposition | Reason |
| --- | --- | --- | --- | --- |
| watchlist | WATCHLIST | EARLY | SHADOW_ONLY | OPPORTUNITY_DEVELOPING |
| armed_duplicate | ARMED | EARLY | SUPPRESS | DUPLICATE_PHASE |
| actionable | ACTIONABLE | ACTIONABLE | SHADOW_ONLY | ENTRY_ACTIONABLE |
| missed | MISSED | TERMINAL | SHADOW_ONLY | DO_NOT_CHASE_MISSED |
| unannounced_expiry | EXPIRED | TERMINAL | SUPPRESS | SILENT_TERMINAL_AUDIT_ONLY |
| post_terminal_reopen | ACTIONABLE | ACTIONABLE | SUPPRESS | TERMINAL_ALREADY_RECORDED |

## Invariant checks

- `no_external_send`: PASS
- `early_has_no_entry_instruction`: PASS
- `only_actionable_may_instruct_entry`: PASS
- `missed_is_do_not_chase`: PASS
- `duplicate_early_suppressed`: PASS
- `post_terminal_reopen_suppressed`: PASS
- `telegram_mutation_disabled`: PASS

## Decision

The pure two-stage projection contract is ready. External delivery remains
closed until the operational checkpoint passes and Telegram mutation receives
separate explicit enablement. Strategy, risk, portfolio, execution, and the
running forward collector remain unchanged.
