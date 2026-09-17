# Experimentation

Ideas enter research, not production.

## Lifecycle

`HYPOTHESIS → REGISTERED → IMPLEMENTED_OFFLINE → ABLATION → OOS_VALIDATION → ACCEPT | REJECT | MORE_DATA`

## Experiment record

Each `EXP-NNNN` contains the hypothesis/distinct question, baseline and one isolated variant, feature family/redundancy risk, immutable dataset/universe, code/config/seed, preregistered metrics and decision rule, IS/OOS results, trade-count/funnel impact, regime/playbook breakdown, uncertainty, and final decision with artifact links.

## Production admission

A feature is admitted only if it provides incremental interpretable information, survives appropriate OOS/sensitivity checks, does not create unacceptable frequency/drawdown/tail degradation, and has causal live-available inputs. Otherwise reject or collect more data.

Experiment manifests will live under `experiments/` after a baseline exists. Phase 0 creates no fabricated results.
