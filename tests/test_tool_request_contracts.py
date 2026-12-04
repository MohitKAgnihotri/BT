import copy
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]


class ToolRequestContractTests(unittest.TestCase):
    def setUp(self):
        self.schema = json.loads(
            (ROOT / "schemas" / "tool-request-v1.schema.json").read_text(encoding="utf-8")
        )
        self.now = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
        self.request = {
            "id": "request-1",
            "workflow_run_id": "run-1",
            "invocation_id": "invocation-1",
            "principal_ref": "participant:agent-1",
            "capability": "repo.write",
            "tool_id": "git",
            "action": "commit",
            "target": "repo:BT",
            "arguments_digest": "a" * 64,
            "scope": "workspace:ws-1",
            "policy_version": "policy-2",
            "requested_at": "2026-12-04T09:00:00Z",
            "approval_ref": "approval-1",
        }
        self.approval = {
            "id": "approval-1",
            "principal_ref": "participant:agent-1",
            "capability": "repo.write",
            "tool_id": "git",
            "action": "commit",
            "arguments_digest": "a" * 64,
            "target": "repo:BT",
            "scope": "workspace:ws-1",
            "policy_version": "policy-2",
            "approved_by": {
                "principal_ref": "principal:owner",
                "actor_type": "human",
            },
            "issued_at": "2026-12-04T08:00:00Z",
            "expires_at": "2026-12-04T11:00:00Z",
            "single_use": True,
            "status": "approved",
        }

    def errors(self, record, schema):
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        return list(validator.iter_errors(record))

    def validate_approval(self, request, approval, approval_required=True):
        from importlib import util

        module_spec = util.find_spec("scripts.validate_tool_request_contracts")
        self.assertIsNotNone(module_spec, "approval contract validator module must exist")
        from scripts.validate_tool_request_contracts import validate_tool_approval

        return validate_tool_approval(request, approval, approval_required, self.now)

    def test_request_schema_requires_scope_and_policy_version(self):
        required = set(self.schema["required"])
        self.assertIn("scope", required)
        self.assertIn("policy_version", required)

    def test_schema_defines_exact_action_approval_record(self):
        self.assertIn("ApprovalV1", self.schema.get("$defs", {}))

    def test_approval_requires_a_human_approver(self):
        approval = copy.deepcopy(self.approval)
        approval["approved_by"] = {
            "principal_ref": "principal:owner",
            "actor_type": "human",
        }
        self.assertEqual([], self.validate_approval(self.request, approval))
        approval["approved_by"]["actor_type"] = "agent"
        self.assertTrue(self.validate_approval(self.request, approval))

    def test_approval_binds_all_request_fields(self):
        self.assertEqual([], self.validate_approval(self.request, self.approval))
        bindings = {
            "principal_ref": "participant:other",
            "action": "delete",
            "arguments_digest": "b" * 64,
            "target": "repo:other",
            "scope": "workspace:other",
            "policy_version": "policy-3",
        }
        for field, value in bindings.items():
            with self.subTest(field=field):
                request = copy.deepcopy(self.request)
                request[field] = value
                self.assertTrue(self.validate_approval(request, self.approval))

    def test_approval_is_bound_to_tool_and_capability(self):
        for field, value in (("tool_id", "shell"), ("capability", "repo.delete")):
            with self.subTest(field=field):
                request = copy.deepcopy(self.request)
                request[field] = value
                self.assertTrue(self.validate_approval(request, self.approval))

    def test_required_approval_cannot_be_missing(self):
        request = copy.deepcopy(self.request)
        request.pop("approval_ref")
        self.assertTrue(self.validate_approval(request, None))

    def test_expired_approval_is_rejected(self):
        approval = copy.deepcopy(self.approval)
        approval["expires_at"] = "2026-12-04T09:59:59Z"
        self.assertTrue(self.validate_approval(self.request, approval))

    def test_consumed_approval_cannot_be_replayed(self):
        approval = copy.deepcopy(self.approval)
        approval.update({
            "status": "consumed",
            "consumed_at": "2026-12-04T09:30:00Z",
            "consumed_by_request_id": "request-0",
        })
        self.assertTrue(self.validate_approval(self.request, approval))

    def test_changed_arguments_require_new_approval(self):
        request = copy.deepcopy(self.request)
        request["arguments_digest"] = "c" * 64
        self.assertTrue(self.validate_approval(request, self.approval))

    def test_unrequired_action_does_not_invent_approval(self):
        request = copy.deepcopy(self.request)
        request.pop("approval_ref")
        self.assertEqual([], self.validate_approval(request, None, approval_required=False))

    def test_naive_timestamps_are_rejected_without_crash(self):
        approval = copy.deepcopy(self.approval)
        approval["expires_at"] = "2099-01-02T00:00:00"
        self.assertTrue(self.validate_approval(self.request, approval))

    def test_invalid_timestamp_format_is_rejected(self):
        approval = copy.deepcopy(self.approval)
        approval["expires_at"] = "not-a-timestamp"
        self.assertTrue(self.validate_approval(self.request, approval))

    def test_self_approval_is_rejected(self):
        approval = copy.deepcopy(self.approval)
        approval["approved_by"]["principal_ref"] = self.request["principal_ref"]
        errors = self.validate_approval(self.request, approval)
        self.assertTrue(any("requesting principal" in error for error in errors))

    def test_future_issued_at_is_rejected(self):
        approval = copy.deepcopy(self.approval)
        approval["issued_at"] = "2026-12-04T11:30:00Z"
        errors = self.validate_approval(self.request, approval)
        self.assertTrue(any("future" in error for error in errors))

    def test_valid_approval_still_passes(self):
        self.assertEqual([], self.validate_approval(self.request, self.approval))


if __name__ == "__main__":
    unittest.main()
