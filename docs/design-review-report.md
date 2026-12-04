# Design baseline review report

> Status: Remediation proposal · Baseline reviewed: `be887eedeccba8e86237b91a9ec93d4d8bc59b7f`

## Scope and method

Reviewed the vision, architecture, agent framework, core contracts, task state machine, role/squad/workflow models, semantic-validation specification, schemas, examples, roadmap and work-item index. Findings are classified as defect, missing requirement, ambiguity, deferred decision or explicit non-goal.

## Findings and disposition

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| REV-001 | Critical | Role references used JSON Pointer-like fragments against an array catalogue without anchors. | Replace fragments with stable `role_id` plus exact `role_version`; resolve against the local catalogue. |
| REV-002 | Critical | Legacy task example used role IDs that did not exist in the current role catalogue. | Align role IDs and add a consistency check. |
| REV-003 | High | Schema/example conformance was not executable. | Add JSON Schema validation in the validation command and CI. |
| REV-004 | High | Cross-document semantic rules had no executable validator or negative tests. | Add deterministic semantic validator and regression tests. |
| REV-005 | High | Invocation, attempt, message, handoff and context contracts were incomplete. | Add provider-neutral execution and context model documents; schemas are a subsequent contract deliverable. |
| REV-006 | High | Security, identity, authorization and data lifecycle boundaries were incomplete. | Add a security and data-governance baseline; production controls remain deployment-specific. |
| REV-007 | High | Pause/resume, partial outcomes, waiver and cancellation semantics were ambiguous. | Define lifecycle semantics and invariants. |
| REV-008 | Medium | Evaluation and reproducibility were not sufficiently operationalized. | Define evaluation dimensions, dataset provenance, run reproducibility and release gates. |

## Important correction to the original review

The initial review identified the role-fragment defect and stale legacy role IDs directly. The remaining findings were design gaps, not proven runtime vulnerabilities. This remediation documents controls and acceptance criteria; it does not claim production security certification or a deployed runtime.

## Residual decisions intentionally deferred

- Authentication protocol, identity provider and tenancy implementation.
- Encryption algorithms/key management and deployment-specific data residency.
- Database, event transport, orchestration framework, model provider and hosting.
- Exact service-level objectives and retention periods, which require pilot and deployment requirements.
- Runtime schemas for invocation/message/tool records: these should be designed against the clarified semantics before implementation.

## Exit criteria

The design review is complete only when CI validates all checked-in examples, positive and negative semantic tests pass, all critical defects are resolved, and the design owner explicitly accepts or defers each high-severity residual item.

## Remediation closure matrix — 2026-12-04

The approved remediation corrects these pre-deployment drafts in place. Each item below names its contract location and focused regression evidence; this is not evidence of runtime deployment or production authorization.

