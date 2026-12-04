# Collaboration and feedback architecture

> Status: Proposed · Version: 0.1 · 2026-12-04  
> Requirements: [Collaboration and feedback requirements](collaboration-feedback-requirements.md)

## 1. Architectural decision

Introduce **Collaboration & Feedback Management (CFM)** as a first-class BT domain capability. CFM owns durable human/agent contributions, annotations, feedback, acknowledgement and disposition records. It integrates with the orchestrator, context service, policy/tool gateway, evidence/artifact store and human decision service.

Keep it as a module in the initial BT modular application. Do not create a microservice solely for this capability.

Principles: one canonical truth with role-filtered views; typed intent; policy enforced outside prompts/UI; evidence-linked closure; append-only accountability; provider neutrality; human authority.

## 2. Bounded contexts and ownership

| Capability | Owns | Must not own |
|---|---|---|
| Collaboration service | Threads, comments, annotations, audience, acknowledgements, feedback lifecycle and links | Workflow state, authorization policy, human decisions |
| Governance/constraint service | Constraint proposals, authority, activation, supersession, waivers and policy evaluation | General chat |
| Orchestrator | Gate evaluation and workflow/assignment transitions | Editing collaboration content |
| Context service | ACL-filtered collaboration context for a participant | Granting access because a record was referenced |
| Tool gateway | Action-time constraint and authorization checks | Inferring permissions from messages |
| Decision service | Human-owned consequential decisions | Treating acknowledgement as approval |
| UI | Timeline, constraints, feedback inbox and status views | Becoming source of truth |

Unified read models are acceptable; writes must preserve domain ownership. A comment cannot mutate a constraint; activation is a governance operation.

## 3. Conceptual domain model

The executable record contract is defined in [collaboration-v1.schema.json](../schemas/collaboration-v1.schema.json). Cross-record checks are implemented in [validate_collaboration_contracts.py](../scripts/validate_collaboration_contracts.py). Authority and visibility defaults are normative in [collaboration-feedback-authority-visibility.md](collaboration-feedback-authority-visibility.md). Adversarial findings and residual runtime risks are tracked in [collaboration-contract-review.md](collaboration-contract-review.md).

The `issuer` on a constraint identifies who proposed it. `activated_by` plus `authority_grant_ref` identify the separate human governance action. A proposal does not become active by changing its prose or status alone.

| Record | Responsibility | Conceptual fields |
|---|---|---|
| ConversationThread | Groups discussion | id, workspace/task scope, subject, target ref, audience policy, creator, status |
| Comment | Durable contribution/reply | id, thread, author principal/type, participant/invocation ref, body/content ref, classification, time, version |
| Annotation | Versioned target locator | comment, target ref/type, artifact version/digest, locator, anchor status |
| Constraint | Governed scoped rule | id, scope, statement, hard/soft kind, severity, enforcement mode, issuer, authority, status, effective window, policy version |
| Feedback | Actionable request/critique | id, origin, target, recipient, requested change, priority, required flag, disposition, work status |
| Acknowledgement | Explicit response | id, subject, actor, kind, timestamp, response ref |
| Resolution | Disposition and proof | id, feedback, disposition, rationale, evidence/artifact refs, resolver, timestamp |
| Audience selector | Embedded visibility selector | scope, principal IDs, role IDs or review-group ID; always intersected with membership and resource ACL |
| CollaborationEvent | Audit/event | id, subject, event type, actor, times, correlation/causation refs |

Acknowledgements and resolutions are separate records/events so multiple participants and attempts remain visible.

### Relationships

~~~mermaid
flowchart TD
  W[Workspace / Task] --> T[Conversation Thread]
  T --> C[Comment / Reply]
  C --> A[Annotation Anchor]
  C --> F[Feedback]
  F --> K[Acknowledgement]
  F --> R[Disposition / Resolution]
  R --> E[Evidence / Artifact Version]
  W --> X[Constraint]
  X --> P[Policy Evaluation]
  C --> V[Audience Policy]
  F --> V
  X --> V
  C --> EV[Append-only Events]
  F --> EV
  X --> EV
