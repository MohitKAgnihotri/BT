# Collaboration and feedback requirements

> Status: Proposed · Version: 0.1 · 2026-12-04  
  > Design companion: [Collaboration and feedback architecture](collaboration-feedback-design.md)  
> Contract decisions: [Authority and visibility](collaboration-feedback-authority-visibility.md)  
> Executable contract: [Schema](../schemas/collaboration-v1.schema.json) · [Semantic validator](../scripts/validate_collaboration_contracts.py)

## 1. Purpose and goals

BT must make human–agent and agent–agent comments, questions, constraints, review findings and feedback visible, attributable and actionable. Participants need to understand what was said, what applies, who must respond, what changed and what remains unresolved.

This is a governed collaboration capability, not merely a chat UI. Conversation is a presentation/transport mechanism; durable records, policy and workflow state remain explicit BT domain data.

Goals:
1. Give humans and agents a common, inspectable view of relevant collaboration.
2. Preserve authorship, intended audience, target, provenance, timestamps and history.
3. Distinguish conversation from instructions, constraints, feedback, findings and decisions.
4. Track actionable feedback through acknowledgement, disposition and evidence-backed resolution.
5. Make constraints discoverable and enforceable outside model prompts.
6. Anchor comments to versioned tasks, assignments, artifacts, documents, code locations, findings and decisions.
7. Preserve confidentiality, workspace boundaries and independent-review guarantees.
8. Provide provider-neutral interfaces for Copilot, Codex and future runtimes.

## 2. Non-goals

- Replacing issue trackers, source control, pull-request review or specialist engineering tools.
- Treating all conversation as durable policy or a workflow transition.
- Building unrestricted direct messaging or a general social network.
- Allowing agents to activate authoritative constraints, waive policy, approve actions or make human-owned decisions.
- Promising delivery/read receipts or cancellation that the runtime cannot support.
- Selecting a frontend, database, event broker or API transport in this requirements phase.

## 3. Actors and record taxonomy

Actors: human participant; agent participant (authenticated BT execution participant); system actor (orchestrator, policy service, tool gateway); external integration actor.

| Record class | Meaning | Authority |
|---|---|---|
| Comment | Conversation, explanation, question or reply | Cannot change policy/workflow |
| Annotation | Comment anchored to a versioned target/location | Cannot change policy/workflow |
| Constraint | Scoped rule with authority and enforcement mode | Governance authority activates/amends |
| Feedback | Requested change or critique with recipient and disposition | Does not itself change workflow |
| Finding | Evidence-backed observation or defect | Does not itself decide outcome |
| Decision | Authoritative resolution in its designated domain | Human-owned where consequential |
| Acknowledgement | Explicit receipt, understanding or ownership response | Does not prove implementation |

A message is not a constraint because it uses imperative wording. Feedback is not accepted because an agent acknowledges it. A finding is not a decision. A decision is not a tool authorization.

## 4. Functional requirements

### FR-01 Shared collaboration view
- Present a chronological, filterable timeline for workspace/task scopes and relevant child objects.
- Identify author, actor type, role/assignment where applicable, timestamp, class, target and status.
- Distinguish human, agent and system contributions without relying on colour alone.
- Link replies, related records and workflow events without conflating them into one message stream.
- Filter by class, participant, target, status and time.

### FR-02 Durable comments and threads
- Authorized participants can create comments and threaded replies in permitted scopes.
- Each comment has stable identity, workspace/task scope, author, audience, content or content reference, schema version and correlation metadata.
- Replies reference a parent in the same authorized scope.
- Corrections preserve history through versioning or compensating records; silent rewriting is prohibited.
- Typing/presence signals, if added, are transient and not durable comments.

### FR-03 Anchored annotations
- Support anchors to task, assignment, artifact/version, finding, decision, document section and code location.
- Store target type/identity, version or digest and locator where applicable.
- Mark anchors stale, unavailable or ambiguously mapped when targets change.
- Never silently move an annotation to a different line, section or artifact version.
- An annotation does not grant access to its target.

### FR-04 Structured constraints
- Represent constraints as structured records, never inferred from prose.
- Record issuer, authority basis, scope, statement, hard/soft class, enforcement mode, effective period, status, source and version.
- Only an authorized human or designated policy authority can activate, amend, waive or supersede authoritative constraints.
- Agent proposals remain proposals until authorized.
- Evaluate active constraints during context assembly and before protected tool actions.
- Show source, scope, priority, effective status and enforcement result in the UI.
- Surface conflicts/ambiguity; never silently choose the most permissive interpretation.

