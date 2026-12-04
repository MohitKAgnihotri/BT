# BT work items

GitHub Issues are the execution tracker. This file is the repository-side index.

## Milestone 3 — Squad, role and workflow model

Parent: [#3 — Milestone 3: Squad, role and workflow model](https://github.com/MohitKAgnihotri/BT/issues/3)

| Work item | GitHub issue | Outcome |
|---|---|---|
| M3-01 Conceptual boundaries | [#4](https://github.com/MohitKAgnihotri/BT/issues/4) | Ratified squad/role/workflow separation |
| M3-02 Role contract | [#5](https://github.com/MohitKAgnihotri/BT/issues/5) | Role schema and reference role catalogue |
| M3-03 Squad contract | [#6](https://github.com/MohitKAgnihotri/BT/issues/6) | Squad schema and member-slot semantics |
| M3-04 Workflow contract | [#7](https://github.com/MohitKAgnihotri/BT/issues/7) | Workflow schema and dependency semantics |
| M3-05 Reference configuration | [#8](https://github.com/MohitKAgnihotri/BT/issues/8) | End-to-end technical design review configuration |
| M3-06 Semantic validation | [#9](https://github.com/MohitKAgnihotri/BT/issues/9) | Cross-reference and graph validation rules |
| M3-07 Review and baseline | [#10](https://github.com/MohitKAgnihotri/BT/issues/10) | Reviewed, versioned design baseline |

The initial proposal and examples are in branch design/squad-role-workflow-model-v1. These issues track refinement, validation and acceptance; they are not all marked complete merely because a first draft exists.

## Design baseline review

Parent: [#12 — Design baseline review](https://github.com/MohitKAgnihotri/BT/issues/12)

The remediation branch adds deterministic schema/semantic validation, negative fixtures, lifecycle/security/execution/evaluation design notes and a rule catalogue. CI evidence and human acceptance remain required before closing the review.

## Following milestones

### Milestone 4 — Agent execution and interaction model
- Define invocation lifecycle and execution-attempt record.
- Define message envelopes and typed handoff payloads.
- Define context snapshots, provenance and isolation boundaries.
- Define timeout, cancellation, retry and idempotency semantics.
- Define tool gateway request, authorization and result contracts.

### Milestone 5 — Evaluation and observability
- Define quality and policy evaluation dimensions.
- Define reproducibility metadata and evaluation datasets.
- Define trace/event correlation and operational metrics.
- Define cost, latency and token accounting without provider lock-in.
- Define review feedback and regression strategy.

### Milestone 6 — Reference implementation
- Compare implementation options against accepted contracts.
- Select a minimal runtime and persistence approach through ADRs.
- Implement schema/semantic validation and a deterministic workflow runner.
- Run the read-only technical design review end to end.
- Add integration tests, failure injection and an operator-facing run report.

## Working agreement

Keep design proposals separate from accepted decisions. Every implementation item must reference the contract or ADR it implements. Prefer small pull requests with executable validation over large speculative frameworks.