~~~

### Identity and references

- Use canonical identity tuple (workspace_id, entity_type, local_id); all records are workspace-scoped.
- Author is an authenticated principal plus actor type: human, agent, system or integration.
- Agent contributions additionally reference participant binding and invocation/attempt.
- created_by is immutable; subsequent actions carry their own actor/event.
- References are typed and resolved. A reference never confers read permission.
- External references are namespaced and retain provenance.

## 4. Classification and lifecycle

### Comment classification

Labels such as discussion, question, status, proposal and explanation aid presentation but confer no authority. A message may link to typed records, but cannot promote itself. An agent saying “avoid changing the public API” is a comment unless it separately proposes a constraint; only an authorized governance action can activate it.

### Constraint lifecycle

proposed → active → superseded | expired | revoked

- Only authorized authority activates, amends, revokes or supersedes a hard constraint.
- Agent proposals remain proposed.
- Hard constraints are evaluated by policy services; soft constraints are preferences/advisories surfaced in context/UI.
- Scope is explicit: workspace, task, workflow run, assignment, artifact or action/resource.
- Effective-from and optional effective-until are explicit.
- Waiver is separate, append-only and authorized, and tied to exact scope/policy. Expiry is optional; when present it is enforced. Non-waivable security/safety rules remain non-waivable.
- Conflicts are represented and escalated; precedence is deterministic and policy-defined, never inferred from message order.

### Feedback lifecycle

Keep **disposition** and **work status** separate.

Disposition: open, accepted, rejected, deferred, needs_clarification, superseded.

Work status: unacknowledged, acknowledged, in_progress, blocked, resolved.

Resolution is a separate record. `resolved` requires a linked accepted Resolution for that feedback, an authorized resolver, evidence/artifact reference or explicit rationale for non-code outcomes, required reviewer/owner verification and satisfaction of workflow gates. A recipient may dispute or propose alternate resolution; configured feedback owner/reviewer accepts resolution when policy requires.

### Acknowledgement vocabulary

- received: durable inbox accepted (system fact);
- seen: reliable client observation, only if supported;
- acknowledged: participant explicitly confirms receipt;
- understood: explicit interpretation confirmation, optional and never inferred;
- accepted_for_action: recipient explicitly takes responsibility;
- implemented: represented by evidence/resolution, not a receipt flag.

Transport delivery is not reading or understanding.

## 5. Visibility and independent review

Effective access is conceptually the intersection of workspace membership, task participation, record audience, resource ACL and review policy. Deny if any required check fails.

Audience selectors: workspace participants; task participants; run/stage participants; named principals/role slots; restricted review group; explicitly shared external principals with auditable grant.

No leakage through counts, search snippets, notification previews, summaries, exports, error messages or agent context.

Before a reviewer submits first-pass review:
- context snapshot excludes protected peer drafts/findings;
- timeline, search, API, notification and summary paths enforce the same exclusion;
- UI explains the isolation boundary without exposing hidden content.

After submission, orchestrator/policy evaluates peer release; release is an explicit audited event. Original first-pass snapshot remains immutable. UI hiding alone is never sufficient.

## 6. Logical architecture

~~~mermaid
flowchart LR
  H[Human UI] --> API[Collaboration API]
  A[Agent Runtime Adapter] --> API
  API --> AUTH[Identity and Authorization]
  AUTH --> CFM[Collaboration Domain]
  CFM --> EVT[Audit / Event Stream]
  CFM --> READ[Authorized Read Model]
  GOV[Governance / Constraint Service] <--> CFM
  ORCH[Workflow Orchestrator] --> GOV
  ORCH --> CFM
  CTX[Context Assembly] --> READ
  CTX --> GOV
  TOOL[Tool Gateway] --> GOV
  READ --> UI[Collaboration Workspace]
  READ --> AGCTX[Agent Context]
  DEC[Human Decision Service] <--> CFM
