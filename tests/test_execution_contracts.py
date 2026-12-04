import copy
import unittest
from scripts.validate_execution_contracts import load_schema, validate_record, validate_execution_graph, map_v1_decision_status


def identity(kind, local, workspace="ws-a"):
    return {"workspace_id": workspace, "entity_type": kind, "local_id": local}


def ref(kind, local, entity_type=None, workspace="ws-a"):
    return {"kind": kind, "identity": identity(entity_type or kind, local, workspace)}


class ExecutionContractTests(unittest.TestCase):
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
                           "role_ref": ref("role", "architect"),
                           "question": "Review the design", "status": "pending",
                           "depends_on": []}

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
                    "rationale": "Awaiting review", "artifact_refs": [],
                    "recorded_at": "2026-12-04T00:00:00Z"}
        self.assertEqual([], validate_record("DecisionV2", decision))
        decision["outcome"] = "accept"
        self.assertTrue(validate_record("DecisionV2", decision))

    def test_recorded_decision_requires_outcome(self):
        decision = {"identity": identity("decision", "d1"),
                    "task_ref": ref("task", "t1"),
                    "task_iteration_ref": ref("task_iteration", "ti1"),
                    "decision_owner": "human-owner", "record_status": "recorded",
                    "rationale": "Accepted", "artifact_refs": [],
                    "recorded_at": "2026-12-04T00:00:00Z"}
        self.assertTrue(validate_record("DecisionV2", decision))

    def test_optional_stage_may_be_skipped_without_waiver(self):
        stage = {"identity": identity("stage_run", "s1"),
                 "workflow_run_ref": ref("workflow_run", "r1"),
                 "stage_definition_ref": ref("stage_definition", "d1"),
                 "status": "skipped", "required": False,
                 "skip_policy": "optional_only", "created_at": "2026-12-04T00:00:00Z"}
        self.assertEqual([], validate_record("StageRunV2", stage))

    def test_skipped_stage_requires_explicit_waiver(self):
        stage = {"identity": identity("stage_run", "s1"),
                 "workflow_run_ref": ref("workflow_run", "r1"),
                 "stage_definition_ref": ref("stage_definition", "d1"),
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
                   "created_at": "2026-12-04T00:00:00Z"}
        self.assertTrue(validate_record("HandoffV2", handoff))


if __name__ == "__main__":
    unittest.main()
