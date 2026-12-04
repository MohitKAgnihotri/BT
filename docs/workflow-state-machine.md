# Workflow state machine

> Status: Proposed · Version: 0.1

This document summarizes task and assignment transitions. The authoritative detailed semantics for workflow runs, stages, attempts, pause/resume, cancellation, waivers and late results are defined in [lifecycle-semantics.md](lifecycle-semantics.md).

## Task lifecycle

| Current state | Allowed next state | Trigger / guard |
|---|---|---|
| draft | ready | Objective, owner, constraints and decision owner are present |
| ready | running | Explicit user start; workflow configuration is valid |
| running | awaiting_review | Required assignments have terminal results and synthesis exists |
| running | failed | Unrecoverable error or bounded retry policy exhausted |
| running | cancelled | Authorized cancellation request |
| awaiting_review | completed | Decision owner records an outcome |
| awaiting_review | awaiting_review | Decision owner records `defer`; a later human action is required |
| awaiting_review | ready | Decision owner requests changes; create a new iteration with updated scope |
| awaiting_review | cancelled | Authorized cancellation request |
| failed | ready | Owner explicitly retries after reviewing failure |
| cancelled | ready | Owner explicitly reopens the task |

A task must not become completed merely because agents finished. Completion requires a human decision record and close-out invariants. `defer` records the decision but leaves the task awaiting review; a later human action must accept/reject, request changes in a new iteration, or cancel. A rejected decision may complete a review cycle; it does not imply that a recommendation was accepted.

## Assignment lifecycle

pending → ready → running → completed, partial, blocked, failed or cancelled.

- Dependencies must be satisfied before an assignment becomes ready, unless an explicit workflow policy permits partial dependencies.
- Partial means useful output exists but completion criteria were not met.
- Blocked means an input, dependency, capability or human intervention is missing.
- Failed means execution failed; it is not interchangeable with blocked.
- Retries are bounded and preserve prior attempt records. A retry creates a new attempt rather than rewriting history.

## Required invariants

1. Every transition records actor, timestamp, previous state, next state, reason and correlation ID.
2. The orchestrator validates state changes; agents cannot directly mutate task state.
3. Terminal agent output is schema-validated before downstream use. Invalid output is never silently treated as success.
4. Tool authorization is evaluated at invocation time by the tool gateway, regardless of agent instructions.
5. Approval is bound to a specific action, arguments or argument digest, target resource and expiry. Changed arguments require new approval.
6. Side-effecting retries require idempotency guarantees; otherwise they are not automatic.
7. Events are append-only. Corrections are new events referencing the superseded record.
8. A workflow run pins workflow, role and schema versions.
9. Critical disagreement or missing required evidence is surfaced to the decision owner, not hidden by synthesis.

## Failure taxonomy

| Failure | Example | Handling |
|---|---|---|
| Input validation | Missing objective or malformed reference | Reject before execution |
| Dependency | Required assignment failed or blocked | Block dependent work; allow explicit replanning |
| Provider/runtime | Timeout, rate limit, unavailable model | Bounded retry where safe; preserve attempt metadata |
| Contract | Malformed or schema-invalid result | Reject result; retry only within budget |
| Policy | Capability denied or approval absent | Deny and record; never ask the model to bypass policy |
| Tool | Tool error or partial response | Preserve safe status and classify retryability |
| Human checkpoint | Approval pending | Pause; do not infer consent |
| Internal | Unexpected orchestrator/storage error | Fail safely and preserve recoverable state |

## Minimum event vocabulary

Task: created, ready, started, awaiting_review, completed, failed, cancelled.

Assignment: created, started, completed, partial, blocked, failed.

Execution and evidence: agent_run.started/completed/failed, finding.recorded, artifact.created, evidence.recorded.

Tooling and governance: tool_invocation.requested/allowed/denied/completed/failed, review.recorded, decision.recorded.

Event payloads must not contain credentials or unrestricted sensitive source content.

## Open design questions

- Should pause/resume be represented as task status or workflow-run status?
- Which transitions require a distinct human identity/authorization check?
- How is partial dependency completion declared per workflow?
- What retention and tamper-evidence guarantees are required for event history?