~~~

### Write path

1. Authenticate human, agent binding or system principal.
2. Validate schema, scope and typed references.
3. Authorize operation and intended audience server-side.
4. Apply domain rules (agent may propose, not activate hard constraint).
5. Persist record and append audit event atomically or through reliable transactional-outbox pattern.
6. Update authorized read models and emit ACL-filtered notifications.
7. Return durable BT record ID and authoritative state.

### Read/context path

1. Resolve principal and execution scope.
2. Evaluate workspace, task, record audience, resource ACL and review-isolation policy.
3. Retrieve only permitted records.
4. Apply relevance/context-budget selection without changing authority or priority.
5. Include active constraints, required feedback and unresolved questions as typed context with source IDs/versions.
6. Record included/excluded IDs in immutable context snapshot.
7. Recheck authorization at action time; context inclusion is not a durable permission grant.

## 7. Provider-neutral logical API and events

Transport is deferred. Logical operations:

| Operation | Purpose | Authority |
|---|---|---|
| list_threads(scope, filters) | List authorized threads | Collaboration read policy |
| get_thread(thread_id) | Read thread and linked records | Collaboration read policy |
| post_comment(thread, body, audience, target?) | Add comment/reply | Participant write policy |
| create_annotation(comment, anchor) | Anchor comment | Target/version validation |
| propose_constraint(data) | Submit proposal | Permitted proposer |
| activate_constraint(id, authority) | Activate governed rule | Constraint authority only |
| create_feedback(data) | Create actionable feedback | Feedback creation policy |
| acknowledge(record, kind) | Explicit acknowledgement | Named recipient/delegate |
| set_feedback_disposition(id, disposition, rationale) | Record disposition | Feedback owner/reviewer |
| resolve_feedback(id, evidence, rationale) | Propose/accept resolution | Configured resolver |
| evaluate_gates(scope) | Determine completion obligations | Orchestrator only |

Events: comment.created, comment.versioned, annotation.stale, constraint.proposed, constraint.activated, constraint.superseded, feedback.created, feedback.acknowledged, feedback.disposition_changed, feedback.resolution_proposed, feedback.resolved, audience.changed, peer_review.released.

Events are append-only, versioned, correlated and idempotently consumed. Notifications are derived side effects, not the durable event.

## 8. Human-facing experience

The reference UI should be an engineering collaboration workspace, not a generic chat clone.

1. **Collaboration timeline (main pane):** threaded contributions, author/role, timestamp, target, classification and evidence/artifact links.
2. **Active constraints (persistent side pane):** hard/soft distinction, scope, source/authority, effective status and enforcement outcome; surface conflicts and expired/superseded rules.
3. **Feedback inbox:** items assigned to current participant, grouped by required/optional and disposition/work status; show request, rationale, evidence, acknowledgement and resolution.
4. **Artifact/target inspector:** selected artifact/code/document with version-aware annotations and stale-anchor warnings.
5. **Activity/decision rail:** assignment/run state, outstanding questions, review isolation/release and human decision checkpoint.

| Type | Visual treatment | Visible metadata |
|---|---|---|
| Comment | Conversation card | Author, actor kind, time, thread |
| Question | Comment with response-needed marker | Recipient, answer state |
| Constraint | Pinned rule row/card | Hard/soft, scope, authority, active/expired |
| Feedback | Action item card | Priority, recipient, disposition, work status |
| Finding | Evidence-linked review item | Severity, evidence, target/version |
| Decision | Distinct human decision record | Owner, outcome, rationale |
| System event | Compact event row | Service, transition, correlation |

Use labels/icons as well as restrained colour; colour alone is insufficient.

### Agent-facing context

Agents receive structured collaboration context, not screenshots or an unfiltered chat transcript:
- authorized task/run/assignment and thread references;
- active applicable constraints, authority and enforcement semantics;
- required feedback addressed to the agent/role and response obligations;
- relevant comments/questions and artifact anchors;
- visibility limits and permitted operations;
- unresolved conflicts, stale anchors and missing information.