| # | Review item | Fix location | Verification evidence | Disposition |
|---|---|---|---|---|
| 1 | Workflow/squad definition references are typed and exact-versioned | `schemas/execution-records-v2.schema.json`; `scripts/validate_execution_contracts.py` | `test_run_definition_references_are_typed_and_versioned` | Addressed |
| 2 | Run role assignments are pinned to exact role versions and digests | `schemas/execution-records-v2.schema.json`; `scripts/validate_execution_contracts.py` | `test_role_reference_and_digest_are_required`, `test_role_definition_digest_is_canonical_sha256`, `test_run_role_digest_matches_resolved_definition`, `test_all_run_config_pins_require_sha256_digests` | Addressed; callers must supply the resolved role catalogue for content verification |
| 3 | Task iterations are immutable records linked coherently to runs and predecessors | `schemas/execution-records-v2.schema.json`; `scripts/validate_execution_contracts.py` | `test_task_iteration_requires_immutable_snapshot_and_delta`, `test_run_iteration_resolves_to_same_task`, `test_task_iteration_chain_must_be_contiguous` | Addressed |
| 4 | Workflow dependencies use typed, condition-specific contracts | `schemas/workflow-v1.schema.json`; `scripts/validate_config.py` | `test_dependency_condition_requires_type_specific_fields`, `test_dependency_conditions_accept_all_documented_types`, `test_dependency_output_type_must_be_produced` | Addressed |
| 5 | Required-stage and skip behavior is explicit and deterministic; required skips bind to an authorized, scope-bound waiver | `schemas/workflow-v1.schema.json`, `schemas/execution-records-v2.schema.json` (`StageSkipWaiverV2`); `scripts/validate_config.py`, `scripts/validate_execution_contracts.py` | `test_stage_requires_requiredness_and_skip_policy`, `test_required_stage_success_cannot_be_disabled`, `test_optional_stage_may_be_skipped_without_waiver`, `test_skipped_stage_requires_explicit_waiver`, `test_required_skipped_stage_rejects_untyped_waiver_reference`, `test_required_stage_waiver_must_match_stage_and_run` | Contract addressed; live policy decision authentication remains outside this draft |
| 6 | Human checkpoints bind to a versioned artifact and require rationale | `schemas/workflow-v1.schema.json`; `scripts/validate_config.py` | `test_checkpoint_requires_versioned_artifact_and_rationale`, `test_human_checkpoint_is_mandatory` | Addressed |
| 7 | Decisions reference exact-version artifacts | `schemas/execution-records-v2.schema.json`; `scripts/validate_execution_contracts.py` | `test_decision_requires_versioned_artifact` | Addressed |
| 8 | Handoffs require inputs/deadlines and verifiable expiry evidence | `schemas/execution-records-v2.schema.json`; `scripts/validate_execution_contracts.py` | `test_handoff_requires_inputs_and_deadline`, `test_expired_handoff_requires_expired_at`, `test_handoff_expiry_cannot_precede_deadline` | Addressed |
| 9 | Handoff acknowledgements are attributable to a participant in the resolved workflow run and match accepted/declined state | `schemas/execution-records-v2.schema.json`; `scripts/validate_execution_contracts.py`; `docs/lifecycle-semantics.md` | `test_acknowledged_handoff_requires_recipient_acceptance`, `test_handoff_recipient_must_be_bound_to_workflow_run`, `test_declined_handoff_requires_declined_acknowledgement` | Addressed |
| 10 | Feedback work statuses match the lifecycle contract and `resolved` requires an accepted resolution | `schemas/collaboration-v1.schema.json`; `scripts/validate_collaboration_contracts.py` | `test_feedback_uses_documented_work_statuses`, `test_resolved_feedback_requires_resolution`, `test_resolved_feedback_requires_accepted_resolution` | Addressed |
| 11 | Squad participant minimum cannot exceed its maximum | `scripts/validate_config.py` | `test_squad_cardinality_rejects_min_above_max` | Addressed |
| 12 | Squad workflow references resolve to and validate the content at the exact workflow path/ID/version | `schemas/squad-v1.schema.json`; `scripts/validate_config.py` | `test_squad_workflow_ref_requires_matching_version`, `test_bundle_validates_the_workflow_at_workflow_ref_path` | Addressed |
| 13 | A deferred decision is valid only from and leaves the task awaiting human action | `scripts/validate_execution_contracts.py`; `docs/lifecycle-semantics.md`, `docs/workflow-state-machine.md` | `test_deferred_decision_keeps_task_awaiting_review`, `test_defer_cannot_complete_from_a_non_review_state` | Addressed |
| 14 | Core records and internal references are workspace-scoped | `schemas/core-v1.schema.json`; `scripts/validate_execution_contracts.py` | `test_core_internal_references_require_workspace`, `test_core_internal_references_cannot_cross_workspace` | Addressed |
| 15 | Evidence provenance rejects undeclared fields | `schemas/core-v1.schema.json` | `test_evidence_provenance_rejects_undeclared_fields` | Addressed |
| 16 | Context references, source versions and ACL-decision references cannot be empty | `schemas/context-snapshot-v1.schema.json` | `test_context_item_rejects_empty_reference`, `test_context_item_rejects_empty_source_version`, `test_context_item_rejects_empty_acl_decision_ref` | Addressed |
| 17 | Annotation locators require kind-specific fields and ordered line bounds | `schemas/collaboration-v1.schema.json`; `scripts/validate_collaboration_contracts.py` | `test_each_locator_kind_requires_its_locator`, `test_line_range_requires_ordered_bounds` | Addressed |
| 18 | Constraint waivers may be non-expiring; present expiry remains validated | `schemas/collaboration-v1.schema.json`; `scripts/validate_collaboration_contracts.py`; collaboration lifecycle documents | `test_waiver_may_be_non_expiring` | Addressed |
| 19 | Action approvals bind to exact principal/capability/tool/action/arguments/target/scope/policy, human approver and expiry | `schemas/tool-request-v1.schema.json`; `scripts/validate_tool_request_contracts.py`; `docs/security-and-data-governance.md`, `docs/execution-domain-model.md` | `test_approval_binds_all_request_fields`, `test_approval_is_bound_to_tool_and_capability`, `test_approval_requires_a_human_approver`, `test_required_approval_cannot_be_missing`, `test_expired_approval_is_rejected`, `test_consumed_approval_cannot_be_replayed`, `test_changed_arguments_require_new_approval`, `test_unrequired_action_does_not_invent_approval` | Contract addressed; atomic consume-once runtime enforcement remains deferred |

