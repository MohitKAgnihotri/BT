import copy
import contextlib
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("validate_config", ROOT / "scripts" / "validate_config.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class SemanticValidationTests(unittest.TestCase):
    def setUp(self):
        bundle = ROOT / "examples" / "technical-design-review"
        self.roles = module.load(bundle / "roles.json")
        self.squad = module.load(bundle / "squad.json")
        self.workflow = module.load(bundle / "workflow.json")
        self.task = module.load(ROOT / "examples" / "technical-design-review.json")

    def errors(self):
        return module.semantic_errors(self.roles, self.squad, self.workflow, self.task)

    def schema_errors(self, schema_name, instance):
        schema = module.load(ROOT / "schemas" / schema_name)
        return module.schema_errors(instance, schema, schema_name)

    def nested_schema_messages(self, schema_name, instance):
        schema = module.load(ROOT / "schemas" / schema_name)
        validator = module.Draft202012Validator(schema)
        messages = []

        def collect(error):
            messages.append(error.message)
            for child in error.context:
                collect(child)

        for error in validator.iter_errors(instance):
            collect(error)
        return messages

    def test_reference_bundle_is_valid(self):
        self.assertEqual([], self.errors())

    def test_cli_validates_every_assignment_against_core_schema(self):
        original_load = module.load
        path = ROOT / "examples" / "technical-design-review.json"
        for index in range(len(self.task["assignments"])):
            with self.subTest(assignment=index):
                task_bundle = copy.deepcopy(self.task)
                for assignment in task_bundle["assignments"]:
                    assignment["workspace_id"] = task_bundle["task"]["workspace_id"]
                del task_bundle["assignments"][index]["question"]
                output, errors = io.StringIO(), io.StringIO()
                with patch.object(module, "load", side_effect=lambda p: (
                        task_bundle if p == path else original_load(p))), \
                        contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    result = module.main()
                self.assertEqual(1, result)
                self.assertIn("question", errors.getvalue())

    def test_core_configuration_rejects_cross_workspace_context(self):
        self.task["task"]["context"] = [
            {"kind": "artifact", "id": "other", "workspace_id": "other-workspace"}]
        self.assertTrue(any("crosses workspace" in e for e in self.errors()))

    def test_assignment_workspace_must_match_owning_task(self):
        self.task["assignments"][0]["workspace_id"] = "other-workspace"
        self.assertTrue(any("workspace" in e for e in self.errors()))

    def test_independent_first_passes_cannot_receive_peer_findings(self):
        investigation = self.workflow["stages"][1]
        first = copy.deepcopy(investigation)
        first.update(id="architecture-first", target_slots=["architecture"],
                     produces=["architecture-findings"])
        investigation["target_slots"] = ["implementation", "risk"]
        investigation["produces"] = ["implementation-findings", "risk-register"]
        investigation["depends_on"] = [
            {"stage_id": "architecture-first", "condition": {"type": "success"}}]
        investigation["required_inputs"].append("architecture-findings")
        self.workflow["stages"].insert(1, first)
        self.assertEqual([], self.schema_errors("workflow-v1.schema.json", self.workflow))
        self.assertTrue(any("CFG-010" in e for e in self.errors()))

    def test_dependency_condition_requires_type_specific_fields(self):
        self.workflow["stages"][1]["depends_on"] = [
            {"stage_id": "plan", "condition": {"type": "output_type"}}
        ]
        messages = self.nested_schema_messages("workflow-v1.schema.json", self.workflow)
        self.assertTrue(any("'output_type' is a required property" == message for message in messages))

    def test_dependency_conditions_accept_all_documented_types(self):
        dependency_conditions = [
            {"type": "success"},
            {"type": "output_type", "output_type": "review-plan"},
            {"type": "completed_members_minimum", "minimum_completed_members": 2},
            {"type": "human_waiver", "waiver_scope": "plan"},
        ]
        self.workflow["stages"][1]["depends_on"] = [
            {"stage_id": "plan", "condition": condition}
            for condition in dependency_conditions
        ]
        self.assertEqual([], self.schema_errors("workflow-v1.schema.json", self.workflow))

    def test_dependency_output_type_must_be_produced(self):
        dependency = self.workflow["stages"][2]["depends_on"][0]
        dependency["condition"] = {"type": "output_type", "output_type": "missing-output"}
        self.assertTrue(any("CFG-016" in error for error in self.errors()))

    def test_completed_member_minimum_cannot_exceed_stage_capacity(self):
        dependency = self.workflow["stages"][2]["depends_on"][0]
        dependency["condition"] = {
            "type": "completed_members_minimum",
            "minimum_completed_members": 4,
        }
        self.assertTrue(any("CFG-016" in error for error in self.errors()))

    def test_human_waiver_dependency_requires_workflow_support(self):
        dependency = self.workflow["stages"][4]["depends_on"][0]
        dependency["condition"] = {"type": "human_waiver", "waiver_scope": "synthesis"}
        self.workflow["completion_policy"]["allow_explicit_waiver"] = False
        self.assertTrue(any("CFG-013" in error for error in self.errors()))

    def test_required_stage_cannot_allow_optional_failure(self):
        self.workflow["stages"][0]["failure_policy"] = "allow_optional_failure"
        self.assertTrue(any("CFG-013" in error for error in self.errors()))

    def test_required_stage_cannot_use_optional_only_skip_policy(self):
        self.workflow["stages"][0]["skip_policy"] = "optional_only"
        self.assertTrue(any("CFG-013" in error for error in self.errors()))

    def test_explicit_waiver_skip_requires_workflow_support(self):
        self.workflow["stages"][0]["skip_policy"] = "explicit_waiver"
        self.workflow["completion_policy"]["allow_explicit_waiver"] = False
        self.assertTrue(any("CFG-013" in error for error in self.errors()))

    def test_duplicate_stage_dependency_is_rejected(self):
        self.workflow["stages"][1]["depends_on"].append(
            copy.deepcopy(self.workflow["stages"][1]["depends_on"][0])
        )
        self.assertTrue(any("CFG-006" in error and "duplicate" in error for error in self.errors()))

    def test_stage_requires_requiredness_and_skip_policy(self):
        for stage in self.workflow["stages"]:
            stage.pop("required", None)
            stage.pop("skip_policy", None)
        errors = self.schema_errors("workflow-v1.schema.json", self.workflow)
        self.assertTrue(any("required" in error for error in errors))
        self.assertTrue(any("skip_policy" in error for error in errors))

    def test_checkpoint_requires_versioned_artifact_and_rationale(self):
        checkpoint = self.workflow["stages"][4]["human_checkpoint"]
        checkpoint.pop("artifact_ref")
        checkpoint.pop("rationale_required")
        errors = self.schema_errors("workflow-v1.schema.json", self.workflow)
        self.assertTrue(any("artifact_ref" in error for error in errors))
        self.assertTrue(any("rationale_required" in error for error in errors))

    def test_required_stage_success_cannot_be_disabled(self):
        self.workflow["completion_policy"]["required_stages_must_succeed"] = False
        errors = self.schema_errors("workflow-v1.schema.json", self.workflow)
        self.assertTrue(errors)

    def test_squad_workflow_ref_requires_matching_version(self):
        self.squad["workflow_ref"] = {
            "id": self.workflow["id"],
            "version": "9.9",
            "path": "./workflow.json",
        }
        errors = module.semantic_errors(self.roles, self.squad, self.workflow, self.task)
        self.assertTrue(any("CFG-005" in error and "version" in error for error in errors))

    def test_squad_cardinality_rejects_min_above_max(self):
        self.squad["members"][0]["min_participants"] = 5
        self.squad["members"][0]["max_participants"] = 2
        self.assertTrue(any("CFG-003" in error for error in self.errors()))

    def test_unknown_role_is_rejected(self):
        self.squad["members"][0]["role_id"] = "missing-role"
        self.assertTrue(any("CFG-002" in e for e in self.errors()))

    def test_duplicate_slot_is_rejected(self):
        self.squad["members"][1]["slot_id"] = self.squad["members"][0]["slot_id"]
        self.assertTrue(any("CFG-003" in e for e in self.errors()))

    def test_unknown_target_is_rejected(self):
        self.workflow["stages"][0]["target_slots"] = ["not-a-slot"]
        self.assertTrue(any("CFG-005" in e for e in self.errors()))

    def test_cycle_is_rejected(self):
        self.workflow["stages"][0]["depends_on"] = ["close-out"]
        self.assertTrue(any("CFG-006" in e for e in self.errors()))

    def test_missing_producer_is_rejected(self):
        self.workflow["stages"][3]["required_inputs"].append("unproduced-input")
        self.assertTrue(any("CFG-008" in e for e in self.errors()))

    def test_human_checkpoint_is_mandatory(self):
        self.workflow["stages"][4]["human_checkpoint"]["required"] = False
        self.assertTrue(any("CFG-012" in e for e in self.errors()))

    def test_assignment_dependency_cycle_is_rejected(self):
        self.task["assignments"][0]["depends_on"] = ["assignment:implementation"]
        self.task["assignments"][1]["depends_on"] = ["assignment:architecture"]
        self.assertTrue(any("CFG-006" in e for e in self.errors()))

    def test_stale_assignment_role_is_rejected(self):
        self.task["assignments"][0]["role_id"] = "domain-specialist-architecture"
        self.assertTrue(any("CFG-002" in e for e in self.errors()))


class WorkflowReferencePathTests(unittest.TestCase):
    def test_bundle_validates_the_workflow_at_workflow_ref_path(self):
        import contextlib
        import io
        import json
        import shutil
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from scripts import validate_config

        source = Path(__file__).resolve().parents[1] / "examples" / "technical-design-review"
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle = Path(temp_dir)
            for filename in ("roles.json", "squad.json", "workflow.json"):
                shutil.copy(source / filename, bundle / filename)

            alternate = json.loads((bundle / "workflow.json").read_text(encoding="utf-8"))
            del alternate["stages"]
            (bundle / "workflow-alt.json").write_text(json.dumps(alternate), encoding="utf-8")
            squad_path = bundle / "squad.json"
            squad = json.loads(squad_path.read_text(encoding="utf-8"))
            squad["workflow_ref"]["path"] = "workflow-alt.json"
            squad_path.write_text(json.dumps(squad), encoding="utf-8")

            errors = io.StringIO()
            with patch.object(validate_config, "BUNDLE", bundle), contextlib.redirect_stderr(errors):
                result = validate_config.main()

            self.assertEqual(1, result)
            self.assertTrue(errors.getvalue())


if __name__ == "__main__":
    unittest.main()
