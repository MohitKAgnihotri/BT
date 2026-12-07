# M4-01 — Canonical execution domain model

> Status: Proposed · Version: 0.1 · Work item: [#16](https://github.com/MohitKAgnihotri/BT/issues/16)

## Purpose and modelling rules

This document is the canonical vocabulary for the execution domain. It reconciles the foundational task contracts with the Milestone 4 execution, lifecycle and interaction concepts. It does not select a persistence technology, transport, model provider or agent framework.

The model follows five rules:

1. **Definitions are not executions.** Role, squad and workflow definitions are versioned reusable configuration. A workflow run and its stage/assignment records are concrete executions of pinned definitions.
2. **Responsibility is not identity of the worker.** A role slot says what responsibility is required; a participant binding says who or what is assigned for this run; a runtime adapter says how a machine participant is reached.
3. **Logical work is not an execution try.** An assignment is the bounded unit of work. An invocation is one logical request to a participant. An attempt is one concrete execution try. Retries never overwrite prior attempts.
4. **Outputs are not decisions.** Findings, evidence and artifacts are durable work products. Only the designated human decision owner (or authorized human delegate) records the task decision.
5. **References are not authority.** An identifier, artifact reference, context reference, message or agent output grants no read/write permission and cannot mutate orchestrator-owned lifecycle state.

## Canonical glossary

| Entity | Meaning | Identity / versioning | State authority |
|---|---|---|---|
| Workspace | Collaboration and policy boundary containing tasks and their records | Stable workspace ID; policy/configuration versions are separately pinned | Workspace governance service / authorized human administrators |
| Task | User-owned engineering objective and decision context; unit of collaboration across iterations | Stable task ID; each iteration references immutable input/scope snapshots | BT orchestrator owns task lifecycle; human owner controls authorized reopen/cancel requests |
| Task iteration | Explicit revision of task scope, constraints or inputs following request-changes/reopen | Positive monotonic number; immutable input/scope snapshots; later iterations reference the preceding iteration and a non-empty delta | Orchestrator records; task owner authorizes material scope changes |
| Role definition | Reusable responsibility, required inputs, output contract and constraints | Role ID + immutable version | Configuration registry / maintainers |
| Squad definition | Versioned collection of named role slots and membership requirements | Squad ID + immutable version | Configuration registry / maintainers |
| Role slot | Named position in a squad, referencing a role definition/version constraint | Slot ID unique within squad version | Configuration registry / maintainers |
| Workflow definition | Declarative graph of stage definitions, dependencies, checkpoints and completion criteria | Workflow ID + immutable version | Configuration registry / maintainers |
| Stage definition | Reusable step in a workflow graph; not a running stage | Stage ID unique within workflow version | Configuration registry / maintainers |
| Workflow run | One execution of a task iteration against pinned workflow, squad, role, schema and policy versions | Unique run ID; immutable configuration/input pins and resolved participant refs | BT orchestrator |
| Stage run | One runtime occurrence of a stage definition within one workflow run | Unique stage-run ID; references run + stage-definition ID | BT orchestrator |
| Stage skip waiver | Human-authorized, single-stage approval to skip a required stage | Waiver ID; exact workflow-run/stage-run refs, reason, authorization-decision ref and expiry | Orchestrator records; live policy boundary verifies authority and expiry |
| Assignment | One run-scoped, bounded work item allocated to a role slot/stage; carries question, inputs, output contract and budget | Unique assignment ID; references exactly one run and stage run; retries retain this ID | BT orchestrator |
| Participant | Human or machine actor that can be bound to a role slot; identity is not a role | Stable participant ID/type; external identity is scoped and protected | Identity/connection registry; human identity provider for people |
| Participant binding | Immutable per-run resolution of a role slot/assignment to a participant and (for machine participants) a runtime adapter profile | Binding ID; pins participant, slot, role/version, adapter/version, capability snapshot and policy/config digests | Orchestrator creates and pins it; policy engine independently evaluates each action |
| Runtime adapter | BT-owned integration boundary translating canonical invocation operations to a specific execution surface | Adapter ID + adapter version; vendor/product profile is metadata | BT adapter implementation; capability claims must be verified per connected surface |
| Invocation | One logical request to a bound participant for an assignment, with a defined input and output contract | Invocation ID; references run, stage run, assignment and binding | Orchestrator owns invocation lifecycle |
| Attempt | One actual execution try for an invocation; retries create new attempt IDs | Attempt ID + ordinal; immutable start/end/result and runtime evidence | Orchestrator records attempt state; runtime reports observations, not authoritative BT state |
| Message | Typed communication envelope between participants or orchestrator components | Message ID + schema version; correlation/causation references | Sender may create; orchestrator validates, routes and records |
| Handoff | Durable transfer of responsibility or required information to a resolved participant | Handoff ID; explicit sender and recipient participant, required input refs, deadline and durable acknowledgement record | Orchestrator resolves routing before creation and validates recipient acknowledgement |
| Handoff acknowledgement | Recipient's durable accepted/declined response to one handoff | Acknowledgement ID; exact handoff, participant identity, response and timestamp | Orchestrator validates that the actor is the resolved recipient and the response matches handoff state |
| Context snapshot | Immutable manifest of source references, content digests, provenance, classification, ACL decisions and transformations | Snapshot ID + digest; changed source creates a new snapshot | Context service creates; policy engine authorizes access at retrieval/delivery time |
| Finding | Typed claim produced by an assignment, with classification, confidence and limitations | Finding ID; immutable revision/version; references evidence | Producing assignment proposes; validator accepts/rejects structural and semantic validity |
| Evidence | Provenance record supporting or challenging a finding | Evidence ID + source/version/digest and capture metadata | Evidence service records; source ACL governs access |
| Artifact | Versioned work product (patch, report, diagram, test output, etc.) | Artifact ID + immutable version/content digest | Producer creates; orchestrator validates and associates |
| Decision | Human-owned outcome over exact task iteration and artifact/synthesis versions | Decision ID; immutable owner, outcome, rationale and references | Designated human decision owner or authorized human delegate only |
| Tool request | Request by a participant to invoke a named capability/action against a target | Request ID; exact argument digest, principal, invocation, policy and approval references | Tool gateway/policy engine decides; participant cannot approve itself |
| Tool result | Auditable outcome of an authorized tool request | Result ID; request reference, status and output/evidence refs | Tool gateway records; caller cannot rewrite result |
| Workflow event | Append-only fact about a lifecycle or governance transition | Event ID; entity reference, schema version, actor, timestamps and correlation/causation | Orchestrator/event recorder; corrections are compensating events |

### Tool-action approval contract

A `ToolRequest` records exact `scope` and `policy_version` in addition to its principal, capability, tool, action, target and canonical argument digest. When trusted policy evaluation requires human approval, its `approval_ref` identifies an `ApprovalV1` bound to those request fields, an approving human, issuance/expiry timestamps and `single_use: true`. The validator rejects expired, revoked, consumed or mismatched approvals. Persisting the consumed state atomically is a runtime authorization-store responsibility and is not implemented here. The reference may be absent only when trusted policy says approval is not required. This contract does not enable write-capable actions.

### Terms that must not be conflated

- **Role vs participant vs runtime adapter:** responsibility vs actor vs integration mechanism.
- **Role slot vs assignment:** reusable squad position vs concrete run-scoped work.
- **Workflow definition vs workflow run:** graph template vs one execution pinned to a task iteration.
- **Stage definition vs stage run:** configured stage vs its occurrence in one run.
- **Invocation vs attempt:** logical request vs one execution try. A retry is a new attempt; it is not a new assignment.
- **Participant binding vs authorization:** provenance of who/what was selected vs permission evaluated at action time.
- **Message vs finding/evidence/artifact:** coordination envelope vs durable domain output.
- **Context snapshot vs source permission:** captured provenance vs current authorization to retrieve or disclose content.
- **Agent result vs decision:** machine-produced proposal vs human-owned outcome.
- **Timeout vs cancellation:** absence of a timely valid response vs confirmed/observed stop; neither implies the other.

## Ownership and authority boundaries

| Concern | Sole authority | Participants may do | Participants may not do |
|---|---|---|---|
| Task/run/stage/assignment/invocation state | BT orchestrator | Report progress, results, cancellation acknowledgement and diagnostics | Directly set or skip lifecycle states |
| Definition/configuration versions | Configuration registry / maintainers | Reference pinned versions; propose changes | Mutate a version already pinned by a run |
| Participant identity and binding | Identity/connection registry + orchestrator | Declare available identity/capability metadata | Self-assign to a role or alter a pinned binding |
| Effective permission | Policy engine/tool gateway | Request a capability/action | Grant, widen or self-approve permission |
| Context access | Source ACL + policy enforcement | Request context references | Treat a reference or prior access as a permission grant |
| Findings/evidence/artifacts | Producer creates; BT validates and records | Submit typed records and provenance | Rewrite prior versions or remove dissent |
| Human decision | Designated decision owner / authorized human delegate | Provide analysis and recommendations | Vote themselves into authority or record a human decision |
| Event history | Append-only event recorder | Emit observed events through validated interfaces | Edit/delete prior events or assert unverified stop/completion |

The orchestrator is the sole authority for BT workflow lifecycle transitions. A runtime's native status is an observation stored as adapter/runtime evidence; it is not automatically the BT invocation or run state. Policy is evaluated independently of role prompts and binding provenance.

## Identity and relationship model

The canonical containment/reference chain is:

```text
Workspace
  └── Task
       └── Task iteration
            └── Workflow run [pins workflow + squad + role + schema + policy versions]
                 ├── Stage run [instance of a stage definition]
                 │    └── Assignment [run-scoped work allocated to a role slot]
                 │         ├── Participant binding [participant + adapter profile]
                 │         └── Invocation [logical request]
                 │              └── Attempt 1..N [concrete tries]
                 ├── Context snapshots
                 ├── Messages / handoffs
                 ├── Findings / evidence / artifacts
                 ├── Tool requests / results
                 ├── Workflow events
                 └── Human decision checkpoint / decision
```

Definitions (role, squad, workflow, stage) are referenced by immutable IDs and versions; they are not children that are copied and edited inside a run. Each run records the exact resolved versions and digests. Its role-digest map uses `role-id@version` keys; every assignment's exact `role_ref` must resolve to a digest entry, and its slot must be allowed by the pinned stage run.

Workflow, squad, policy and role-definition digests are SHA-256 over UTF-8 JSON serialized with sorted object keys, compact separators, `ensure_ascii=false`, and non-finite numbers rejected. `canonical_json_digest` in `scripts/validate_execution_contracts.py` is the canonical implementation; `role_definition_digest` is its role-specific wrapper. Supplying the resolved role catalogue as `role_definitions` to `validate_execution_graph` verifies each role pin against its exact role definition; without that catalogue, the graph check can confirm only assignment-to-pin consistency.

A task may have multiple workflow runs over its lifetime. A workflow run belongs to exactly one task iteration. A run-scoped assignment belongs to exactly one run and stage run. One assignment may have multiple invocations if the workflow explicitly decomposes work; one invocation has one or more attempts. Each attempt uses the invocation's pinned binding unless an explicit orchestrator-recorded rebind policy creates a new invocation or binding revision. Do not silently change runtime, model, context or policy halfway through an attempt.

The workflow run records its resolved `participant_refs` roster. A handoff recipient must match one of those participant references; a participant-shaped identifier alone is not evidence that the recipient belongs to the run.

## Lifecycle map and transition ownership

Detailed guards remain in [lifecycle-semantics.md](lifecycle-semantics.md). This table identifies which entity owns a lifecycle and which records are subordinate.

| Entity | Lifecycle summary | Transition authority | Terminal/history rule |
|---|---|---|---|
| Task | draft → ready → running → awaiting_review → completed; exceptional paused/failed/cancelled/reopen paths | Orchestrator validates; human owner requests authorized changes; decision owner records outcome | Completion requires a human decision and close-out invariants |
| Task iteration | proposed → active → superseded/closed | Orchestrator records explicit scope/input delta | Never mutate an iteration already used by a run |
| Workflow run | created → validating → running → paused/awaiting_review/succeeded/failed/cancelled | Orchestrator | Terminal run is immutable; another run is created for re-execution |
| Stage run | pending → ready → running → completed/partial/blocked/failed/cancelled/skipped | Orchestrator | Skip/waiver requires explicit policy and audit event |
| Assignment | pending → ready → running → completed/partial/blocked/failed/cancelled | Orchestrator | Retry retains assignment identity; prior attempt history remains |
| Invocation | created → dispatched → running → succeeded/partial/blocked/failed/cancelled/timed_out | Orchestrator, based on validated runtime observations and guards | Late result is retained as unaccepted; timeout does not prove stop |
| Attempt | created → submitted → running → succeeded/partial/blocked/retryable_failure/terminal_failure/cancelled/timed_out/unknown | Orchestrator records; adapter reports observed state | Every try has unique ID and immutable outcome; unknown is explicit |
| Handoff | prepared → delivered → acknowledged/declined/expired/failed | Orchestrator | Delivery is not acceptance; acknowledgement is explicit |
| Tool request | requested → allowed/denied → executing → succeeded/failed/unknown | Tool gateway and policy engine | Exact request and decision are auditable; retries require idempotency/reconciliation |
| Decision | proposed inputs → accept/reject/defer/request_changes | Human decision owner only | Append-only; binds exact iteration and artifact versions |

**State projection rule:** task, run, stage run, assignment, invocation and attempt states are separate projections. A child becoming successful does not automatically complete its parent. Parent transitions require explicit aggregation rules over required children, validation gates and human checkpoints.

## Immutable pins and provenance

At run creation, pin at minimum:

- task iteration and input/context snapshot references;
- workflow, squad, role, stage/output-contract and schema versions;
- assignment definitions/resolved role-slot mapping;
- participant binding and runtime adapter version/capability snapshot;
- policy version and authorization decision references;
- prompt/template and tool-definition digests where applicable.

A run must not silently observe changed definitions, source content, permissions, runtime identity or policy. New content/configuration creates a new snapshot/version and requires an explicit rebase/new iteration or run. Authorization is nevertheless checked at action time; an old context snapshot is not a perpetual access grant. Secrets and raw credentials are never part of these pins.

## Existing-contract reconciliation and follow-up

### Decision vocabulary compatibility

A decision has two distinct dimensions: **outcome** (the human's substantive choice) and **record lifecycle** (whether a decision proposal is pending, recorded, superseded or withdrawn). The canonical outcome vocabulary is `accept`, `reject`, `defer` and `request_changes`. Do not encode these as synonyms for record lifecycle states.

The current core schema's v1 `Decision.status` mixes the dimensions and uses `accepted`, `rejected`, `deferred` and `needs_more_work`. The v2 `DecisionV2` contract separates `outcome` from `record_status`. For v1 reads, the compatibility mapping is:
- `accepted` → outcome `accept`
- `rejected` → outcome `reject`
- `deferred` → outcome `defer`
- `needs_more_work` → outcome `request_changes`
- `proposed` → record lifecycle `pending`, not an outcome

This mapping is a compatibility interpretation, not permission to rewrite stored records. V2 requires explicit `outcome` and `record_status`; consumers must not infer or migrate v1 records without an explicit version-aware conversion. The human decision owner remains the only actor authorized to record the outcome.

### Legacy run reference

The v1 core schema permits `Reference.kind = agent_run` but defines no corresponding `AgentRun` record. Its historical meaning is **ambiguous**: it must not be assumed to mean either BT's orchestration-level `workflow_run` or a provider-native job/session. Existing `agent_run` references remain opaque legacy references and are preserved unchanged. The v2 reference vocabulary adds `workflow_run` for BT-owned orchestration records; provider-native job/run/session IDs use namespaced adapter metadata. Migration is allowed only for records whose meaning is proven by data inventory.

The v1 `Assignment` remains task-linked and does not carry run/stage/slot identity. The v2 `AssignmentV2` requires typed references to exactly one task, workflow run and stage run, plus a distinct `role_slot_id`; it does not overload `role_id`. V1 remains available for compatibility and is not silently upgraded.

The assignment's task must equal its workflow run's task. Internal typed
references throughout an execution record must match their identity's entity
kind and the owning record's workspace, including iteration, stage and governance
references. Opaque metadata and explicitly external provenance are not internal
ownership relationships.

The v1 invocation schema couples an invocation to `attempt_id`. V2 `InvocationV2` removes that field; `AttemptV2` is a separate record with its own identity, ordinal, pinned binding and input digest. Retries create additional attempt records under the same invocation.

The workflow definition's stage remains a definition. V2 `StageRunV2` represents a runtime occurrence and references both the workflow run and immutable stage definition. `WorkflowRunV2` pins task iteration, workflow/squad definitions and configuration digests.

The execution v2 contract is defined in [execution-records-v2.schema.json](../schemas/execution-records-v2.schema.json). Cross-record run/workspace integrity is checked by [validate_execution_contracts.py](../scripts/validate_execution_contracts.py). The core v1 schema is still a pre-deployment draft and was corrected in place to require workspace scoping; this does not promise compatibility with deployed readers. Existing records are not rewritten. Once a schema is frozen or released, breaking changes require a new version and an explicit compatibility/migration note.

## Red-review remediation status

The six adversarial findings have concrete remediations in this branch:

- **R1 — Decision vocabulary:** v2 separates decision `outcome` from `record_status`; v1 values have a documented read-compatibility mapping.
- **R2 — Legacy run references:** `agent_run` remains opaque legacy data; `workflow_run` is a distinct v2 reference kind. No in-place reinterpretation is permitted.
- **R3 — Run-scoped assignment:** `AssignmentV2` requires workflow-run, stage-run and role-slot references; the validator rejects mismatched run relationships and cross-workspace references.
- **R4 — Lifecycle closure:** stage skip guards, invocation/attempt terminal distinctions, durable handoff delivery receipts and deterministic parent aggregation are defined in [lifecycle-semantics.md](lifecycle-semantics.md).
- **R5 — Event audit contract:** `WorkflowEventV2` requires actor type, occurred/recorded timestamps, correlation/causation, schema version and typed entity reference. Semantic validation rejects cross-workspace references and agent/runtime-authored lifecycle transitions.
- **R6 — Identity scope:** all v2 records use `(workspace_id, entity_type, local_id)`; provider-native IDs are separately namespaced by provider, adapter and execution surface.

The execution v2 changes are additive to legacy execution records. Core v1 is a proposed, pre-deployment contract and its workspace-scope correction is not a deployed compatibility promise. Existing records and identifiers remain unchanged; any future conversion requires explicit version-aware handling and proven reference meaning.

## Required semantic invariants

1. Every workflow run belongs to exactly one task iteration; later iterations link to the immediately preceding iteration and preserve a non-empty input/scope delta.
2. A stage run references exactly one workflow run and one stage definition from the run's pinned workflow version.
3. Every assignment belongs to exactly one workflow run and stage run; its role slot resolves within the pinned squad version.
4. Every participant binding resolves one valid participant to one role slot/assignment for the run; runtime adapter identity is distinct from participant and role identity.
5. Every invocation references one assignment, one participant binding and one immutable context/input contract.
6. Every attempt references one invocation, has a unique ordinal/ID, and never overwrites another attempt.
7. Child success cannot bypass parent completion guards or required human checkpoints.
8. Only orchestrator-owned transitions alter BT lifecycle state; adapter status is evidence, not authority.
9. Messages, references, findings and tool results cannot grant permissions or mutate lifecycle state.
10. Every decision references at least one exact-version artifact/synthesis record, binds to its task iteration, and is recorded by the authorized human decision owner.
11. Cross-run references are rejected unless explicitly modelled as external provenance or predecessor/causation links.
12. All retries, rebinding, rebase, waiver and late-result handling are explicit append-only events.

## Deferred to subsequent work items

- M4-02: participant binding record, adapter contract, Copilot/Codex capability profiles and honest capability degradation.
- M4-03: invocation/attempt schema split, retry/cancellation/timeout/unknown-state transitions and budgets.
- M4-04: message type registry, durable handoff semantics and delivery/acknowledgement.
- M4-05: context snapshot ACL, provenance, revocation and reviewer isolation.
- M4-06 runtime tool request/result integration, action-time approval enforcement, atomic single-use consumption and idempotency; the ApprovalV1 contract is defined above.
- M4-07: complete reference trace, schema/semantic validators and negative fixtures.
