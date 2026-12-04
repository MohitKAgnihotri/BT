# Milestone 4 — Agent execution and interaction model

> Status: Proposed · Owner: BT maintainers · Baseline: 0.1 · Tracking: [GitHub issue #14](https://github.com/MohitKAgnihotri/BT/issues/14)

Work items: [docs/work-items.md](work-items.md)

## Objective

Turn the existing execution, lifecycle, security and context concepts into a coherent, testable contract for running a configured squad. This milestone refines the initial invocation, message, tool-request and context-snapshot schemas already present in the repository; it must not create parallel concepts or prematurely select an implementation stack.

## Starting baseline

- [Execution and context model](execution-and-context-model.md)
- [Lifecycle semantics](lifecycle-semantics.md)
- [Security and data governance](security-and-data-governance.md)
- [Evaluation and reproducibility](evaluation-model.md)
- [Review rule catalogue](review-rule-catalogue.md)
- [Invocation schema v1 (compatibility)](../schemas/invocation-v1.schema.json)
- [Execution records v2 schema](../schemas/execution-records-v2.schema.json)
- [Execution contract validator](../scripts/validate_execution_contracts.py)
- [Message schema](../schemas/message-v1.schema.json)
- [Tool request schema](../schemas/tool-request-v1.schema.json)
- [Context snapshot schema](../schemas/context-snapshot-v1.schema.json)

## Compatibility targets: coding-agent runtimes

GitHub Copilot and OpenAI Codex are explicit first-wave compatibility targets. They are execution environments that BT must be able to delegate work to, observe and reconcile—not authorities that own BT's workflow or policy.

- **GitHub Copilot:** support an adapter profile for GitHub-hosted coding-agent workflows, including repository/task handoff, branch or pull-request outputs, progress/result capture and review feedback where the product surface exposes them.
- **OpenAI Codex:** support an adapter profile for Codex execution surfaces (including CLI and hosted/cloud execution where available), with task submission, execution context, progress/result capture, patch/artifact retrieval and cancellation/status handling where exposed.
- **Common contract:** both profiles map to the same BT participant binding, invocation/attempt, message, artifact, evidence and authorization records. Vendor-specific capabilities are negotiated and declared, never assumed.
- **Capability gaps:** if an agent surface cannot expose a control (for example reliable cancellation, structured events or isolated workspaces), the adapter must report that limitation. BT must not simulate a security guarantee it cannot enforce.

This is compatibility at the adapter boundary, not a promise that every feature is identical across products or that BT can bypass each product's own account, repository, licensing or policy controls.

## Scope

### In scope

- Reconcile identity and lifecycle semantics across task, workflow run, stage, assignment, participant binding, invocation and attempt.
- Define per-run participant/runtime binding and a provider-neutral adapter capability boundary, with explicit GitHub Copilot and OpenAI Codex compatibility profiles.
- Specify invocation outcomes, attempt history, timeouts, cancellation, retry classification, budgets, idempotency and late-result handling.
- Specify typed messages, durable handoffs, visibility, delivery semantics and correlation/causation.
- Specify immutable context manifests, source provenance, ACL enforcement, trust labels, transformations and independent-review isolation.
- Specify tool request/result contracts, capability resolution, server-side authorization, action-specific approval and audit.
- Provide a coherent reference execution trace and deterministic schema/semantic validation.

### Out of scope

- Selecting a model provider, agent framework, database, event broker, API transport, UI or hosting platform.
- Building the full runtime, user interface or deployment.
- Enabling write-capable, production or irreversible actions.
- Treating prompt instructions or agent role descriptions as authorization.

## Work breakdown

| ID | Work item | Deliverable | Acceptance criteria |
|---|---|---|---|
| M4-01 | Reconcile execution identities and lifecycle vocabulary | Canonical glossary, ownership matrix, lifecycle guards, additive v2 execution schemas and semantic validator | Definitions/instances and role/participant/adapter are distinct; run-scoped references, decision outcomes, event provenance, identity scope and parent aggregation are explicit and negatively tested |
| M4-02 | Define participant bindings and runtime adapter contract | Binding model, common adapter contract and Copilot/Codex compatibility profiles | Role slots resolve per run; Copilot and Codex map to the same BT lifecycle; capabilities and limitations are explicit; provider/runtime metadata is provenance, not reusable role policy |
| M4-03 | Harden invocation, attempt, retry and cancellation semantics | Transition/guard tables and contract updates | Timeout is not cancellation; retries are bounded; side effects require idempotency/reconciliation |
| M4-04 | Finalize typed messaging and durable handoffs | Message/handoff contract | Messages cannot mutate workflow state or authorize actions; first-pass isolation is preserved |
| M4-05 | Define context assembly and provenance enforcement | Context policy and snapshot contract | Source access is checked before retrieval and delivery; snapshots are immutable and attributable |
| M4-06 | Finalize tool gateway authorization and result contract | Tool request/result and approval semantics | Deny-by-default server-side authorization; approval binds exact action, arguments, target, scope and expiry |
| M4-07 | Build reference execution trace and contract validation | Read-only execution trace, schemas, validator and negative fixtures | End-to-end records are internally consistent; deterministic checks pass; runtime-only controls are identified |

### Cross-cutting collaboration capability

[Collaboration & Feedback Management requirements](collaboration-feedback-requirements.md) and [architecture](collaboration-feedback-design.md) define a cross-cutting domain capability. It coordinates with M4-04 (durable typed messaging), M4-05 (context ACL/provenance and reviewer isolation) and M4-06 (action-time authorization). CFM adds structured comments, annotations, constraints, feedback, acknowledgement and resolution semantics; it must not duplicate or bypass those work items. Its domain/schema/visibility work may proceed after M4-01 terminology stabilizes, while UI implementation is deferred to the reference implementation milestone.

## Proposed sequencing

1. **Model alignment:** M4-01 first; it establishes the vocabulary used by all later work.
2. **Execution boundary:** M4-02 and M4-03 define who executes and how an invocation is accounted for.
3. **Interaction boundary:** M4-04 and M4-05 define what participants exchange and what context they may see.
4. **Authority boundary:** M4-06 defines the only permitted path from a participant request to an external tool.
5. **Integration review:** M4-07 ties the contracts together in a read-only trace and validates positive and negative cases.

Parallel work is allowed only after M4-01 stabilizes shared terminology.

## Definition of done

- Existing execution schemas and documents are reconciled rather than duplicated.
- All execution entities have stable IDs, explicit ownership and version/provenance semantics.
- Invocation, attempt, timeout, cancellation, retry and late-result behavior is unambiguous.
- Message and handoff contracts preserve durable records, isolation and correlation.
- Context access is enforced independently of references and model instructions.
- Tool requests cannot authorize themselves; approval is action-specific, expiring and replay-resistant.
- Reference schemas and examples validate; semantic negative tests cover critical invariants.
- A complete read-only trace reaches a human decision checkpoint without granting write authority.
- Deferred deployment-specific decisions and runtime integration-test obligations are recorded.

## Non-negotiable guardrails

- Human decision ownership remains outside the agent squad and voting process.
- Provider/model/framework/database/transport choices remain open; Copilot and Codex are supported through adapters rather than privileged core dependencies.
- Authorization is enforced outside the model, at the tool boundary.
- Retrieved content and tool output are untrusted data, never policy.
- First-pass reviewers remain independent until their submissions are recorded.
- Evidence, dissent, failed attempts and late results are retained rather than silently overwritten.
- No side-effecting capability is enabled by this design milestone.

## Risks and design questions

- Avoid conflating a participant, runtime adapter, invocation and attempt.
- Avoid assuming feature parity between Copilot and Codex; capability negotiation and honest degradation are required.
- Decide which message types are durable records versus transient notifications.
- Define the minimum canonicalization needed for approval argument digests.
- Clarify how source ACL changes affect an already captured context snapshot and later replay.
- Define how non-cooperative runtimes are represented after timeout/cancellation.
- Keep transport delivery guarantees separate from workflow completion guarantees.
- Require integration/security tests for runtime-only controls before any write capability is considered.
