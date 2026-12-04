# Lifecycle semantics

> Status: Proposed · Version: 0.3

The canonical entity glossary, relationship map and ownership matrix are defined in [execution-domain-model.md](execution-domain-model.md). This document remains authoritative for detailed lifecycle guards and transition semantics.

## Ownership

The orchestrator is the sole authority for task, workflow-run, stage, assignment and attempt state transitions. Agents return outputs and events; they do not mutate lifecycle state. The human decision owner is the authority for the task decision, not for technical event ordering.

## Separate lifecycles

Task, workflow run, stage, assignment and invocation attempt are distinct stateful entities. A task may have multiple workflow runs; a retry creates a new attempt under the same logical assignment. Never overwrite a prior attempt or its output.

### Task

`draft → ready → running → awaiting_review → completed`

Allowed exceptional transitions:
- `running → paused`: authorized owner/operator pause; active work is asked to stop and cancellation is propagated.
- `paused → running`: authorized resume after policy and input checks.
- `running|paused|awaiting_review → cancelled`: authorized cancellation.
- `running → failed`: unrecoverable run failure or exhausted bounded recovery.
- `failed|cancelled → ready`: explicit owner re-open/retry creates a new workflow run; history remains immutable.
- `awaiting_review → ready`: decision owner requests changes; create a new iteration with an explicit scope/input delta.

A task is completed only after a human decision record exists and required close-out invariants pass. Rejecting or deferring a proposal is still a recorded decision; it is not an acceptance of the proposal.

### Workflow run

`created → validating → running → paused|awaiting_review|succeeded|failed|cancelled`

A run pins immutable task-input snapshot, squad/role/workflow/schema versions, execution bindings, policy versions and configuration digests. A run is never resumed against silently changed inputs; rebase creates a new iteration/run.

### Assignment and attempt

Assignment states: `pending → ready → running → completed|partial|blocked|failed|cancelled`.

Each execution attempt has its own identity, start/end times, runtime binding, input/context digests, budget consumption, output references and terminal classification. Attempt outcomes are `succeeded`, `partial`, `retryable_failure`, `terminal_failure`, `blocked`, `cancelled` or `timed_out`.

A partial result is useful but does not satisfy a required completion criterion unless the workflow explicitly defines a partial-acceptance rule. Blocked is not failed; it requires an external input, capability or human action.

## Pause, cancellation and timeouts

Pause is cooperative and bounded: the orchestrator stops scheduling new work, sends cancellation to active invocations and records which attempts stopped, completed or could not be interrupted. A non-cooperative runtime is marked as still running/unknown; the system must not claim it stopped.

Cancellation is terminal for the run. Late outputs from cancelled attempts are retained as late/unaccepted results and cannot advance the workflow.

Timeout means the orchestrator did not receive a valid terminal response within the declared deadline. It does not prove the remote operation stopped. Side-effecting operations must be reconciled before retry.

## Waivers

A waiver is a separate, append-only governance record containing the waived requirement/stage, reason, authorized human identity, scope, timestamp, expiry (if applicable), and the exact run/configuration digest. Agents and workflow configuration cannot self-issue waivers. A waiver never erases the failed/blocked result; it records an authorized exception. Critical safety/security prohibitions are not waivable by workflow-level configuration.

## Decisions

Allowed decision outcomes are `accept`, `reject`, `defer` and `request_changes`. Each decision binds to exact synthesis/artifact versions, decision-owner identity, rationale, alternatives and dissent references. `request_changes` starts a new iteration; `defer` may leave the task awaiting a future human action. A decision cannot authorize a tool action unless a separate action-specific authorization exists.

## Event invariants

Events are append-only and include event ID, entity/run/attempt references, actor identity and actor type, occurred-at time, recorded-at time, correlation/causation IDs, schema version and redacted payload. Corrections are compensating events, never edits. Event delivery may be at-least-once; consumers deduplicate by event ID and must not infer exactly-once side effects.