### FR-05 Structured feedback and disposition
- Record author, recipient/responsible role, target, requested change, rationale, evidence, priority, deadline/condition and required/optional status.
- Support dispositions: open, accepted, rejected, deferred, needs_clarification, superseded.
- Track work status as unacknowledged, acknowledged, in_progress, blocked or resolved, separately from disposition and acknowledgement records.
- `resolved` requires a linked accepted Resolution for the same feedback; unresolved clarification requests cannot be marked resolved.
- Allow recipient response with rationale, proposed action, blocker or dispute.
- Resolution references evidence/artifact version or an authorized rationale for non-code outcomes.
- Reading or acknowledging feedback cannot mark it resolved.

### FR-06 Findings and review integration
- Link findings to feedback and annotations without losing independent identity/evidence.
- Preserve severity, evidence, affected target/version and origin.
- Enforce independent first-pass review: protected peer drafts/findings remain hidden until submission/release policy permits.
- Make release of peer findings explicit and auditable.

### FR-07 Acknowledgement semantics
- Distinguish durable delivery, seen/read (only if reliably observable), acknowledged, understood, accepted-for-action and resolved.
- Acknowledgement is an explicit actor action, not inferred from delivery, context inclusion or model output.
- If read receipts are unsupported, report unknown/not observable.
- Agent acknowledgement is not policy acceptance or proof of implementation.

### FR-08 Visibility and authorization
- Scope every record/operation to a workspace and, where applicable, task/run/assignment.
- Authorize every read/write server-side.
- Support audiences such as workspace participants, task participants, named principals/roles and restricted review groups.
- Effective visibility is the intersection of record audience, workspace membership, task/run participation, resource ACL and review-isolation policy.
- Deny cross-workspace references unless an explicit auditable sharing grant exists.
- Prevent leakage through search, counts, notifications, previews, exports, summaries and agent context.
- A participant cannot broaden the audience beyond their authority.

### FR-09 Agent interaction contract
- Agents read/write only through provider-neutral BT interfaces.
- Attribute agent writes to authenticated participant binding and invocation/attempt.
- Treat agent content as untrusted proposals until validated/authorized.
- Supply only authorized and assignment-relevant records to agent context.
- Expose applicable constraints, required feedback, unresolved questions and permitted operations as typed context.
- Adapters declare delivery, streaming, acknowledgement and cancellation capabilities honestly.

### FR-10 Workflow gates
- A workflow may declare feedback/acknowledgement gates by record class, scope and recipient.
- Required gates block relevant completion until items are resolved, explicitly disputed with rationale, deferred by authorized actor, or waived through a separate authorized waiver.
- Casual comments and optional feedback do not block by default.
- Orchestrator evaluates gates and records exact policy version and record set checked.

### FR-11 Search, summaries and notifications
- Authorized participants can search/filter collaboration records.
- Summaries link source records, preserve dissent/unresolved issues and identify generator/version.
- Notifications/previews follow underlying ACL.
- Summaries and notifications are derived views, never authoritative constraints, decisions or workflow state.

### FR-12 Audit and provenance
- Audit create, classify, acknowledge, disposition, resolve, supersede, waive and visibility-change operations.
- Record stable IDs, schema version, actor/type, timestamps, correlation/causation and provenance.
- Preserve material changes as append-only events or versioned records.
- Apply configured retention, redaction and deletion policy.

## 5. Quality attributes and pilot targets

| ID | Requirement | Pilot acceptance target |
|---|---|---|
| NFR-01 | Authorization correctness | All negative ACL tests denied; no restricted content in API/search/notification/context |
| NFR-02 | Audit completeness | All tested material state changes produce attributable audit events |
| NFR-03 | Referential integrity | Missing, wrong-type and cross-workspace refs rejected |
| NFR-04 | Traceability | Every actionable feedback links origin, target, recipient, disposition and resolution evidence/rationale |
| NFR-05 | Human comprehension | Pilot users can identify active hard constraints and unresolved required feedback without reading full timeline |
| NFR-06 | Provider neutrality | Adapter contract tests pass for claimed capabilities; unsupported behavior is explicit |
| NFR-07 | Resilience | Duplicate delivery does not duplicate records or apply a disposition twice |
| NFR-08 | Accessibility | Meaning does not rely on colour; eventual UI supports keyboard navigation and semantic labels |

