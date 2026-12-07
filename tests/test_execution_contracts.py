import copy
import json
from pathlib import Path
import unittest
from jsonschema import Draft202012Validator, FormatChecker
from scripts import validate_execution_contracts as execution_contracts
from scripts.validate_execution_contracts import load_schema, validate_record, validate_execution_graph, map_v1_decision_status

ROOT = Path(__file__).resolve().parents[1]


def identity(kind, local, workspace="ws-a"):
    return {"workspace_id": workspace, "entity_type": kind, "local_id": local}


def ref(kind, local, entity_type=None, workspace="ws-a", version=None):
    reference = {"kind": kind, "identity": identity(entity_type or kind, local, workspace)}
    if version is not None:
        reference["version"] = version
    return reference


class ExecutionContractTests(unittest.TestCase):
    def test_role_definition_digest_is_canonical_sha256(self):
        import hashlib
        import scripts.validate_execution_contracts as contracts

        self.assertTrue(hasattr(contracts, "role_definition_digest"))
        first = {"id": "role-a", "version": "1.0"}
        reordered = {"version": "1.0", "id": "role-a"}
        expected = hashlib.sha256(b'{"id":"role-a","version":"1.0"}').hexdigest()
        self.assertEqual(expected, contracts.role_definition_digest(first))
        self.assertEqual(expected, contracts.role_definition_digest(reordered))

    def test_run_role_digest_matches_resolved_definition(self):
        import inspect
        import scripts.validate_execution_contracts as contracts

        self.assertIn("role_definitions", inspect.signature(contracts.validate_execution_graph).parameters)
        role = {"id": "architect", "version": "1.0"}
        digest = contracts.role_definition_digest(role)
        run = self.workflow_run()
        run["config_pins"]["role_digests"] = {"architect@1.0": digest}
        records = {"workflow_run": [run]}
        valid_errors = contracts.validate_execution_graph(
            records, role_definitions={"architect@1.0": role}
        )
        self.assertFalse(any("role digest" in error for error in valid_errors))
        run["config_pins"]["role_digests"]["architect@1.0"] = "e" * 64
        invalid_errors = contracts.validate_execution_graph(
            records, role_definitions={"architect@1.0": role}
        )
        self.assertTrue(any("role digest" in error for error in invalid_errors))

    def test_handoff_recipient_must_be_bound_to_workflow_run(self):
        run = self.workflow_run()
        run["participant_refs"] = [ref("participant", "p1")]
        handoff = {
            "identity": identity("handoff", "h1"),
            "workflow_run_ref": ref("workflow_run", "run-1"),
            "sender_ref": ref("participant", "p1"),
            "recipient_ref": ref("participant", "p2"),
            "purpose": "Review findings",
            "status": "prepared",
            "input_refs": [ref("artifact", "findings", version="1.0")],
            "expires_at": "2026-12-05T00:00:00Z",
            "created_at": "2026-12-04T00:00:00Z",
        }
        errors = validate_execution_graph({"workflow_run": [run], "HandoffV2": [handoff]})
        self.assertTrue(any("recipient" in error and "workflow run" in error for error in errors))

    def test_required_skipped_stage_rejects_untyped_waiver_reference(self):
        stage = {
            "identity": identity("stage_run", "s1"),
            "workflow_run_ref": ref("workflow_run", "r1"),
            "stage_definition_ref": ref("stage_definition", "d1", version="1.0"),
            "status": "skipped",
            "required": True,
            "skip_policy": "explicit_waiver",
            "waiver_ref": ref("external", "arbitrary"),
            "skip_reason": "Approved",
            "waived_at": "2026-12-04T00:30:00Z",
            "created_at": "2026-12-04T00:00:00Z",
        }
        errors = validate_record("StageRunV2", stage)
        self.assertTrue(any("stage_skip_waiver" in error for error in errors), errors)

    def test_required_stage_waiver_must_match_stage_and_run(self):
        stage = {
            "identity": identity("stage_run", "s1"),
            "workflow_run_ref": ref("workflow_run", "run-1"),
            "stage_definition_ref": ref("stage_definition", "d1", version="1.0"),
            "status": "skipped",
            "required": True,
            "skip_policy": "explicit_waiver",
            "waiver_ref": ref("stage_skip_waiver", "w1"),
            "skip_reason": "Approved",
            "waived_at": "2026-12-04T00:30:00Z",
            "created_at": "2026-12-04T00:00:00Z",
        }
        waiver = {
            "identity": identity("stage_skip_waiver", "w1"),
            "workflow_run_ref": ref("workflow_run", "run-1"),
            "stage_run_ref": ref("stage_run", "other-stage"),
            "authorized_by": {"principal_ref": "human:owner", "actor_type": "human"},
            "authorization_decision_ref": "auth-1",
            "reason": "Approved skip",
            "issued_at": "2026-12-04T00:10:00Z",
            "expires_at": "2026-12-04T01:00:00Z",
            "status": "approved",
        }
        self.assertEqual([], validate_record("StageSkipWaiverV2", waiver))
        invalid_waiver = copy.deepcopy(waiver)
        invalid_waiver["authorized_by"]["actor_type"] = "agent"
        self.assertTrue(validate_record("StageSkipWaiverV2", invalid_waiver))
        records = {
            "workflow_run": [self.workflow_run()],
            "StageRunV2": [stage],
            "StageSkipWaiverV2": [waiver],
        }
        errors = validate_execution_graph(records)
        self.assertTrue(any("waiver" in error for error in errors))
        waiver["stage_run_ref"] = ref("stage_run", "s1")
        waiver["expires_at"] = "2026-12-04T00:20:00Z"
        expiry_errors = validate_execution_graph(records)
        self.assertTrue(any("waiver expired" in error for error in expiry_errors))

    def test_stage_waiver_naive_timestamps_rejected_without_crash(self):
        stage = {
            "identity": identity("stage_run", "s1"),
            "workflow_run_ref": ref("workflow_run", "run-1"),
            "stage_definition_ref": ref("stage_definition", "d1", version="1.0"),
            "status": "skipped",
            "required": True,
            "skip_policy": "explicit_waiver",
            "waiver_ref": ref("stage_skip_waiver", "w1"),
            "skip_reason": "Approved",
            "waived_at": "2026-12-04T00:30:00",
            "created_at": "2026-12-04T00:00:00Z",
        }
        waiver = {
            "identity": identity("stage_skip_waiver", "w1"),
            "workflow_run_ref": ref("workflow_run", "run-1"),
            "stage_run_ref": ref("stage_run", "s1"),
            "authorized_by": {"principal_ref": "human:owner", "actor_type": "human"},
            "authorization_decision_ref": "auth-1",
            "reason": "Approved",
            "issued_at": "2026-12-04T00:10:00Z",
            "expires_at": "2026-12-04T01:00:00Z",
            "status": "approved",
        }
        records = {
            "workflow_run": [self.workflow_run()],
            "StageRunV2": [stage],
            "StageSkipWaiverV2": [waiver],
        }
        errors = validate_execution_graph(records)
        self.assertTrue(any("invalid or missing waiver timestamp" in error for error in errors), errors)


    def test_declined_handoff_requires_declined_acknowledgement(self):
        handoff = {
            "identity": identity("handoff", "h1"),
            "workflow_run_ref": ref("workflow_run", "run-1"),
            "sender_ref": ref("participant", "p1"),
            "recipient_ref": ref("participant", "p2"),
            "purpose": "Review findings",
            "status": "declined",
            "input_refs": [ref("artifact", "findings", version="1.0")],
            "expires_at": "2026-12-05T00:00:00Z",
            "delivery_receipt_ref": ref("artifact", "receipt"),
            "delivered_at": "2026-12-04T00:00:00Z",
            "acknowledgement_ref": ref("handoff_acknowledgement", "ack-1"),
            "created_at": "2026-12-04T00:00:00Z",
        }
        acknowledgement = {
            "identity": identity("handoff_acknowledgement", "ack-1"),
            "handoff_ref": ref("handoff", "h1"),
            "actor_ref": ref("participant", "p2"),
            "response": "accepted",
            "recorded_at": "2026-12-04T00:01:00Z",
        }
        records = {
            "workflow_run": [self.workflow_run()],
            "HandoffV2": [handoff],
            "HandoffAcknowledgementV2": [acknowledgement],
        }
        errors = validate_execution_graph(records)
        self.assertTrue(any("acknowledgement response" in error for error in errors))
        acknowledgement["response"] = "declined"
        valid_errors = validate_execution_graph(records)
        self.assertFalse(any("acknowledgement response" in error for error in valid_errors))

    def setUp(self):
        self.schema = load_schema()
        self.run = {"identity": identity("workflow_run", "run-1")}
        self.stage = {"identity": identity("stage_run", "stage-run-1"),
                      "workflow_run_ref": ref("workflow_run", "run-1")}
        self.task = {"identity": identity("task", "task-1")}
        self.assignment = {"identity": identity("assignment", "assignment-1"),
                           "task_ref": ref("task", "task-1"),
                           "workflow_run_ref": ref("workflow_run", "run-1"),
                           "stage_run_ref": ref("stage_run", "stage-run-1"),
                           "role_slot_id": "reviewer",
                           "role_ref": ref("role", "architect", version="1.0"),
                           "question": "Review the design", "status": "pending",
                           "depends_on": []}

    def workflow_run(self, task_ref=None, task_iteration_ref=None):
        return {
            "identity": identity("workflow_run", "run-1"),
            "task_ref": task_ref or ref("task", "task-1"),
            "task_iteration_ref": task_iteration_ref or ref("task_iteration", "iteration-1"),
            "workflow_definition_ref": ref("workflow_definition", "flow-1", version="1.0"),
            "squad_definition_ref": ref("squad_definition", "squad-1", version="1.0"),
            "status": "created",
            "participant_refs": [ref("participant", "p1"), ref("participant", "p2")],
            "config_pins": {
                "workflow_digest": "a" * 64,
                "squad_digest": "b" * 64,
                "policy_digest": "c" * 64,
                "schema_version": "2.0",
                "role_digests": {"architect@1.0": "d" * 64},
            },
            "created_at": "2026-12-04T00:00:00Z",
        }

    def task_iteration(self, task_ref=None, iteration=1):
        return {
            "identity": identity("task_iteration", "iteration-1"),
            "task_ref": task_ref or ref("task", "task-1"),
            "iteration": iteration,
            "input_snapshot_refs": [ref("context_snapshot", "inputs-1")],
            "scope_snapshot_ref": ref("artifact", "scope-1", version="1.0"),
            "created_at": "2026-12-04T00:00:00Z",
        }

    def test_v1_decision_status_mapping_is_explicit(self):
        self.assertEqual({"record_status": "pending"}, map_v1_decision_status("proposed"))
        self.assertEqual({"record_status": "recorded", "outcome": "accept"},
                         map_v1_decision_status("accepted"))
        self.assertEqual({"record_status": "recorded", "outcome": "request_changes"},
                         map_v1_decision_status("needs_more_work"))
        with self.assertRaises(ValueError):
            map_v1_decision_status("unknown")

    def test_schema_is_valid(self):
        self.assertEqual("BT execution records v2", self.schema["title"])

    def test_assignment_requires_run_stage_and_slot(self):
        invalid = copy.deepcopy(self.assignment)
        del invalid["stage_run_ref"]
        self.assertTrue(validate_record("AssignmentV2", invalid))

    def test_pending_decision_has_no_outcome(self):
        decision = {"identity": identity("decision", "d1"),
                    "task_ref": ref("task", "t1"),
                    "task_iteration_ref": ref("task_iteration", "ti1"),
                    "decision_owner": "human-owner", "record_status": "pending",
                    "rationale": "Awaiting review",
                    "artifact_refs": [ref("artifact", "synthesis", version="1.0")],
                    "recorded_at": "2026-12-04T00:00:00Z"}
        self.assertEqual([], validate_record("DecisionV2", decision))
        decision["outcome"] = "accept"
        self.assertTrue(validate_record("DecisionV2", decision))

    def test_recorded_decision_requires_outcome(self):
        decision = {"identity": identity("decision", "d1"),
                    "task_ref": ref("task", "t1"),
                    "task_iteration_ref": ref("task_iteration", "ti1"),
                    "decision_owner": "human-owner", "record_status": "recorded",
                    "rationale": "Accepted",
                    "artifact_refs": [ref("artifact", "synthesis", version="1.0")],
                    "recorded_at": "2026-12-04T00:00:00Z"}
        self.assertTrue(validate_record("DecisionV2", decision))

    def test_run_definition_references_are_typed_and_versioned(self):
        run = self.workflow_run()
        run["workflow_definition_ref"].pop("version")
        errors = validate_record("WorkflowRunV2", run)
        self.assertTrue(any("workflow_definition_ref" in error and "version" in error for error in errors))
        run["workflow_definition_ref"] = ref("task", "flow-1", version="1.0")
        errors = validate_record("WorkflowRunV2", run)
        self.assertTrue(any("workflow_definition_ref" in error and "kind" in error for error in errors))

    def test_all_run_config_pins_require_sha256_digests(self):
        run = self.workflow_run()
        for field in ("workflow_digest", "squad_digest", "policy_digest"):
            with self.subTest(field=field):
                invalid = copy.deepcopy(run)
                invalid["config_pins"][field] = "not-a-digest"
                self.assertTrue(validate_record("WorkflowRunV2", invalid))

    def test_role_reference_and_digest_are_required(self):
        assignment = copy.deepcopy(self.assignment)
        assignment["role_ref"].pop("version")
        self.assertTrue(any("version" in error for error in validate_record("AssignmentV2", assignment)))

        missing_map = self.workflow_run()
        missing_map["config_pins"].pop("role_digests")
        self.assertTrue(any("role_digests" in error
                            for error in validate_record("WorkflowRunV2", missing_map)))

        run = self.workflow_run()
        run["config_pins"]["role_digests"].clear()
        stage = {"identity": identity("stage_run", "stage-run-1"),
                 "workflow_run_ref": ref("workflow_run", "run-1"),
                 "role_slot_ids": ["reviewer"]}
        records = {"task": [self.task], "workflow_run": [run],
                   "stage_run": [stage], "AssignmentV2": [self.assignment]}
        self.assertTrue(any("role digest" in error for error in validate_execution_graph(records)))
        run["config_pins"]["role_digests"] = {"architect@1.0": "d" * 64}
        stage["role_slot_ids"] = ["other-slot"]
        self.assertTrue(any("role slot is not allowed" in error
                            for error in validate_execution_graph(records)))

    def test_task_iteration_requires_immutable_snapshot_and_delta(self):
        iteration = self.task_iteration(iteration=2)
        self.assertTrue(validate_record("TaskIterationV2", iteration))
        iteration["iteration"] = 1
        self.assertEqual([], validate_record("TaskIterationV2", iteration))
        iteration.pop("input_snapshot_refs")
        self.assertTrue(validate_record("TaskIterationV2", iteration))
        iteration = self.task_iteration()
        iteration.pop("scope_snapshot_ref")
        self.assertTrue(validate_record("TaskIterationV2", iteration))

    def test_run_iteration_resolves_to_same_task(self):
        run = self.workflow_run(task_ref=ref("task", "task-1"))
        iteration = self.task_iteration(task_ref=ref("task", "task-2"))
        records = {"task": [self.task, {"identity": identity("task", "task-2")}],
                   "task_iteration": [iteration], "workflow_run": [run]}
        self.assertTrue(any("iteration belongs to a different task" in error
                            for error in validate_execution_graph(records)))

    def test_assignment_must_use_its_workflow_run_task(self):
        run = self.workflow_run()
        stage = {**self.stage, "role_slot_ids": ["reviewer"]}
        records = {"task": [self.task, {"identity": identity("task", "task-2")}],
                   "TaskIterationV2": [self.task_iteration()], "WorkflowRunV2": [run],
                   "StageRunV2": [stage], "AssignmentV2": [self.assignment]}
        self.assertEqual([], validate_execution_graph(records))
        self.assignment["task_ref"] = ref("task", "task-2")
        self.assertTrue(any("task differs" in e for e in validate_execution_graph(records)))

    def test_internal_execution_references_cannot_cross_owning_workspace(self):
        for collection, record in (("TaskIterationV2", self.task_iteration()),
                                   ("StageRunV2", copy.deepcopy(self.stage))):
            with self.subTest(collection=collection):
                record["identity"]["workspace_id"] = "ws-b"
                errors = validate_execution_graph({
                    "task": [self.task], "workflow_run": [self.run], collection: [record]})
                self.assertTrue(any("reference crosses workspace" in e for e in errors))

    def test_task_iteration_chain_must_be_contiguous(self):
        first = self.task_iteration(iteration=1)
        later = self.task_iteration(iteration=3)
        later["identity"] = identity("task_iteration", "iteration-3")
        later["predecessor_ref"] = ref("task_iteration", "iteration-1")
        later["delta_refs"] = [ref("artifact", "scope-delta", version="1.0")]
        records = {"task": [self.task], "task_iteration": [first, later]}
        self.assertTrue(any("predecessor is not the previous task iteration" in error
                            for error in validate_execution_graph(records)))

    def test_decision_requires_versioned_artifact(self):
        decision = {"identity": identity("decision", "d1"),
                    "task_ref": ref("task", "t1"),
                    "task_iteration_ref": ref("task_iteration", "ti1"),
                    "decision_owner": "human-owner", "record_status": "recorded",
                    "outcome": "accept", "rationale": "Accepted",
                    "artifact_refs": [ref("artifact", "synthesis")],
                    "recorded_at": "2026-12-04T00:00:00Z"}
        self.assertTrue(validate_record("DecisionV2", decision))

    def test_handoff_requires_inputs_and_deadline(self):
        handoff = {"identity": identity("handoff", "h1"),
                   "workflow_run_ref": ref("workflow_run", "r1"),
                   "sender_ref": ref("participant", "p1"),
                   "recipient_ref": ref("participant", "p2"),
                   "purpose": "Review findings", "status": "prepared",
                   "created_at": "2026-12-04T00:00:00Z"}
        errors = validate_record("HandoffV2", handoff)
        self.assertTrue(any("input_refs" in error for error in errors))
        self.assertTrue(any("expires_at" in error for error in errors))

    def test_acknowledged_handoff_requires_recipient_acceptance(self):
        handoff = {"identity": identity("handoff", "h1"),
                   "workflow_run_ref": ref("workflow_run", "run-1"),
                   "sender_ref": ref("participant", "p1"),
                   "recipient_ref": ref("participant", "p2"),
                   "purpose": "Review findings", "status": "acknowledged",
                   "input_refs": [ref("artifact", "findings", version="1.0")],
                   "expires_at": "2026-12-05T00:00:00Z",
                   "delivery_receipt_ref": ref("artifact", "receipt"),
                   "delivered_at": "2026-12-04T00:00:00Z",
                   "acknowledged_at": "2026-12-04T00:01:00Z",
                   "acknowledgement_ref": ref("handoff_acknowledgement", "ack-1")}
        acknowledgement = {"identity": identity("handoff_acknowledgement", "ack-1"),
                           "handoff_ref": ref("handoff", "h1"),
                           "actor_ref": ref("participant", "p3"),
                           "response": "accepted",
                           "recorded_at": "2026-12-04T00:01:00Z"}
        records = {"workflow_run": [self.workflow_run()],
                   "HandoffV2": [handoff],
                   "HandoffAcknowledgementV2": [acknowledgement]}
        self.assertTrue(any("acknowledgement actor differs from recipient" in error
                            for error in validate_execution_graph(records)))

    def test_expired_handoff_requires_expired_at(self):
        handoff = {"identity": identity("handoff", "h1"),
                   "workflow_run_ref": ref("workflow_run", "r1"),
                   "sender_ref": ref("participant", "p1"),
                   "recipient_ref": ref("participant", "p2"),
                   "purpose": "Review findings", "status": "expired",
                   "input_refs": [ref("artifact", "findings", version="1.0")],
                   "expires_at": "2026-12-04T00:00:00Z",
                   "created_at": "2026-12-03T00:00:00Z"}
        self.assertTrue(any("expired_at" in error for error in validate_record("HandoffV2", handoff)))

    def test_handoff_expiry_cannot_precede_deadline(self):
        handoff = {"identity": identity("handoff", "h1"),
                   "workflow_run_ref": ref("workflow_run", "run-1"),
                   "sender_ref": ref("participant", "p1"),
                   "recipient_ref": ref("participant", "p2"),
                   "purpose": "Review findings", "status": "expired",
                   "input_refs": [ref("artifact", "findings", version="1.0")],
                   "expires_at": "2026-12-05T00:00:00Z",
                   "expired_at": "2026-12-04T00:00:00Z",
                   "created_at": "2026-12-04T00:00:00Z"}
        records = {"workflow_run": [self.workflow_run()], "HandoffV2": [handoff]}
        self.assertTrue(any("expired before its deadline" in error
                            for error in validate_execution_graph(records)))

    def test_core_internal_references_require_workspace(self):
        core = json.loads((ROOT / "schemas" / "core-v1.schema.json").read_text(encoding="utf-8"))
        validator = Draft202012Validator(
            {"$schema": core["$schema"], "$defs": core["$defs"], "$ref": "#/$defs/Task"},
            format_checker=FormatChecker(),
        )
        task = {"id": "t1", "workspace_id": "ws-a", "title": "Review",
                "objective": "Review a design", "owner": "owner",
                "decision_owner": "owner", "status": "ready",
                "created_at": "2026-12-04T00:00:00Z", "constraints": [],
                "context": [{"kind": "task", "id": "other-task"}]}
        self.assertTrue(list(validator.iter_errors(task)))
        task["context"] = [{"kind": "external", "id": "source",
                            "uri": "https://example.test/source"}]
        self.assertEqual([], list(validator.iter_errors(task)))
        task.pop("workspace_id")
        self.assertTrue(list(validator.iter_errors(task)))

    def test_core_internal_references_cannot_cross_workspace(self):
        validate_core = getattr(execution_contracts, "validate_core_workspace_references", None)
        self.assertTrue(callable(validate_core))
        task = {"id": "t1", "workspace_id": "ws-a",
                "context": [{"kind": "task", "id": "other-task", "workspace_id": "ws-b"}]}
        self.assertTrue(any("crosses workspace" in error for error in validate_core(task)))
        task["context"] = [{"kind": "external", "id": "source",
                            "uri": "https://example.test/source"}]
        self.assertEqual([], validate_core(task))

    def test_evidence_provenance_rejects_undeclared_fields(self):
        core = json.loads((ROOT / "schemas" / "core-v1.schema.json").read_text(encoding="utf-8"))
        validator = Draft202012Validator(
            {"$schema": core["$schema"], "$defs": core["$defs"], "$ref": "#/$defs/Evidence"},
            format_checker=FormatChecker(),
        )
        evidence = {"id": "e1", "workspace_id": "ws-a", "source_type": "file",
                    "captured_at": "2026-12-04T00:00:00Z",
                    "provenance": {"actor": "reviewer", "unexpected": "value"}}
        self.assertTrue(list(validator.iter_errors(evidence)))

    def test_deferred_decision_keeps_task_awaiting_review(self):
        transition = getattr(execution_contracts, "validate_task_decision_transition", None)
        self.assertTrue(callable(transition))
        self.assertTrue(transition("awaiting_review", "defer", "completed"))
        self.assertEqual([], transition("awaiting_review", "defer", "awaiting_review"))

    def test_optional_stage_may_be_skipped_without_waiver(self):
        stage = {"identity": identity("stage_run", "s1"),
                 "workflow_run_ref": ref("workflow_run", "r1"),
                 "stage_definition_ref": ref("stage_definition", "d1", version="1.0"),
                 "status": "skipped", "required": False,
                 "skip_policy": "optional_only", "created_at": "2026-12-04T00:00:00Z"}
        self.assertEqual([], validate_record("StageRunV2", stage))

    def test_optional_skipped_stage_cannot_bypass_policy_with_waiver_reference(self):
        stage = {"identity": identity("stage_run", "s1"),
                 "workflow_run_ref": ref("workflow_run", "r1"),
                 "stage_definition_ref": ref("stage_definition", "d1", version="1.0"),
                 "status": "skipped", "required": False, "skip_policy": "explicit_waiver",
                 "waiver_ref": ref("stage_skip_waiver", "nonexistent"),
                 "skip_reason": "Approved", "waived_at": "2026-12-04T00:00:00Z",
                 "created_at": "2026-12-04T00:00:00Z"}
        with self.subTest(check="schema"):
            self.assertTrue(validate_record("StageRunV2", stage))
        with self.subTest(check="graph"):
            self.assertTrue(any("optional" in e for e in validate_execution_graph({
                "StageRunV2": [stage]})))

    def test_skipped_stage_requires_explicit_waiver(self):
        stage = {"identity": identity("stage_run", "s1"),
                 "workflow_run_ref": ref("workflow_run", "r1"),
                 "stage_definition_ref": ref("stage_definition", "d1", version="1.0"),
                 "status": "skipped", "required": True,
                 "skip_policy": "optional_only", "created_at": "2026-12-04T00:00:00Z"}
        self.assertTrue(validate_record("StageRunV2", stage))

    def test_event_requires_actor_type_recorded_time_and_schema_version(self):
        event = {"identity": identity("workflow_event", "e1"),
                 "entity_ref": ref("task", "t1"), "event_type": "task.created",
                 "actor": "alice", "occurred_at": "2026-12-04T00:00:00Z",
                 "correlation_id": "c1", "causation_id": None}
        self.assertTrue(validate_record("WorkflowEventV2", event))

    def test_assignment_rejects_cross_run_stage(self):
        other_stage = {"identity": identity("stage_run", "stage-run-1"),
                       "workflow_run_ref": ref("workflow_run", "run-2")}
        records = {"task": [self.task], "workflow_run": [self.run, {"identity": identity("workflow_run", "run-2")}],
                   "stage_run": [other_stage], "AssignmentV2": [self.assignment]}
        errors = validate_execution_graph(records)
        self.assertTrue(any("stage run belongs to a different workflow run" in e for e in errors))

    def test_assignment_requires_stage_slot_pin(self):
        stage = {"identity": identity("stage_run", "stage-run-1"),
                 "workflow_run_ref": ref("workflow_run", "run-1")}
        records = {"task": [self.task], "workflow_run": [self.workflow_run()],
                   "stage_run": [stage], "AssignmentV2": [self.assignment]}
        self.assertTrue(any("role slot is not allowed by the stage run" in error
                            for error in validate_execution_graph(records)))

    def test_invocation_rejects_assignment_run_mismatch(self):
        invocation = {"identity": identity("invocation", "i1"),
                      "workflow_run_ref": ref("workflow_run", "run-2"),
                      "stage_run_ref": ref("stage_run", "stage-run-1"),
                      "assignment_ref": ref("assignment", "assignment-1"),
                      "participant_binding_ref": ref("participant_binding", "b1"),
                      "context_snapshot_ref": ref("context_snapshot", "c1"),
                      "input_refs": [], "output_contract_ref": ref("output_contract", "o1"),
                      "deadline": "2026-12-04T00:00:00Z",
                      "budget": {"max_attempts": 2, "max_duration_seconds": 600},
                      "status": "created", "created_at": "2026-12-04T00:00:00Z"}
        records = {"AssignmentV2": [self.assignment],
                   "workflow_run": [self.run, {"identity": identity("workflow_run", "run-2")}],
                   "stage_run": [self.stage], "InvocationV2": [invocation]}
        self.assertTrue(any("assignment/workflow run mismatch" in e
                            for e in validate_execution_graph(records)))

    def test_attempt_ordinals_are_unique_per_invocation(self):
        invocation = {"identity": identity("invocation", "i1"), "participant_binding_ref": ref("participant_binding", "b1")}
        attempt = {"identity": identity("attempt", "a1"),
                   "invocation_ref": ref("invocation", "i1"), "ordinal": 1,
                   "status": "running", "started_at": "2026-12-04T00:00:00Z",
                   "binding_ref": ref("participant_binding", "b1"),
                   "input_digest": "a" * 64}
        second = copy.deepcopy(attempt)
        second["identity"] = identity("attempt", "a2")
        records = {"invocation": [invocation], "AttemptV2": [attempt, second]}
        self.assertTrue(any("duplicate attempt ordinal" in e for e in validate_execution_graph(records)))

    def test_event_rejects_cross_workspace_entity(self):
        event = {"identity": identity("workflow_event", "e1"),
                 "entity_ref": ref("task", "t1", workspace="ws-b"),
                 "event_type": "task.updated", "actor": "service",
                 "actor_type": "service", "occurred_at": "2026-12-04T00:00:00Z",
                 "recorded_at": "2026-12-04T00:00:01Z", "correlation_id": "c1",
                 "causation_id": None, "schema_version": "2.0"}
        records = {"task": [self.task], "WorkflowEventV2": [event]}
        self.assertTrue(any("unresolved task reference" in e
                            for e in validate_execution_graph(records)))

    def test_agent_cannot_author_lifecycle_transition(self):
        event = {"identity": identity("workflow_event", "e1"),
                 "entity_ref": ref("task", "task-1"), "event_type": "lifecycle.transition",
                 "actor": "agent-1", "actor_type": "agent",
                 "occurred_at": "2026-12-04T00:00:00Z",
                 "recorded_at": "2026-12-04T00:00:01Z", "correlation_id": "c1",
                 "causation_id": None, "schema_version": "2.0"}
        records = {"task": [self.task], "WorkflowEventV2": [event]}
        self.assertTrue(any("cannot author lifecycle transitions" in e
                            for e in validate_execution_graph(records)))

    def test_delivered_handoff_requires_receipt(self):
        handoff = {"identity": identity("handoff", "h1"),
                   "workflow_run_ref": ref("workflow_run", "r1"),
                   "sender_ref": ref("participant", "p1"),
                   "recipient_ref": ref("participant", "p2"),
                   "purpose": "Review findings", "status": "delivered",
                   "input_refs": [ref("artifact", "findings", version="1.0")],
                   "expires_at": "2026-12-05T00:00:00Z",
                   "delivered_at": "2026-12-04T00:00:00Z",
                   "created_at": "2026-12-04T00:00:00Z"}
        self.assertTrue(any("delivery_receipt_ref" in error
                            for error in validate_record("HandoffV2", handoff)))

    def test_declined_handoff_requires_delivery_receipt(self):
        handoff = {"identity": identity("handoff", "h1"),
                   "workflow_run_ref": ref("workflow_run", "r1"),
                   "sender_ref": ref("participant", "p1"),
                   "recipient_ref": ref("participant", "p2"),
                   "purpose": "Review findings", "status": "declined",
                   "input_refs": [ref("artifact", "findings", version="1.0")],
                   "expires_at": "2026-12-05T00:00:00Z",
                   "acknowledgement_ref": ref("handoff_acknowledgement", "ack-1"),
                   "created_at": "2026-12-04T00:00:00Z"}
        self.assertTrue(any("delivery_receipt_ref" in error
                            for error in validate_record("HandoffV2", handoff)))


class DeferredDecisionBoundaryTests(unittest.TestCase):
    def test_defer_cannot_complete_from_a_non_review_state(self):
        from scripts.validate_execution_contracts import validate_task_decision_transition

        errors = validate_task_decision_transition("ready", "defer", "completed")
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