Agent responses use the same durable records and identity model. Runtime streaming is optional; durable content is committed through BT.

## 9. End-to-end review loop

1. Human creates task, authorized constraints and implementer assignment.
2. Implementer receives ACL-filtered context and posts a clarifying question.
3. Human responds in-thread against the exact target.
4. Implementer submits artifact version and marks feedback ready for review.
5. Independent reviewer receives isolated first-pass snapshot and submits findings.
6. Orchestrator releases peer findings under policy.
7. Findings become actionable feedback where appropriate; implementer acknowledges and responds.
8. Implementer submits new artifact version and resolution evidence.
9. Reviewer/owner verifies; orchestrator reevaluates required gates.
10. Human decision owner records outcome against exact artifact versions.

Dissent and rejected feedback remain visible with rationale; consensus is not forced.

## 10. Security and failure semantics

- Deny-by-default; authorize every operation. Record IDs are not capabilities.
- Content is untrusted data and cannot override policy/tool gateway checks.
- Constraint authority and feedback disposition authority are separate permissions.
- Audience changes are versioned/audited; they do not retroactively grant access to old snapshots without explicit policy.
- Revoked membership is enforced on subsequent reads/actions; audit metadata minimizes restricted content.
- Duplicate events are deduplicated by event ID; idempotency keys protect retried writes.
- If persistence succeeds but notification fails, durable record remains authoritative and notification is reconciled.
- If authorization/reference resolution is unavailable, fail closed for protected operations.
- Unsupported read acknowledgement is unknown/not observable.
- Stale annotations remain attached to original version; re-anchoring is explicit and attributable.

## 11. Delivery plan and dependencies

| Work item | Deliverable | Dependencies |
|---|---|---|
| CFM-01 Domain/requirements baseline | Accepted vocabulary, ownership, requirements and scenarios | M4-01 terminology |
| CFM-02 Records and schemas | Versioned thread/comment/annotation/feedback/acknowledgement and constraint contracts; semantic validation | CFM-01 |
| CFM-03 Visibility/isolation | Audience policy and negative leakage tests across APIs/search/notifications/context | CFM-02, M4-05 |
| CFM-04 Agent interaction/orchestration | Provider-neutral operations, constraint context and feedback gates | CFM-02, M4-04/05/06 |
| CFM-05 Reference workflow/validation | Human → implementer → reviewer → human trace and tests | CFM-02/03/04 |
| CFM-06 Human reference UI | Timeline, constraints, inbox, target inspector and decision rail | Stable contracts; reference implementation milestone |

CFM does not replace M4-04 messaging, M4-05 context provenance/isolation or M4-06 tool authorization. It defines durable collaboration semantics that those work items integrate. UI implementation follows contract stabilization.

## 12. Deferred decisions

Database, event broker, transport, frontend framework, inline-vs-object comment storage, search/indexing, notification infrastructure, real-time presence, code-diff anchoring algorithm, external review synchronization, retention/data residency and guest collaboration.

## 13. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Chat mistaken for policy | Typed records; governance API alone activates constraints |
| Agent overexposure | Server ACL/context filtering and negative leakage tests |
| Reviewer influence | Immutable isolated snapshots and explicit release event |
| Acknowledgement mistaken for completion | Separate disposition, work status and evidence-backed resolution |
| Conflicting constraints | Deterministic conflict detection and escalation |
| Stale annotations mislead | Versioned anchors and explicit stale state |
| UI becomes authority | State transitions/enforcement remain in BT domain |
| Provider semantics leak into core | Adapter capability negotiation; canonical BT records |

## 14. Exit criteria

- FR/NFR and acceptance scenarios have accountable disposition.
- Record taxonomy and ownership boundaries are accepted.
- Constraint, feedback and resolution authority are explicit.
- Audience and reviewer-isolation rules are testable.
- End-to-end reference interaction is defined.
- No design implies that prompt text, UI visibility or acknowledgement enforces a security/policy guarantee.