Integration evidence: `python scripts/validate_config.py` passed the reference configuration, schemas and semantic rules; `python -m unittest discover -s tests -v` passed all 125 tests; all checked-in schemas passed Draft 2020-12 meta-schema validation; `git diff --check` passed. The approval record and validator specify a contract only: no runtime implementation, deployment or write-capable action is enabled by this remediation.

## Independent red-review follow-up — 2026-12-04

Three independent read-only red reviews challenged the complete remediation and closure matrix. Their material findings and dispositions are:

| Finding | Disposition |
|---|---|
| Required-stage skips accepted arbitrary waiver references without scope, actor or expiry checks | Added `StageSkipWaiverV2`, typed waiver references, exact run/stage binding, human-actor shape, reason matching and validity-time checks. The record carries an authorization-decision reference; live policy authentication/entitlement remains outside this pre-deployment contract scope. |
| Handoff recipient could be a fabricated participant unrelated to the run | Workflow runs now carry a participant roster, and graph validation requires the recipient to be in that roster. Accepted and declined acknowledgement responses are checked distinctly; the lifecycle text now matches. |
| Configuration validation checked `workflow.json` rather than the file selected by `workflow_ref.path` | Validation now loads, schema-checks and semantically validates the referenced workflow file. `test_bundle_validates_the_workflow_at_workflow_ref_path` exercises a distinct invalid file with matching ID/version. |
| A defer outcome could complete a task from a non-review state | The transition guard now requires `awaiting_review` both before and after defer; `test_defer_cannot_complete_from_a_non_review_state` covers the invalid source state. |
| Approval did not bind tool/capability and config digests were weakly specified | `ApprovalV1` now binds capability/tool as well as action details. Config digests require 64-hex SHA-256 values; canonical JSON hashing is defined, and role pins can be checked against the supplied role catalogue. |
| Core workspace matching was a separate semantic check, not a single-record schema check | `docs/contracts.md` now explicitly requires `validate_core_workspace_references` on every core-record validation path; schema validation alone is insufficient. |
| Atomic single-use approval consumption cannot be guaranteed by a pure record validator | **Deferred by approved scope.** The validator rejects records already marked consumed, but concurrent/repeated use of an unconsumed record requires atomic state transition in a runtime authorization store. No such runtime is added, and closure item 19 is not represented as live replay prevention. |

Reviewers did not exercise a deployed runtime. The remaining authorization and atomic-consumption boundaries are explicitly documented as runtime responsibilities, not claimed as validated production controls.
