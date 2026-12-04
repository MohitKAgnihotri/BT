# Design baseline review report

> Status: Remediation proposal · Baseline reviewed: `be887eedeccba8e86237b91a9ec93d4d8bc59b7f`

## Scope and method

Reviewed the vision, architecture, agent framework, core contracts, task state machine, role/squad/workflow models, semantic-validation specification, schemas, examples, roadmap and work-item index. Findings are classified as defect, missing requirement, ambiguity, deferred decision or explicit non-goal.

## Findings and disposition

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| REV-001 | Critical | Role references used JSON Pointer-like fragments against an array catalogue without anchors. | Replace fragments with stable `role_id` plus exact `role_version`; resolve against the local catalogue. |
| REV-002 | Critical | Legacy task example used role IDs that did not exist in the current role catalogue. | Align role IDs and add a consistency check. |
| REV-003 | High | Schema/example conformance was not executable. | Add JSON Schema validation in the validation command and CI. |
| REV-004 | High | Cross-document semantic rules had no executable validator or negative tests. | Add deterministic semantic validator and regression tests. |
| REV-005 | High | Invocation, attempt, message, handoff and context contracts were incomplete. | Add provider-neutral execution and context model documents; schemas are a subsequent contract deliverable. |
| REV-006 | High | Security, identity, authorization and data lifecycle boundaries were incomplete. | Add a security and data-governance baseline; production controls remain deployment-specific. |
| REV-007 | High | Pause/resume, partial outcomes, waiver and cancellation semantics were ambiguous. | Define lifecycle semantics and invariants. |
| REV-008 | Medium | Evaluation and reproducibility were not sufficiently operationalized. | Define evaluation dimensions, dataset provenance, run reproducibility and release gates. |

## Important correction to the original review

The initial review identified the role-fragment defect and stale legacy role IDs directly. The remaining findings were design gaps, not proven runtime vulnerabilities. This remediation documents controls and acceptance criteria; it does not claim production security certification or a deployed runtime.

## Residual decisions intentionally deferred

- Authentication protocol, identity provider and tenancy implementation.
- Encryption algorithms/key management and deployment-specific data residency.
- Database, event transport, orchestration framework, model provider and hosting.
- Exact service-level objectives and retention periods, which require pilot and deployment requirements.
- Runtime schemas for invocation/message/tool records: these should be designed against the clarified semantics before implementation.

## Exit criteria

The design review is complete only when CI validates all checked-in examples, positive and negative semantic tests pass, all critical defects are resolved, and the design owner explicitly accepts or defers each high-severity residual item.
