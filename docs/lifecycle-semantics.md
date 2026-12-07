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

A `defer` decision leaves the task in `awaiting_review`; it cannot transition the task to `completed`. A later human action must accept or reject the proposal, request changes (creating a new iteration), or cancel the task.

### Workflow run

`created → validating → running → paused|awaiting_review|succeeded|failed|cancelled`

A run pins immutable task-input snapshot, squad/role/workflow/schema versions, execution bindings, policy versions and configuration digests. A run is never resumed against silently changed inputs; rebase creates a new iteration/run.

Each `TaskIterationV2` has a positive iteration number, immutable input and scope snapshot references, and a creation timestamp. Iterations after the first require a predecessor reference to the immediately previous iteration and a non-empty delta; a workflow run's iteration must reference the same task as the run.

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

## Closed execution transition contracts

The v2 record shapes are defined in [execution-records-v2.schema.json](../schemas/execution-records-v2.schema.json). JSON Schema validates each record; [validate_execution_contracts.py](../scripts/validate_execution_contracts.py) validates cross-record identity and run relationships. A valid individual record is not proof that the whole graph is valid.

### Stage run

`pending → ready → running → completed|partial|blocked|failed|cancelled|skipped`

- `skipped` is not an ordinary success state. An optional stage may be skipped only when `required=false` and `skip_policy=optional_only`.
- Both schema and graph validation reject `explicit_waiver` for an optional skipped stage; a waiver reference cannot bypass the optional-only rule.
- A required stage may be skipped only with a separate `StageSkipWaiverV2` bound to the exact workflow run and stage run, authorized by a human, and unexpired at `waived_at`; record the waiver reference and matching reason. The waiver carries an authorization-decision reference, which the live policy boundary must authenticate and authorize. `skip_policy=never` forbids skipping.
- A stage cannot be skipped if it has an unsatisfied required downstream dependency, unless the workflow explicitly models that dependency as optional or the same authorized waiver covers it.
- Agents and runtime adapters cannot issue waivers or set stage state. The orchestrator validates the guard and records the transition event.
- `completed` requires every required assignment to satisfy its output contract. `partial` requires an explicit partial-acceptance rule. `blocked` means a named external prerequisite remains. `failed` means the stage's bounded recovery policy is exhausted.

### Invocation and attempt

An invocation is the logical request and has no `attempt_id`. It may own multiple immutable attempt records, each with a unique ordinal and identity.

Invocation aggregate states:
- `created → dispatched → running`
- From `running`: `succeeded|partial|blocked|failed|cancelled|timed_out|unknown`.
- `succeeded` requires one accepted successful attempt and output-contract validation.
- `partial` requires a validated partial output explicitly permitted by the assignment/workflow contract.
- `blocked` requires a typed blocker and an identified unblock owner/action.
- `failed` means no retry remains under policy, or a terminal attempt failure makes retry prohibited.
- `timed_out` means the deadline elapsed without an accepted terminal result; it does not mean the remote attempt stopped.
- `cancelled` is recorded only after cancellation is confirmed by the adapter/runtime or the orchestrator has safely fenced the attempt from producing accepted effects. Otherwise use `unknown` and retain the outstanding-operation risk.
- `unknown` is a first-class reconciliation state when the runtime's outcome cannot be established. It must not be converted to success or safe-to-retry by assumption.

Attempt states:
- `created → submitted → running`
- From `running`: `succeeded|partial|blocked|retryable_failure|terminal_failure|cancelled|timed_out|unknown`.
- `retryable_failure` permits a new attempt only when attempt/time/cost budgets remain and any possible side effect is proven idempotent or reconciled.
- `terminal_failure` prohibits retry for that invocation unless an authorized policy change creates a new invocation.
- `timed_out` does not prove stop; the adapter may still be executing.
- `cancelled` requires an observed stop or effective fencing; otherwise retain `unknown`.
- Each attempt pins the same invocation binding and input digest. A different participant/runtime, context, input or policy requires a new invocation/binding revision, never mutation of a prior attempt.

### Handoff delivery

`prepared → submitted → delivered → acknowledged|declined`, with `expired|failed|unknown` exceptional outcomes.

- `submitted` means the transport accepted the send request; it does not prove recipient delivery.
- `delivered` means the recipient's durable inbox has committed the handoff and returned a receipt reference and delivery timestamp.
- `acknowledged` means the recipient explicitly accepted responsibility; `declined` records an explicit refusal. Both require the durable delivery receipt and a recipient-bound acknowledgement record with its response timestamp; accepted handoffs also retain `acknowledged_at`.
- The handoff stores the resolved recipient participant, at least one input reference and an expiry deadline. An acknowledged handoff must refer to an `accepted` response; a declined handoff must refer to a `declined` response. In either case, the acknowledgement must identify that exact recipient participant.
- `declined` is an explicit recipient response. `expired` is evaluated against the declared deadline. `unknown` is used when delivery cannot be reconciled.
- An `expired` record includes `expired_at`, which cannot precede `expires_at`.
- A handoff never changes assignment or workflow state by itself. The orchestrator performs any reassignment/transition after validating acknowledgement and policy.

### Parent aggregation guards

Child success is necessary but not sufficient for parent success. The orchestrator evaluates these rules and records the resulting transition:

1. An assignment is complete only after its required invocation outputs validate; one successful attempt does not bypass output validation.
2. A stage run completes only when every required assignment completes, every required output is present and all stage completion criteria pass. Optional failures may be tolerated only when the pinned workflow explicitly permits them.
3. A workflow run succeeds only when all required stage runs complete and required human checkpoints have recorded a valid outcome. A skipped required stage is not success unless an authorized waiver explicitly changes the completion obligation for that run.
4. A task completes only after the designated human decision owner records an outcome against the exact task iteration and artifact versions, and close-out invariants pass. `reject` and `defer` are decisions, not acceptance of the proposed work.
5. Parent aggregation is deterministic over pinned child identities and recorded events. Late results, duplicate events and unaccepted attempts cannot silently change a terminal parent state; reopening creates a new task iteration/run.

## Event contract and identity scope

V2 workflow events require an entity reference, actor identity and actor type, occurred-at and recorded-at timestamps, correlation ID, nullable causation ID and schema version. Root events may have `causation_id=null`; all derived events must identify the causative event. Event IDs are immutable and consumers deduplicate by event identity.

The canonical identity is the composite tuple `(workspace_id, entity_type, local_id)`. Local IDs are unique within that tuple, not assumed globally unique. A reference must resolve to the same tuple and entity kind. Cross-workspace references are rejected unless represented as explicitly authorized external provenance; they are never treated as an internal relationship.

Provider-native identifiers are opaque namespaced metadata: `(provider, adapter_id, surface, native_id)`. They are not BT entity IDs and cannot be used as workflow-run, invocation or attempt identity. Legacy `agent_run` references remain opaque and unchanged until a data inventory proves their meaning. New BT orchestration references use `workflow_run`.
