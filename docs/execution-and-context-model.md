# Execution and context model

> Status: Proposed · Version: 0.3

The canonical identity boundaries and relationship map are defined in [execution-domain-model.md](execution-domain-model.md). This document focuses on runtime/context behavior; where older terminology conflicts, the canonical model governs and the reconciliation notes identify required schema work.

## Separation of concerns

A role defines responsibility. A squad selects role slots. A workflow defines stage ordering. An execution binding resolves a role slot to a participant/runtime for one run. An invocation is one bounded request to that runtime. An attempt is one concrete execution try. These identities must not be conflated.

Machine-readable starting contracts are provided in [invocation-v1.schema.json](../schemas/invocation-v1.schema.json), [message-v1.schema.json](../schemas/message-v1.schema.json), [tool-request-v1.schema.json](../schemas/tool-request-v1.schema.json) and [context-snapshot-v1.schema.json](../schemas/context-snapshot-v1.schema.json). These are proposed v1 shapes; semantic and runtime policy checks remain mandatory.

## Execution binding

A run records immutable bindings for each participant: role ID/version and digest, resolved squad slot, participant type, runtime adapter ID/version, provider/model identity where applicable, prompt/template digest, output schema version, tool capability set, timeout and resource budgets, and applicable policy version. Secrets and raw credentials are excluded. Provider-specific metadata is isolated in adapter metadata and redacted.

Bindings are provenance, not authority: effective permissions are evaluated at call time by policy enforcement.

## Invocation lifecycle

An invocation request identifies run, stage, assignment, attempt, role/version, participant binding, input artifact/reference set, context snapshot ID/digest, expected output contract, deadline, cancellation token reference and budget. The response contains a typed outcome, validated output references, usage/latency metadata, runtime diagnostics and completion timestamps. Raw provider payloads are not domain records; retain only if explicitly justified and redacted.

Invocation outcomes: succeeded, partial, blocked, retryable failure, terminal failure, cancelled and timed out. A response is not accepted until schema and semantic validation pass.

## Context snapshots

Context is an immutable, versioned manifest of references, content digests, source identity, source version/ETag where available, capture time, classification, ACL decision reference, trust label and transformation/extraction version. The snapshot records exclusions and truncation. A changed source produces a new snapshot; an old run never silently sees changed content.

Context assembly enforces source authorization, workspace boundary, data classification, role input contract, independence constraints and token/resource budget. Context references do not confer access.

## Messaging and handoffs

Agent-to-agent communication is not the system of record. Durable findings, evidence and artifacts are immutable typed records. A handoff identifies the already-resolved recipient participant, references at least one required input, and includes a deadline. An acknowledgement is a durable record bound to that handoff and recipient; routing by role/slot is resolved before the handoff is persisted. Free-form messages may provide coordination context but cannot override policy, workflow state or structured outputs.

Messages are versioned envelopes with message ID, run/stage/assignment references, sender/recipient identities, message type, timestamp, correlation ID, payload schema/version and references. Reject unknown message types and invalid payloads. Do not broadcast private first-pass findings to isolated reviewers.

## Failure and retry

Retry policy is defined by the orchestrator and bounded by attempt count, deadline, cost/token/tool-call budgets and global run budget. Retry only classified transient failures. Use exponential backoff with jitter as an implementation policy, while preserving deterministic retry decisions in the event log.

A timeout does not prove remote work stopped. Before retrying a side-effecting operation, reconcile its outcome using an idempotency key or operation-status query. Never blindly retry a non-idempotent side effect. Cancellation is cooperative; late results are retained but not accepted into the workflow.

## Observability and reproducibility

Every invocation is correlated to task, run, stage, assignment, attempt, context snapshot and tool calls. Record config digests, adapter versions, model identity/version if available, prompt/template digest, schema versions, seed/settings when supported, budget/usage and output digests. Exact deterministic reproduction may be impossible for hosted models; the system must distinguish replayable inputs from guaranteed identical outputs.
