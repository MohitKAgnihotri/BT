import copy
import json
from pathlib import Path
import unittest
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]


class ContextSnapshotContractTests(unittest.TestCase):
    def setUp(self):
        self.schema = json.loads(
            (ROOT / "schemas" / "context-snapshot-v1.schema.json").read_text(encoding="utf-8")
        )
        self.snapshot = {
            "id": "context-1",
            "workspace_id": "workspace-1",
            "captured_at": "2026-12-04T10:00:00Z",
            "items": [
                {
                    "reference": "file://design.md",
                    "content_digest": "a" * 64,
                    "source_version": "v1",
                    "classification": "internal",
                    "trust_label": "trusted",
                    "acl_decision_ref": "acl-1",
                }
            ],
            "digest": "b" * 64,
            "policy_version": "1.0",
        }

    def errors(self, snapshot):
        validator = Draft202012Validator(self.schema, format_checker=FormatChecker())
        return list(validator.iter_errors(snapshot))

    def test_context_item_rejects_empty_reference(self):
        snapshot = copy.deepcopy(self.snapshot)
        snapshot["items"][0]["reference"] = ""
        self.assertTrue(self.errors(snapshot))

    def test_context_item_rejects_empty_source_version(self):
        snapshot = copy.deepcopy(self.snapshot)
        snapshot["items"][0]["source_version"] = ""
        self.assertTrue(self.errors(snapshot))

    def test_context_item_rejects_empty_acl_decision_ref(self):
        snapshot = copy.deepcopy(self.snapshot)
        snapshot["items"][0]["acl_decision_ref"] = ""
        self.assertTrue(self.errors(snapshot))


if __name__ == "__main__":
    unittest.main()
