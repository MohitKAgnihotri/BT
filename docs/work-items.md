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

These issues track refinement, validation and acceptance; an initial draft alone does not mean the work item is complete.

## Design baseline review

Parent: [#12 — Design baseline review](https://github.com/MohitKAgnihotri/BT/issues/12)

The remediation baseline now includes deterministic schema/semantic validation, negative fixtures, CI, lifecycle/security/execution/evaluation design notes and a rule catalogue. The review issue remains the record for final human acceptance and any remaining remediation.

## Milestone 4 — Agent execution and interaction model

Plan: [docs/milestone-4-plan.md](milestone-4-plan.md) · Parent: [#14](https://github.com/MohitKAgnihotri/BT/issues/14)

| Work item | GitHub issue | Outcome |
|---|---|---|
| M4-01 Execution identities and lifecycle vocabulary | [#16](https://github.com/MohitKAgnihotri/BT/issues/16) | Canonical glossary, v2 execution schemas, lifecycle guards and semantic negative tests |
| M4-02 Participant bindings and runtime adapter | [#17](https://github.com/MohitKAgnihotri/BT/issues/17) | Common adapter contract with GitHub Copilot and OpenAI Codex compatibility profiles |
| M4-03 Invocation, attempt and cancellation | [#18](https://github.com/MohitKAgnihotri/BT/issues/18) | Retry, timeout, cancellation, idempotency and late-result rules |
| M4-04 Typed messaging and handoffs | [#19](https://github.com/MohitKAgnihotri/BT/issues/19) | Versioned messages, durable handoffs and correlation |
| M4-05 Context assembly and provenance | [#20](https://github.com/MohitKAgnihotri/BT/issues/20) | ACL enforcement, immutable snapshots and reviewer isolation |
| M4-06 Tool gateway authorization | [#21](https://github.com/MohitKAgnihotri/BT/issues/21) | Tool request/result, exact-action approval and audit semantics |
| M4-07 Reference trace and validation | [#22](https://github.com/MohitKAgnihotri/BT/issues/22) | End-to-end read-only trace and deterministic negative tests |

M4-01 establishes the canonical execution glossary and ownership model in [docs/execution-domain-model.md](execution-domain-model.md). The existing invocation, message, tool-request and context-snapshot schemas are starting points for M4, not proof that the runtime contracts are complete. Refine them in place and preserve compatibility/versioning notes.

## Collaboration & Feedback Management

Design baseline: [Requirements](collaboration-feedback-requirements.md) · [Architecture](collaboration-feedback-design.md)

This is a cross-cutting capability coordinated with M4-04 typed messaging, M4-05 context provenance/isolation and M4-06 authorization. It does not replace those work items.

| Work item | GitHub issue | Outcome |
|---|---|---|
| CFM-01 Domain and requirements baseline | Accepted in PR #25 | Accepted vocabulary, ownership boundaries, requirements and scenarios |
| CFM-02 Collaboration records and schemas | Accepted in PR #25 (historical; pre-deployment schema baseline superseded by design-schema remediation) | Versioned records, lifecycle semantics and semantic validation |
| CFM-03 Visibility and review isolation | Reference harness and negative tests in PR #26; production integration remains required | Audience policy and negative leakage tests across all read paths |
| CFM-04 Agent interaction and orchestration | Proposed | Provider-neutral operations, constraint context and feedback gates |
| CFM-05 Reference workflow and validation | Proposed | Human → implementer → reviewer → human trace and tests |
| CFM-06 Human reference UI | Proposed | Timeline, constraints, feedback inbox, target inspector and decision rail |

Issue numbers will be assigned when these work items are accepted and created in GitHub. UI work follows contract stabilization; no framework or persistence choice is implied.

The PR #25 acceptance remains part of the historical record. Its pre-deployment schema baseline is superseded by the in-place remediation documented in [the design review report](design-review-report.md); the corrected schema is not a deployed-reader compatibility promise, and no deployment/migration consumer exists.

## Following milestones

### Milestone 5 — Evaluation and observability
- Turn the evaluation model into an executable evaluation harness and versioned representative dataset.
- Define trace/event correlation, operational metrics and run-level diagnostics.
- Define provider-neutral accounting for cost, latency, tokens and tool usage.
- Define human feedback, regression gates and adjudication workflows.
- Validate quality gates independently from policy hard gates.

### Milestone 6 — Reference implementation
- Compare implementation options against accepted contracts through ADRs.
- Select a minimal runtime and persistence approach only after the execution model is accepted.
- Implement schema/semantic validation and a deterministic workflow runner.
- Run the read-only technical design review end to end.
- Add integration tests, failure injection and an operator-facing run report.

## Working agreement

Keep design proposals separate from accepted decisions. Every implementation item must reference the contract or ADR it implements. Prefer small reviewable pull requests with executable validation over large speculative frameworks.


## Milestone 4 runtime integration — Issue #27

| Slice | Status | Deliverable |
|---|---|---|
| M4-R0 Production ports and orchestration | In review via PR | Provider-neutral identity, policy, resource, context, invocation, tool, approval and audit ports; M4-05/M4-06 orchestration services |
| M4-R1 Authoritative identity and policy providers | Not started | Real authentication, membership, assignment, review, target ACL and grant authority |
| M4-R2 M4-05 production providers | Not started | Real resource catalog, source reader, immutable snapshot store and cross-read-path integration |
| M4-R3 M4-06 production providers | Not started | Real invocation store, registry, atomic approval consumption and isolated tool executor |
| M4-R4 Audit and resilience | Not started | Durable audit, revocation consistency, concurrency, failure injection and threat-model evidence |

The M4-R0 code is orchestration over explicit ports, not a deployed security system. The reference adapters remain test fixtures. Provider selection and persistence technology remain open pending ADRs.
