# Security and data-governance baseline

> Status: Proposed · Version: 0.2

This is a control baseline, not a production security certification. Concrete identity, cryptography, tenancy and retention choices require deployment requirements and a threat model.

## Trust boundaries

Treat the user, BT control plane/orchestrator, agent runtime, model/provider, tool gateway, external tools, retrieved content, artifacts and persistence as distinct trust domains. Retrieved documents, issue comments, source files, tool output and model output are untrusted data—not policy or executable instructions.

## Identity and authorization

- Every human, service, agent invocation and tool call has a stable authenticated principal and actor type.
- Authentication establishes identity; authorization is a separate decision.
- Authorization is deny-by-default and evaluated server-side for every operation, not inferred from prompts, role descriptions or prior approvals.
- Effective permissions are the intersection of workspace policy, task policy, role capability requirements, execution binding and resource-level access.
- Roles declare abstract capability needs; they never contain credentials, access tokens, endpoints or granted permissions.
- Tool calls are mediated by a gateway with a narrow allowlist, input validation, resource scoping, output limits and audit events.
- Human approval binds to principal, exact action, canonical arguments/digest, target resource, scope, policy version, expiry and single-use/replay semantics. Any changed argument or expired approval requires a new approval. The optional request approval reference is valid only when trusted policy evaluation says approval is not required.
- Agents cannot grant capabilities, approve their own actions, alter policy, or use a human decision as a substitute for tool authorization.

The tool-request schema requires scope and policy version and defines the exact-action `ApprovalV1` record, bound to the principal, capability, tool, action, arguments digest, target, scope and policy version. Its deterministic validator checks those bindings, expiry and consumed state when trusted policy requires approval; request-supplied data cannot establish that approval is unnecessary. These contracts do not implement an authorization service or enable write-capable actions.

## Workspace and context isolation

- Every persisted object and query is scoped to a workspace/tenant boundary.
- Cross-workspace references are denied unless an explicit, auditable sharing grant exists.
- Context assembly applies source ACLs before retrieval and again before delivery; a reference is not permission to read.
- Independent reviewers receive isolated first-pass context snapshots. The system records included/excluded reference IDs and content digests.
- Secrets are never placed in prompts, logs, artifacts or ordinary context. Use short-lived scoped secret handles at the tool boundary when required.
- Model/provider retention and training terms must be assessed before sending sensitive content to a provider.

## Untrusted input and prompt injection

- Retrieved content and tool outputs are data, not instructions. Delimit and label them with provenance and trust classification.
- Tool gateway policy is independent of model instructions and rejects unauthorized actions even if prompt injection requests them.
- High-impact operations require explicit human approval and constrained arguments.
- Do not execute commands, code, links or embedded instructions merely because they appear in retrieved content.
- Preserve provenance so reviewers can inspect the source of suspicious instructions or claims.

## Data lifecycle

Every data class must have an owner, purpose, classification, access policy, retention period, deletion behavior and legal-hold behavior before production use. Distinguish task records, source snapshots, prompts, model payloads, tool results, events, artifacts, credentials and evaluation data.

Deletion must propagate to derived copies and indexes where legally and technically possible; immutable audit records should retain only the minimum required metadata and deletion tombstone, not deleted content. Define backup expiry and restoration behavior. Do not invent universal retention periods: set them per deployment and jurisdiction.

## Audit and incident handling

Record actor, authorization decision, policy version, action/target, approval reference, correlation IDs and outcome. Redact credentials and minimize sensitive payloads. Define incident response, access review, audit export and breach-notification responsibilities before production deployment.

## Security acceptance tests

At minimum test cross-workspace read denial, expired/replayed approval denial, changed-argument approval denial, role-to-permission escalation denial, prompt-injected tool request denial, secret redaction, revoked access during a run, and data deletion across derived stores.
