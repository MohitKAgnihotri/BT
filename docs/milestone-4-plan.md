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
- [Invocation schema](../schemas/invocation-v1.schema.json)
- [Message schema](../schemas/message-v1.schema.json)
- [Tool request schema](../schemas/tool-request-v1.schema.json)
- [Context snapshot schema](../schemas/context-snapshot-v1.schema.json)

## Scope

### In scope

- Reconcile identity and lifecycle semantics across task, workflow run, stage, assignment, participant binding, invocation and attempt.
- Define per-run participant/runtime binding and a provider-neutral adapter capability boundary.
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
| M4-01 | Reconcile execution identities and lifecycle vocabulary | Glossary, ownership matrix and lifecycle map | Every entity has a distinct purpose, owner and lifecycle; no duplicated state authority |
| M4-02 | Define participant bindings and runtime adapter contract | Binding model and adapter capability contract | Role slots resolve per run; provider/runtime metadata is provenance, not reusable role policy |
| M4-03 | Harden invocation, attempt, retry and cancellation semantics | Transition/guard tables and contract updates | Timeout is not cancellation; retries are bounded; side effects require idempotency/reconciliation |
| M4-04 | Finalize typed messaging and durable handoffs | Message/handoff contract | Messages cannot mutate workflow state or authorize actions; first-pass isolation is preserved |
| M4-05 | Define context assembly and provenance enforcement | Context policy and snapshot contract | Source access is checked before retrieval and delivery; snapshots are immutable and attributable |
| M4-06 | Finalize tool gateway authorization and result contract | Tool request/result and approval semantics | Deny-by-default server-side authorization; approval binds exact action, arguments, target, scope and expiry |
| M4-07 | Build reference execution trace and contract validation | Read-only execution trace, schemas, validator and negative fixtures | End-to-end records are internally consistent; deterministic checks pass; runtime-only controls are identified |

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
- Provider/model/framework/database/transport choices remain open.
- Authorization is enforced outside the model, at the tool boundary.
- Retrieved content and tool output are untrusted data, never policy.
- First-pass reviewers remain independent until their submissions are recorded.
- Evidence, dissent, failed attempts and late results are retained rather than silently overwritten.
- No side-effecting capability is enabled by this design milestone.

## Risks and design questions

- Avoid conflating a participant, runtime adapter, invocation and attempt.
- Decide which message types are durable records versus transient notifications.
- Define the minimum canonicalization needed for approval argument digests.
- Clarify how source ACL changes affect an already captured context snapshot and later replay.
- Define how non-cooperative runtimes are represented after timeout/cancellation.
- Keep transport delivery guarantees separate from workflow completion guarantees.
- Require integration/security tests for runtime-only controls before any write capability is considered.
