# Collaboration authority and visibility decisions

> Proposed contract decisions · Version 1.0

These decisions define the first implementable contract. They are proposed defaults for human acceptance, not claims that a runtime authorization service already exists.

## 1. Authority

Authority is an explicit, scoped capability grant—not a consequence of being human, a workspace member, task owner, reviewer or message author.

| Capability | Permitted operation | Default grantor |
|---|---|---|
| constraint.activate | Activate a proposed constraint | Workspace policy owner or delegated policy administrator |
| constraint.waive | Issue a scope-bound waiver with optional expiry | Workspace policy owner; delegation only by explicit policy |
| constraint.revoke | Revoke/supersede an active constraint | Constraint owner or policy administrator |
| feedback.assign | Assign/change feedback recipient | Task owner or delegated reviewer |
| feedback.disposition | Accept/reject/defer feedback | Feedback owner or designated reviewer |
| feedback.resolve | Verify and accept resolution | Feedback owner or designated independent reviewer |
| review.release | Release isolated peer reviews | Review chair/task owner under pinned review policy |
| audience.expand | Broaden record audience | Record owner only where workspace policy permits |

Rules:
1. Workspace membership grants no governance authority.
2. Task ownership grants operational ownership, not automatic hard-constraint activation or waiver authority.
3. A grant binds one principal, capability and exact scope; it records grantor, creation time, status and optional expiry.
4. An identity/policy service must verify the grantor's entitlement when a grant is created. A JSON record alone is not proof of that verification.
5. Agents may create comments, questions, feedback and constraint proposals when permitted. They cannot grant authority, activate hard constraints, waive constraints, release blind reviews or accept final feedback resolution.
6. Consequential decisions remain in the separate human-owned Decision domain.
7. Activation, waiver and revocation are separate audited operations. Waivers are prohibited for non-waivable constraints and always bound to exact scope; expiry is optional and, when present, must be after creation and cannot outlive the constraint.
8. Runtime authorization checks current grant status, expiry, grantor provenance, actor binding and resource scope at operation time. Offline validation does not authenticate principals or replace live authorization.
9. Grant scopes include feedback, review sessions and tool actions as well as workspace/task/run/assignment/artifact scopes. A valid scope kind does not broaden a grant: the operation still requires the exact capability, principal and scope.

## 2. Visibility

### Default audience
- Workspace-wide discussion is allowed for non-sensitive coordination threads; audience is workspace members.
- Task/run/assignment/artifact discussions default to corresponding participants. Workspace membership alone does not imply task-content access.
- Agent visibility derives from explicit participant binding, assignment/run scope and resource ACL—not from being an agent.
- A child comment may narrow its parent thread's audience but cannot broaden it. Audience expansion is a separate authorized, audited operation and applies prospectively only.

### Effective access
A read is allowed only when all applicable checks pass: workspace membership ∩ scope participation ∩ record audience ∩ target resource ACL ∩ review isolation.

Authorize every record and referenced target independently. A reference, notification, search hit, count, summary or context inclusion never grants access.

### Independent review
1. A review session pins exact artifact/evidence versions and assigned reviewer principals. Snapshot references cannot be unversioned or duplicated; each submission must contain the same identity/version set as its session.
2. Each reviewer submits a first-pass review against that snapshot.
3. While isolated, each submission/findings are visible only to their author and designated review chair; not to peer reviewers or implementers. Author access requires an explicit resource-to-author principal binding; submitting one's own review does not grant access to another reviewer's draft. Missing author bindings fail closed for reviewers.
4. Default release is `all_submitted`: peer submissions become visible only after every assigned reviewer submits. An early release requires the explicit `authorized_chair_release` policy and a recorded reason/authority grant.
5. Release is a separate immutable record. Original isolated state and submission snapshots remain auditable.
6. The same policy applies to APIs, timeline, search, counts, notifications, exports, summaries and agent context.
7. A late review after release is marked as a late independent review; it does not rewrite the first-pass snapshot or silently reopen release.

Release requires a human actor with an exact `review.release` grant. The live
transition starts from an isolated session; the offline graph validator checks
the resulting persisted graph, where the session is `released` or `closed` and
links back to that release record. An isolated session with a release record is
not a completed release graph.

## 3. Feedback closure

- `disposition` expresses accountable decision: open, accepted, rejected, deferred, needs_clarification or superseded.
- `work_status` expresses progress: unacknowledged, acknowledged, in_progress, blocked or resolved.
- Acknowledgements are separate immutable records: acknowledged, understood or accepted_for_action.
- Marking feedback resolved requires a linked accepted Resolution for that feedback. An accepted resolution requires a `feedback.resolve` grant and evidence references.
- Rejected/deferred feedback can be resolved only with an accepted resolution and rationale; whether that satisfies a required workflow gate is determined by the pinned workflow policy.
- An implementer may propose resolution; only the configured feedback owner/reviewer can accept it.

## 4. Scope and anchors

- Workspace-wide discussion is supported only for workspace-member audience and non-sensitive coordination.
- First-pilot anchors: task, assignment, workflow run, artifact, finding, decision and evidence. Code-line/document-section locators are opaque and version-pinned; no remapping algorithm is assumed.
- Stale anchors remain attached to original version. Re-anchoring is explicit and attributable.
- Notifications are deferred as a delivery feature; when added, they inherit the same ACL.

## 5. Enforcement boundary

JSON Schema validates shape. Semantic validation checks references, workspace boundaries, grant/action matching, feedback closure and review-release preconditions. Live authorization must authenticate actors, verify grantor entitlement, evaluate membership/ACLs, enforce audience narrowing and filter every read path. A passing offline validator is not an authorization decision.
