# BT work items

This file is the repository-side index of the active design and implementation sequence. GitHub Issues are the execution tracker; issue numbers and links should be added here after creation.

## Milestone 3 — Squad, role and workflow model

| Work item | GitHub issue | Outcome |
|---|---|---|
| M3-01 Conceptual model and boundaries | To be linked | Squad, role and workflow definitions |
| M3-02 Role contract | To be linked | Role schema and reference role catalogue |
| M3-03 Squad contract | To be linked | Squad schema and member slots |
| M3-04 Workflow contract | To be linked | Workflow schema and dependency semantics |
| M3-05 Reference configuration | To be linked | End-to-end technical design review configuration |
| M3-06 Semantic validation | To be linked | Cross-reference and graph validation rules |
| M3-07 Review and baseline | To be linked | Reviewed, versioned design baseline |

## Following milestones

### Milestone 4 — Agent execution and interaction model
- Define the invocation lifecycle and execution-attempt record.
- Define message envelopes and typed handoff payloads.
- Define context snapshots, provenance and isolation boundaries.
- Define timeout, cancellation, retry and idempotency semantics.
- Define tool gateway request/authorization/result contracts.

### Milestone 5 — Evaluation and observability
- Define quality and policy evaluation dimensions.
- Define reproducibility metadata and evaluation datasets.
- Define trace/event correlation and operational metrics.
- Define cost, latency and token accounting without provider lock-in.
- Define review feedback and regression strategy.

### Milestone 6 — Reference implementation
- Compare implementation options against the accepted contracts.
- Select a minimal runtime and persistence approach through ADRs.
- Implement schema/semantic validation and a deterministic workflow runner.
- Run the read-only technical design review end to end.
- Add integration tests, failure injection and an operator-facing run report.

## Working agreement

Keep design proposals separate from accepted decisions. Every implementation item must reference the contract or ADR it implements. Prefer small pull requests with executable validation over large speculative frameworks.
