# Independent design review — Collaboration & Feedback Management

> Review type: adversarial architecture/contract review · Date: 2026-12-04  
> Reviewed artifacts: requirements v0.1, architecture v0.1, collaboration-v1 schema and semantic validator  
> Review status: first-pass findings addressed in this branch; human design acceptance remains pending

## Review method and limitation

This was a separate, adversarial review pass against the requirements, architecture, existing BT execution identity/lifecycle conventions and the new contract. The repository does not yet contain an executable independent-review agent runtime, so this is not represented as a provider-backed agent run. The findings below are recorded for human review.

## Findings and disposition

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| CFM-REV-001 | High | “Authorized human” did not identify which principal could activate, waive, revoke or resolve. A human actor type is not an authorization grant. | Addressed: explicit capability grants bound to principal, exact scope and status; proposer and activating authority are separate actors; runtime grantor authentication remains mandatory. |
| CFM-REV-002 | High | Audience selectors could be mistaken for access grants, and child comments could broaden parent visibility. | Addressed: effective access is intersection of membership, scope participation, audience, resource ACL and review policy; schema supports principal/role selectors; semantic validation rejects audience broadening. Runtime must enforce all read paths. |
| CFM-REV-003 | High | Independent review isolation had no deterministic release condition. | Addressed: review session pins reviewers and artifact versions; default release is all assigned reviewers submitted; early release requires explicit chair-release policy and scoped grant; release is a separate record. |
| CFM-REV-004 | High | Feedback acknowledgement, disposition, work progress and resolution were overloaded. | Addressed: separate acknowledgement, disposition, work_status and Resolution; closure requires an accepted resolution, authority and evidence or verified non-code rationale. |
| CFM-REV-005 | Medium | Single-record schemas could not prove typed references, workspace boundaries, grant scope or cross-record closure. | Addressed: graph validator checks internal CFM refs and accepts a caller-supplied index of external BT domain identities for task/artifact/finding/etc. |
| CFM-REV-006 | Medium | Constraint proposal and activation were conflated, preventing an agent proposal from being activated by a human without misattributing authorship. | Addressed: `issuer` records proposal origin; `activated_by` and activation grant record the distinct authority action. |
| CFM-REV-007 | Medium | Hard and soft constraints were not separated at enforcement level. | Addressed: hard constraints require deny/require; soft constraints require warn/advisory. |
| CFM-REV-008 | Medium | Feedback visibility did not explicitly inherit/narrow the origin comment's audience. | Addressed for comment-origin feedback in semantic validation; target-resource ACL and non-comment-origin policy remain runtime checks. |

## Contract coverage

The schema defines ConversationThread, Comment, Annotation, AuthorityGrant, Constraint, ConstraintWaiver, Feedback, Acknowledgement, Resolution, ReviewSession, ReviewSubmission, ReviewRelease and CollaborationEvent.

The validator checks:
- canonical record entity types and duplicate identities;
- typed references, workspace boundaries and optional external-domain reference resolution;
- thread scope/audience compatibility and child-comment audience narrowing;
- exact-scope capability grants for constraint activation/revocation/waiver, feedback disposition/resolution and review release;
- non-waivable constraints, hard/soft enforcement semantics and waiver expiry;
- feedback closure against its own accepted resolution;
- reviewer assignment, duplicate first-pass submissions and release preconditions;
- event causation identity within the workspace.

## Residual risks — intentionally not claimed as solved

1. Live identity authentication, grantor entitlement and grant revocation checks must be implemented by the authorization service.
2. Runtime ACL filtering must cover APIs, timeline, search, counts, notifications, exports, summaries, context assembly and target dereferencing.
3. Reviewer-private submission storage and read isolation require integration tests against every read path; offline graph validation cannot prove confidentiality.
4. External BT references are fully existence-checked only when the caller supplies `known_references`; otherwise the validator checks their type shape and workspace consistency only.
5. Event append-only persistence, transactional outbox, idempotent delivery and retention/redaction remain runtime/persistence work.
6. Workflow gate evaluation must consume pinned policy versions and must not infer completion from a UI state.

## Verification

The repository CI run for the current branch must pass the configuration validator and complete unit-test suite. A passing offline test suite is contract validation, not proof of production authorization or UI isolation.
