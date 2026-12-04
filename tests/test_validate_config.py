import copy
import importlib.util
from pathlib import Path
import unittest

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

    def test_reference_bundle_is_valid(self):
        self.assertEqual([], self.errors())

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


if __name__ == "__main__":
    unittest.main()