Targets are proposed pilot criteria, not production SLO commitments.

## 6. Core invariants

1. Conversation is not policy.
2. A constraint has authority, scope, status and enforcement rule.
3. Acknowledgement is not implementation or resolution.
4. A reference never grants access to its target.
5. Agents cannot authorize themselves or another participant.
6. Only designated human authority records consequential human decisions.
7. Reviewer isolation is enforced in APIs/context assembly, not merely hidden in UI.
8. Actionable records have responsible parties and explicit dispositions.
9. Stale anchors remain visible and are never silently retargeted.
10. Summaries/notifications/model interpretations never replace canonical records.
11. Workflow gates are evaluated by orchestrator against pinned policy.
12. Provider-native IDs are metadata, not BT collaboration identities.

## 7. Acceptance scenarios

- **AC-01 Human constraint:** authorized human creates a hard constraint; it appears in active constraints, is included in authorized agent context and is enforced by policy. Imperative comment alone does not become a constraint.
- **AC-02 Agent question:** agent posts a question anchored to exact artifact version; it is attributable to invocation, visible only to authorized participants and answerable in-thread.
- **AC-03 Feedback cycle:** reviewer submits finding/feedback; implementer acknowledges, responds, submits new artifact version and links resolution evidence; feedback stays unresolved until verification conditions pass.
- **AC-04 Human decision:** after required gates pass, decision owner records outcome against exact artifact versions; agent acknowledgement/vote cannot substitute.
- **AC-05 Reviewer isolation:** peer draft is hidden from a reviewer until their first-pass submission; API, search, notification, summary and agent context enforce this; release is audited.
- **AC-06 Constraint authority:** agent proposal remains proposed until authorized activation.
- **AC-07 Stale anchor:** annotation remains attached to version 1 when version 2 changes location; UI marks stale until explicit re-anchor.
- **AC-08 Visibility denial:** unauthorized participant receives no restricted content or sensitive existence metadata from queries/counts/summaries.
- **AC-09 Duplicate/late delivery:** idempotency prevents duplicate comments/acknowledgements or silent reopening of terminal feedback.
- **AC-10 Required feedback gate:** orchestrator blocks completion while required feedback remains unresolved and returns exact outstanding records/permitted actions.

## 8. Delivery boundaries

Foundational contract work: taxonomy, ownership, schemas, reference validation, audience/isolation policy, agent API, audit and feedback/constraint gate semantics, reference trace.

Later implementation: human UI, streaming/presence, notifications/integrations, persistence/indexing/transport and runtime integration tests.

## 9. Resolved first-contract decisions

The first implementation defaults are defined in [Collaboration authority and visibility decisions](collaboration-feedback-authority-visibility.md):

- Workspace-wide discussion is allowed for non-sensitive coordination; task/run/assignment/artifact discussion is participant-scoped.
- Governance permissions are explicit capability grants bound to a principal and exact scope. Membership and task ownership alone do not grant policy authority.
- Agents may propose constraints and feedback but cannot activate hard constraints, waive policy, release blind reviews or accept final resolution.
- Reviewers submit isolated first-pass reviews. The default release condition is all assigned reviewers submitted; early release requires an explicit chair-release policy and authority grant.
- Feedback disposition, acknowledgement, work progress and evidence-backed resolution are separate records/states.
- Provider-hosted agent context is deny-by-default until a data-classification/provider/deployment policy explicitly permits export.
- First-pilot anchors include task, assignment, workflow run, artifact, finding, decision and evidence. Fine-grained code/document locators remain version-pinned opaque anchors.
- Notification delivery is deferred; any future notification must enforce the same ACL as the source record.

## 10. Remaining design-review questions

1. Should delegated constraint authority require explicit per-workspace opt-in, or be available by default to workspace policy owners?
2. Should task owners be eligible for feedback-resolution authority by default, or must it always be separately granted?
3. Should agent-context export policy be configurable by data classification, provider and deployment region?
4. Should external guest principals be supported in the first deployment?
5. What retention/deletion policy applies to comments, attachments, events and summaries?
6. Should the pilot add first-class document-section and code-symbol anchors beyond opaque version-pinned locators?
7. What is the minimum useful notification model?

These questions do not weaken the authority, least-privilege or review-isolation invariants.
