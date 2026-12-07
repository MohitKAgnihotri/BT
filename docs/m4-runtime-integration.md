# M4-05 / M4-06 production runtime integration

> Status: interface and orchestration foundation · Tracking: [Issue #27](https://github.com/MohitKAgnihotri/BT/issues/27)

## Scope of this increment

This increment introduces provider-neutral runtime ports and orchestration services. It does **not** claim that production identity, policy, storage, audit or tool-execution providers have been selected or implemented. The reference harness in `scripts/security_boundary.py` remains a specification fixture only.

## Component boundaries

- **IdentityProvider** authenticates a credential and returns a server-derived principal. Callers cannot construct trusted principal claims in a request.
- **AuthorizationService** evaluates resource visibility and action permission using authoritative membership, scope, audience, target ACL, review lifecycle and capability-grant data. It receives explicit phases so policy can enforce checks before retrieval and before delivery.
- **ResourceCatalog** resolves opaque references to resource metadata. It must not return protected content.
- **ContextSource** fetches content only after the pre-retrieval decision.
- **ImmutableSnapshotStore** persists snapshots with create-if-absent semantics; a snapshot ID cannot be overwritten.
- **InvocationStore** resolves server-owned invocation bindings to principal, run, workspace, exact scope and active status.
- **ToolRegistry** is deny-by-default; an absent tool/action has no executable handler.
- **ApprovalService** validates the complete action binding and atomically consumes a single-use approval. Implementations must make validation plus consumption one transaction/atomic operation.
- **ToolExecutor** is the only route to an external capability. It receives an already-authorized registry definition.
- **AuditSink** durably appends security events; it must not overwrite history.

## M4-05 request path

1. Authenticate the credential.
2. Resolve each resource descriptor without fetching content.
3. Authorize workspace, exact scope, audience, target ACL and review isolation before source retrieval.
4. Fetch content through ContextSource.
5. Re-authorize each item after retrieval; discard fetched content on denial.
6. After all retrievals, re-describe and re-authorize every retained item with phase `before_snapshot_delivery`. Drop missing, foreign-workspace or denied references, then produce a schema-valid manifest containing digests and provenance, never raw source content. Record the latest authorization decision.
7. Persist immutably and append allow/deny audit events.

All API, timeline, search, count, notification, export, summary and agent-context read paths must call the same policy service; a route-specific visibility implementation is not acceptable.

The final pass catches revocation of an earlier item during a later retrieval.
An observed policy-version change fails assembly. These sequential checks are not
an atomic authorization-and-persistence transaction: providers must define
consistency guarantees, including changes during the final pass. A persisted
manifest is provenance, not permanent permission to read its references later.

## M4-06 request path

1. Validate the tool-request-v1 envelope and authenticate the credential.
2. Resolve the server-owned invocation; bind principal and exact workflow run.
3. Resolve the registered tool/action and verify the declared capability.
4. Recompute the canonical argument digest; resolve target metadata and bind workspace/scope.
5. Authorize the action using authoritative grants and target ACL.
6. Keep side effects disabled by default. If enabled after acceptance gates, validate and atomically consume an approval bound to the full action and policy version.
7. Execute only through ToolExecutor, re-authorize before result delivery and enforce the registered output bound.
8. Append durable allow/deny/failure audit records.

## Provider implementation obligations

Providers are not interchangeable merely because they satisfy a Python Protocol. Production implementations must demonstrate authenticated transport, authoritative data ownership, fail-closed errors, transaction/consistency semantics, secret handling, durability, concurrency behavior and threat-model coverage. A mock provider is suitable for unit tests, not a production acceptance claim.

## Open decisions

- Identity authority and credential format.
- Authoritative membership, assignment, review and target ACL data owners.
- Capability grant issuer and grantor entitlement model.
- Persistence technology and transaction boundaries for immutable snapshots, approvals and audit.
- Tool execution isolation, idempotency and timeout/cancellation behavior.
- Revocation consistency guarantees and cache invalidation strategy.

These are explicit implementation decisions for subsequent slices; this document does not silently choose them.
