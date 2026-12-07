import unittest
from datetime import datetime, timezone

from bt_runtime.security.ports import (
    AuthenticatedPrincipal, AuthorizationDecision, InvocationBinding, ResourceDescriptor,
    ToolDefinition,
)
from bt_runtime.security.services import ContextService, ToolGatewayService, canonical_digest


class FakeIdentity:
    def authenticate(self, credential):
        if credential != "valid":
            raise PermissionError("invalid credential")
        return AuthenticatedPrincipal("alice", "human")


class FakePolicy:
    def __init__(self):
        self.denied_phase = None
        self.calls = []
        self.allowed = True
        self.deny_action_after_execute = False
    def authorize_read(self, principal, resource, workspace_id, phase):
        self.calls.append((resource.reference, phase))
        allowed = self.allowed and phase != self.denied_phase
        return AuthorizationDecision(allowed, "allowed" if allowed else "revoked",
                                     "policy/1", f"decision:policy/1")
    def authorize_action(self, principal, resource, capability, now):
        allowed = self.allowed and not self.deny_action_after_execute
        return AuthorizationDecision(allowed, "allowed" if allowed else "denied",
                                     "policy/1", "decision:policy/1")


class FakeCatalog:
    def __init__(self, resource): self.resource = resource
    def describe(self, reference): return self.resource if reference == self.resource.reference else None


class FakeSource:
    def __init__(self): self.calls = []
    def read(self, resource): self.calls.append(resource.reference); return {"safe": True}


class FakeSnapshots:
    def __init__(self): self.items = {}
    def put_if_absent(self, snapshot):
        if snapshot["id"] in self.items: raise ValueError("snapshot already exists")
        self.items[snapshot["id"]] = dict(snapshot)


class FakeAudit:
    def __init__(self): self.events = []
    def append(self, event): self.events.append(dict(event))


class FakeInvocations:
    def get_binding(self, invocation_id):
        if invocation_id != "inv-1": return None
        return InvocationBinding("inv-1", "alice", "run-1", "ws-1", "task-1", "active")


class FakeRegistry:
    def resolve(self, tool_id, action):
        return ToolDefinition("repo", "read", "artifact.read") if (tool_id, action) == ("repo", "read") else None


class FakeApprovals:
    def validate_and_consume(self, approval_ref, expected, now): return False


class FakeExecutor:
    def __init__(self): self.calls = []
    def execute(self, definition, arguments, idempotency_key=None):
        self.calls.append((definition, arguments)); return {"ok": True}


