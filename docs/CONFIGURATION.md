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
