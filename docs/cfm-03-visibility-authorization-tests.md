# CFM-03 — Visibility and authorization integration tests

> Status: executable reference contract harness · Date: 2026-12-04  
> Depends on: CFM contract PR #25, M4-05 context snapshot model, M4-06 tool request/gateway model.

## Purpose

CFM-03 closes the gap between the CFM record contract and the M4 context/tool boundaries. It defines executable integration scenarios for the rule that references, membership, role labels, prompt text and UI visibility are not authorization.

The repository currently has M4-05 and M4-06 schemas/design contracts, not production context assembly or a production tool gateway. Accordingly, this change adds a **reference security-boundary harness** and contract tests. It does not claim that a deployed runtime is already protected. Production adapters must implement the same ports and run this suite against their real identity, ACL, context and gateway services before any write capability is enabled.

## Enforcement model

A read is allowed only when all checks pass:

1. authenticated principal belongs to the resource workspace;
2. principal participates in the exact task/run/assignment scope;
3. principal is in the record audience;
4. principal is permitted by the referenced target's ACL;
5. independent-review isolation permits access.

Each candidate reference is checked **before retrieval** and again **before delivery**. Tool results are also re-authorized immediately before returning them, and serialized output is bounded by the registered tool limit. A denied reference is not placed in the participant's manifest or exposed as an excluded-reference list (which could itself leak resource existence). The returned snapshot conforms to the existing context-snapshot-v1 schema and includes content digest, source version, classification, trust label, ACL decision reference and policy version.

Tool requests are validated against tool-request-v1, then checked against the authenticated principal and invocation binding. The gateway uses a deny-by-default tool/action registry, checks the exact invocation-to-resource scope and workspace-bound capability grant, target access, and recomputes the canonical argument digest. Side-effecting actions require an approval bound to principal, workspace, capability, tool, action, target, exact arguments digest, scope, policy version and expiry; approvals are single-use. Side effects are disabled by default in the reference pilot.

## Integration scenarios

### M4-05 context boundary
- workspace membership, exact scope participation, record audience and target ACL are independent conjunctive checks;
- cross-workspace and unbound-agent access is denied before the source reader is called;
- ACL revocation between retrieval and delivery drops the content;
- a final manifest-wide recheck removes an earlier reference revoked during a later retrieval, before returning or persisting the snapshot;
- immutable snapshot provenance is emitted and schema-validated;
- first-pass peer review remains hidden from other reviewers and implementers; release does not bypass workspace/target ACL.
- even after both reviewers submit, neither may read the other's isolated draft; reviewer access requires an explicit matching resource author, while chair access retains the other policy gates.

### M4-06 tool boundary
- unknown tools/actions, forged principal references, missing invocation bindings and missing capabilities are denied;
- request capability must match the registered tool/action capability and an active, unexpired grant for the exact workspace and resource scope;
- invocation binding includes both authenticated principal and the exact scope of the resource being acted on;
- argument digest is recomputed from canonical arguments;
- target ACL and workspace/scope checks run server-side;
- pilot side effects remain disabled;
- when enabled in isolated tests only, approval must exactly bind the action and is denied if mismatched, expired or replayed;
- denied requests never invoke the tool handler and produce an audit decision.

## Test execution

```bash
python -m unittest tests.test_security_boundary_integration -v
python -m unittest discover -s tests -v
```

The tests use in-memory identity/resource/review fixtures and deterministic handler spies. They do not establish authentication strength, distributed consistency, database row-level security, cache/search/notification/export isolation, secret management, or production-grade approval signing. Those remain deployment integration and threat-model obligations.

## Production integration exit criteria

Before enabling any side-effecting capability, the real runtime must demonstrate:
- authenticated identity and grantor entitlement checks (not caller-supplied actor claims);
- consistent policy evaluation across context, API, timeline, search, counts, notifications, exports, summaries and agent context;
- source ACL enforcement before retrieval and immediately before delivery;
- review-private storage and release semantics across all read paths;
- exact, cryptographically protected, expiring, single-use approval binding and replay resistance;
- audit durability, policy-version pinning, revocation behavior, failure injection and concurrency tests;
- the full contract suite passing against production adapters, not only this reference harness.
