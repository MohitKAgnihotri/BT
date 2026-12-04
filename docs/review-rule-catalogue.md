# Review rule catalogue

> Status: Proposed · Version: 0.2

Every normative rule must identify its enforcement layer. Schema validation checks shape; deterministic semantic validation checks configuration relationships; runtime policy checks identity and actions; human governance records accountable decisions. Documentation alone is not enforcement.

| Rule ID | Severity | Rule | Enforcement |
|---|---|---|---|
| CFG-001 | Error | IDs unique in namespace | Semantic validator |
| CFG-002 | Error | Role ID and exact version resolve in local catalogue | Semantic validator |
| CFG-003 | Error | Slot IDs unique; cardinality valid | Schema + semantic validator |
| CFG-004 | Error | Required slot has minimum participant count >= 1 | Schema + semantic validator |
| CFG-005 | Error | Workflow targets resolve to squad slots or reserved decision-owner target | Semantic validator |
| CFG-006 | Error | Dependencies exist; graph is acyclic | Semantic validator |
| CFG-007 | Error | Required stages reachable from a start and to close-out | Semantic validator |
| CFG-008 | Error | Required inputs have task or upstream producers | Semantic validator |
| CFG-009 | Error | Fan-in declares required fan-out inputs | Semantic validator |
| CFG-010 | Error | Independent first-pass reviewers cannot see one another's findings | Semantic validator + runtime context policy |
| CFG-011 | Error | Synthesis references validated findings and preserves dissent | Semantic validator + output validation |
| CFG-012 | Error | Human decision owner required and cannot be an agent slot | Schema + semantic validator |
| CFG-013 | Error | Required-stage failure blocks completion absent valid waiver | Runtime policy |
| CFG-014 | Error | Retry/timeout finite; side effects need idempotency and approval | Schema + runtime policy |
| CFG-015 | Error | Run pins exact immutable config/schema versions | Runtime policy |
| SEC-001 | Critical | Authorization deny-by-default and evaluated per action | Runtime policy |
| SEC-002 | Critical | Cross-workspace access denied absent explicit grant | Runtime policy |
| SEC-003 | Critical | Approval binds exact action, arguments, target, scope, expiry and replay policy | Runtime policy |
| SEC-004 | Critical | Untrusted retrieved content cannot authorize tool actions | Runtime policy |
| SEC-005 | High | Secrets excluded from prompts, artifacts and logs | Runtime policy + tests |
| SEC-006 | High | Source ACLs checked before retrieval and context delivery | Runtime policy |
| LIFE-001 | High | Orchestrator owns lifecycle transitions; events append-only | Runtime policy |
| LIFE-002 | High | Retries create new attempts; history is immutable | Runtime policy |
| LIFE-003 | High | Late/cancelled outputs cannot advance workflow | Runtime policy |
| LIFE-004 | High | Waivers are human-authorized, scoped and auditable | Runtime policy |
| EVAL-001 | High | Quality gates separate from policy hard gates | Evaluation pipeline |
| EVAL-002 | Medium | Evaluation inputs/rubrics/results are versioned and traceable | Evaluation pipeline |
| REPRO-001 | High | Run records pin config, context and adapter provenance | Runtime policy |

A validator diagnostic includes rule ID, severity, file, JSON Pointer, explanation and remediation. Runtime-only rules must be covered by integration/security tests before any side-effecting capability is enabled.