class RuntimeSecurityServiceTests(unittest.TestCase):
    def setUp(self):
        self.resource = ResourceDescriptor("doc-1", "ws-1", "task-1", "v1", "internal", "trusted")
        self.policy, self.source, self.audit = FakePolicy(), FakeSource(), FakeAudit()

    def context_service(self):
        return ContextService(FakeIdentity(), self.policy, FakeCatalog(self.resource), self.source,
                              FakeSnapshots(), self.audit)

    def test_context_authorizes_before_fetch_and_before_delivery(self):
        snapshot = self.context_service().assemble("valid", ["doc-1"], "ws-1", "snap-1")
        self.assertEqual(["doc-1"], self.source.calls)
        self.assertEqual([("doc-1", "before_retrieval"), ("doc-1", "before_delivery"),
                          ("doc-1", "before_snapshot_delivery")], self.policy.calls)
        self.assertEqual(64, len(snapshot["digest"]))

    def test_final_snapshot_drops_earlier_item_revoked_during_later_retrieval(self):
        second = ResourceDescriptor("doc-2", "ws-1", "task-1", "v1", "internal", "trusted")
        resources = {"doc-1": self.resource, "doc-2": second}
        class Catalog:
            def describe(inner, reference):
                return resources.get(reference)
        class RevokingSource(FakeSource):
            def read(inner, resource):
                if resource.reference == "doc-2":
                    self.policy.allowed = False
                return super().read(resource)
        snapshots = FakeSnapshots()
        service = ContextService(FakeIdentity(), self.policy, Catalog(), RevokingSource(),
                                 snapshots, self.audit)
        snapshot = service.assemble("valid", ["doc-1", "doc-2"], "ws-1", "snap-revoked")
        self.assertEqual([], snapshot["items"])
        self.assertEqual([], snapshots.items["snap-revoked"]["items"])

    def test_context_denial_before_retrieval_does_not_fetch(self):
        self.policy.denied_phase = "before_retrieval"
        self.context_service().assemble("valid", ["doc-1"], "ws-1", "snap-1")
        self.assertEqual([], self.source.calls)

    def test_context_revocation_before_delivery_drops_content(self):
        self.policy.denied_phase = "before_delivery"
        snapshot = self.context_service().assemble("valid", ["doc-1"], "ws-1", "snap-1")
        self.assertEqual([], snapshot["items"])
        self.assertEqual(["doc-1"], self.source.calls)

    def test_context_rejects_mixed_policy_versions_within_one_snapshot(self):
        class ChangingPolicy(FakePolicy):
            def authorize_read(inner, principal, resource, workspace_id, phase):
                decision = super(ChangingPolicy, inner).authorize_read(principal, resource, workspace_id, phase)
                version = "policy/1" if phase == "before_retrieval" else "policy/2"
                return AuthorizationDecision(decision.allowed, decision.reason, version, "decision:" + version)
        service = ContextService(FakeIdentity(), ChangingPolicy(), FakeCatalog(self.resource),
            self.source, FakeSnapshots(), self.audit)
        with self.assertRaises(RuntimeError):
            service.assemble("valid", ["doc-1"], "ws-1", "snap-mixed")
    def test_snapshot_id_cannot_be_overwritten(self):
        service = self.context_service()
        service.assemble("valid", ["doc-1"], "ws-1", "snap-1")
        with self.assertRaises(ValueError): service.assemble("valid", ["doc-1"], "ws-1", "snap-1")

    def test_tool_request_denies_without_identity_and_never_executes(self):
        executor = FakeExecutor()
        gateway = ToolGatewayService(FakeIdentity(), self.policy, FakeCatalog(self.resource),
            FakeInvocations(), FakeRegistry(), FakeApprovals(), executor, self.audit)
        args = {"path": "a"}
        request = {"id":"req-1", "workflow_run_id":"run-1", "invocation_id":"inv-1",
            "principal_ref":"alice", "capability":"artifact.read", "tool_id":"repo", "action":"read",
            "target":"doc-1", "arguments_digest":canonical_digest(args),
            "scope":"task-1", "policy_version":"policy/1",
            "requested_at":datetime.now(timezone.utc).isoformat()}
        result = gateway.execute("bad", request, args)
        self.assertEqual("denied", result["decision"])
        self.assertEqual([], executor.calls)

    def test_tool_result_is_withheld_when_capability_is_revoked_during_execution(self):
        class RevokingExecutor:
            def execute(inner, definition, arguments, idempotency_key=None):
                self.policy.deny_action_after_execute = True
                return {"private": "result"}
        gateway = ToolGatewayService(FakeIdentity(), self.policy, FakeCatalog(self.resource),
            FakeInvocations(), FakeRegistry(), FakeApprovals(), RevokingExecutor(), self.audit)
        args = {"path": "a"}
        request = {"id":"req-2", "workflow_run_id":"run-1", "invocation_id":"inv-1",
            "principal_ref":"alice", "capability":"artifact.read", "tool_id":"repo", "action":"read",
            "target":"doc-1", "arguments_digest":canonical_digest(args),
            "scope":"task-1", "policy_version":"policy/1",
            "requested_at":datetime.now(timezone.utc).isoformat()}
        result = gateway.execute("valid", request, args)
        self.assertEqual("action_revoked_before_result_delivery", result["reason"])
        self.assertNotIn("result", result)
    def test_tool_gateway_checks_request_digest_and_invocation_binding(self):
        executor = FakeExecutor()
        gateway = ToolGatewayService(FakeIdentity(), self.policy, FakeCatalog(self.resource),
            FakeInvocations(), FakeRegistry(), FakeApprovals(), executor, self.audit)
        request = {"id":"req-1", "workflow_run_id":"run-1", "invocation_id":"inv-1",
            "principal_ref":"alice", "capability":"artifact.read", "tool_id":"repo", "action":"read",
            "target":"doc-1", "arguments_digest":canonical_digest({"path":"a"}),
            "scope":"task-1", "policy_version":"policy/1",
            "requested_at":datetime.now(timezone.utc).isoformat()}
        result = gateway.execute("valid", request, {"path":"tampered"})
        self.assertEqual("arguments_digest_mismatch", result["reason"])
        self.assertEqual([], executor.calls)

    def _tool_gateway(self, executor):
        return ToolGatewayService(FakeIdentity(), self.policy, FakeCatalog(self.resource),
            FakeInvocations(), FakeRegistry(), FakeApprovals(), executor, self.audit)

    def _valid_request(self, args):
        return {"id":"req-x", "workflow_run_id":"run-1", "invocation_id":"inv-1",
            "principal_ref":"alice", "capability":"artifact.read", "tool_id":"repo", "action":"read",
            "target":"doc-1", "arguments_digest":canonical_digest(args),
            "scope":"task-1", "policy_version":"policy/1",
            "requested_at":datetime.now(timezone.utc).isoformat()}

    def test_request_scope_mismatch_is_denied(self):
        executor = FakeExecutor()
        gateway = self._tool_gateway(executor)
        args = {"path": "a"}
        request = self._valid_request(args)
        request["scope"] = "task-2"
        result = gateway.execute("valid", request, args)
        self.assertEqual("request_scope_mismatch", result["reason"])
        self.assertEqual([], executor.calls)

    def test_request_policy_version_mismatch_is_denied(self):
        executor = FakeExecutor()
        gateway = self._tool_gateway(executor)
        args = {"path": "a"}
        request = self._valid_request(args)
        request["policy_version"] = "policy/stale"
        result = gateway.execute("valid", request, args)
        self.assertEqual("policy_version_mismatch", result["reason"])
        self.assertEqual([], executor.calls)

    def test_audit_records_execution_state_when_result_withheld(self):
        class RevokingExecutor:
            def execute(inner, definition, arguments, idempotency_key=None):
                self.policy.deny_action_after_execute = True
                return {"private": "result"}
        gateway = self._tool_gateway(RevokingExecutor())
        args = {"path": "a"}
        gateway.execute("valid", self._valid_request(args), args)
        denied = [event for event in self.audit.events if event["decision"] == "denied"]
        self.assertTrue(denied)
        self.assertEqual("completed", denied[-1]["tool_execution"])

    def test_executor_failure_is_audited_as_execution_failure(self):
        class FailingExecutor:
            def execute(inner, definition, arguments, idempotency_key=None):
                raise RuntimeError("provider exploded")
        gateway = self._tool_gateway(FailingExecutor())
        args = {"path": "a"}
        result = gateway.execute("valid", self._valid_request(args), args)
        self.assertEqual("tool_execution_failed", result["reason"])
        denied = [event for event in self.audit.events if event["decision"] == "denied"]
        self.assertEqual("error", denied[-1]["tool_execution"])

    def test_pre_execution_denial_records_not_started(self):
        executor = FakeExecutor()
        gateway = self._tool_gateway(executor)
        args = {"path": "a"}
        request = self._valid_request(args)
        request["arguments_digest"] = "b" * 64
        gateway.execute("valid", request, args)
        denied = [event for event in self.audit.events if event["decision"] == "denied"]
        self.assertEqual("not_started", denied[-1]["tool_execution"])

    def test_canonical_digest_rejects_non_finite_numbers(self):
        with self.assertRaises(ValueError):
            canonical_digest({"x": float("nan")})

    def test_context_policy_change_at_denial_is_detected(self):
        class DenyWithNewPolicy(FakePolicy):
            def authorize_read(inner, principal, resource, workspace_id, phase):
                decision = super(DenyWithNewPolicy, inner).authorize_read(principal, resource, workspace_id, phase)
                version = "policy/2" if phase == "before_delivery" else decision.policy_version
                return AuthorizationDecision(False if phase == "before_delivery" else decision.allowed,
                                             "revoked", version, "decision:" + version)
        service = ContextService(FakeIdentity(), DenyWithNewPolicy(), FakeCatalog(self.resource),
            self.source, FakeSnapshots(), self.audit)
        with self.assertRaises(RuntimeError):
            service.assemble("valid", ["doc-1"], "ws-1", "snap-deny-mix")

    def test_context_source_failure_does_not_leak_provider_text(self):
        class ExplodingSource:
            def read(inner, resource):
                raise RuntimeError("secret internal provider detail")
        service = ContextService(FakeIdentity(), self.policy, FakeCatalog(self.resource),
            ExplodingSource(), FakeSnapshots(), self.audit)
        try:
            service.assemble("valid", ["doc-1"], "ws-1", "snap-fail")
        except RuntimeError as exc:
            self.assertNotIn("secret internal provider detail", str(exc))
        else:
            self.fail("assembly should fail when the source read fails")
        self.assertTrue(any(event["event_type"] == "context.read.failed"
                            for event in self.audit.events))


if __name__ == "__main__":
    unittest.main()
