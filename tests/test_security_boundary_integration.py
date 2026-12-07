import unittest
from datetime import datetime, timedelta, timezone

from scripts.security_boundary import (
    AuthorizationPolicy, CapabilityGrant, ContextAssembler, Principal, Resource, ReviewSession,
    ToolApproval, ToolDefinition, ToolGateway,
)


class SecurityBoundaryIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.review = ReviewSession("review-1", frozenset({"reviewer-a", "reviewer-b"}),
                                    frozenset({"chair"}), {"reviewer-a"}, False)
        self.policy = AuthorizationPolicy({"review-1": self.review})
        self.alice = Principal("reviewer-a", "agent", frozenset({"ws-a"}),
                               frozenset({"task:task-1"}), frozenset({"doc-1", "doc-2", "review-a", "review-b"}))
        self.bob = Principal("reviewer-b", "human", frozenset({"ws-a"}),
                             frozenset({"task:task-1"}), frozenset({"doc-1", "review-a", "review-b"}))
        self.member_only = Principal("member", "human", frozenset({"ws-a"}),
                                     frozenset(), frozenset({"doc-1"}))
        self.doc = Resource("doc-1", "ws-a", "task:task-1",
                            frozenset({"reviewer-a", "reviewer-b"}),
                            frozenset({"reviewer-a", "reviewer-b"}), content={"secret": "design"})
        self.review_a = Resource("review-a", "ws-a", "task:task-1",
                                 frozenset({"reviewer-a", "reviewer-b", "chair"}),
                                 frozenset({"reviewer-a", "reviewer-b", "chair"}),
                                 content={"finding": "private"}, review_session="review-1")
        self.review_b = Resource("review-b", "ws-a", "task:task-1",
                                 frozenset({"reviewer-a", "reviewer-b", "chair"}),
                                 frozenset({"reviewer-a", "reviewer-b", "chair"}),
                                 content={"finding": "private"}, review_session="review-1")
        self.review_a.author_principal_ref = "reviewer-a"
        self.review_b.author_principal_ref = "reviewer-b"

    def test_submitted_reviewers_cannot_read_each_others_isolated_drafts(self):
        self.review.submitted_reviewers.add("reviewer-b")
        for principal, own, peer in ((self.alice, self.review_a, self.review_b),
                                     (self.bob, self.review_b, self.review_a)):
            with self.subTest(principal=principal.principal_ref):
                self.assertTrue(self.policy.authorize_read(principal, own).allowed)
                self.assertFalse(self.policy.authorize_read(principal, peer).allowed)

    def test_isolated_review_without_author_fails_closed_for_reviewer(self):
        self.review_a.author_principal_ref = None
        self.assertFalse(self.policy.authorize_read(self.alice, self.review_a).allowed)

    def test_final_manifest_excludes_earlier_item_revoked_while_reading_later_item(self):
        second = Resource("doc-2", "ws-a", "task:task-1",
                          frozenset({"reviewer-a"}), frozenset({"reviewer-a"}))
        def reader(reference):
            if reference == "doc-2":
                self.doc.target_acl = frozenset({"reviewer-b"})
            return {"text": "source"}
        assembler = ContextAssembler(self.policy, reader, {"doc-1": self.doc, "doc-2": second})
        snapshot = assembler.assemble(self.alice, ["doc-1", "doc-2"], "ws-a")
        self.assertEqual(["doc-2"], [item["reference"] for item in snapshot["items"]])

    def test_context_filters_scope_audience_and_target_acl_before_read(self):
        calls = []
        assembler = ContextAssembler(self.policy, lambda ref: calls.append(ref) or self.doc.content,
                                     {"doc-1": self.doc})
        manifest = assembler.assemble(self.member_only, ["doc-1"], "ws-a")
        self.assertEqual([], calls)
        self.assertEqual([], manifest["items"])
        self.assertEqual([], assembler.read_log)

    def test_cross_workspace_context_denied_before_source_fetch(self):
        outsider = Principal("outsider", "agent", frozenset({"ws-b"}),
                             frozenset({"task:task-1"}), frozenset({"doc-1"}))
        calls = []
        assembler = ContextAssembler(self.policy, lambda ref: calls.append(ref) or {},
                                     {"doc-1": self.doc})
        with self.assertRaises(PermissionError):
            assembler.assemble(outsider, ["doc-1"], "ws-a")
        self.assertEqual([], calls)

    def test_record_audience_is_an_independent_read_gate(self):
        private = Resource("private", "ws-a", "task:task-1",
                           frozenset({"reviewer-b"}), frozenset({"reviewer-a"}))
        self.assertEqual("record_audience_denied",
                         self.policy.authorize_read(self.alice, private).reason)

    def test_target_acl_is_an_independent_read_gate(self):
        restricted = Resource("restricted", "ws-a", "task:task-1",
                              frozenset({"reviewer-a"}), frozenset({"reviewer-b"}))
        principal = Principal("reviewer-a", "human", frozenset({"ws-a"}),
                              frozenset({"task:task-1"}), frozenset({"restricted"}))
        self.assertEqual("target_acl_denied",
                         self.policy.authorize_read(principal, restricted).reason)

    def test_resource_participation_is_an_independent_read_gate(self):
        principal = Principal("reviewer-a", "human", frozenset({"ws-a"}),
                              frozenset({"task:task-1"}), frozenset())
        self.assertEqual("resource_participation_denied",
                         self.policy.authorize_read(principal, self.doc).reason)

    def test_acl_revocation_between_retrieval_and_delivery_drops_content(self):
        calls = []
        def reader(ref):
            calls.append(ref)
            self.doc.target_acl = frozenset({"reviewer-b"})
            return {"secret": "fetched before revocation"}
        assembler = ContextAssembler(self.policy, reader, {"doc-1": self.doc})
        manifest = assembler.assemble(self.alice, ["doc-1"], "ws-a")
        self.assertEqual(["doc-1"], calls)
        self.assertEqual([], manifest["items"])

    def test_context_snapshot_matches_m4_05_schema_and_has_provenance(self):
        assembler = ContextAssembler(self.policy, lambda ref: {"design": "ok"}, {"doc-1": self.doc})
        manifest = assembler.assemble(self.alice, ["doc-1"], "ws-a")
        self.assertEqual(1, len(manifest["items"]))
        item = manifest["items"][0]
        self.assertEqual("v1", item["source_version"])
        self.assertEqual("internal", item["classification"])
        self.assertEqual("trusted", item["trust_label"])
        self.assertTrue(item["acl_decision_ref"].startswith("acl:reviewer-a:"))
        self.assertEqual(64, len(manifest["digest"]))

    def test_agent_type_does_not_create_participation_or_access(self):
        unbound_agent = Principal("agent-x", "agent", frozenset({"ws-a"}),
                                  frozenset({"task:task-1"}), frozenset())
        self.assertFalse(self.policy.authorize_read(unbound_agent, self.doc).allowed)

    def test_first_pass_review_is_visible_to_author_and_chair_only(self):
        self.assertTrue(self.policy.authorize_read(self.alice, self.review_a).allowed)
        self.assertFalse(self.policy.authorize_read(self.bob, self.review_a).allowed)
        chair = Principal("chair", "human", frozenset({"ws-a"}), frozenset({"task:task-1"}),
                          frozenset({"review-a"}))
        self.assertTrue(self.policy.authorize_read(chair, self.review_a).allowed)

    def test_release_exposes_review_to_assigned_peers_but_not_unassigned_users(self):
        self.review.released = True
        self.assertTrue(self.policy.authorize_read(self.bob, self.review_a).allowed)
        outsider = Principal("outsider", "human", frozenset({"ws-a"}),
                             frozenset({"task:task-1"}), frozenset({"review-outsider"}))
        outsider_review = Resource("review-outsider", "ws-a", "task:task-1",
                                   frozenset({"outsider"}), frozenset({"outsider"}),
                                   review_session="review-1")
        self.assertEqual("review_assignment_denied",
                         self.policy.authorize_read(outsider, outsider_review).reason)

    def test_review_release_does_not_override_workspace_or_target_acl(self):
        self.review.released = True
        no_workspace = Principal("reviewer-b", "human", frozenset({"ws-b"}),
                                 frozenset({"task:task-1"}), frozenset({"review-a"}))
        self.assertFalse(self.policy.authorize_read(no_workspace, self.review_a).allowed)

    def test_tool_result_is_not_delivered_after_access_revocation(self):
        gateway = self.make_gateway()
        def revoke_then_return(args):
            self.doc.target_acl = frozenset({"reviewer-b"})
            return {"private": "tool output"}
        result = gateway.execute(self.request(), self.alice, {"path": "README.md"}, revoke_then_return)
        self.assertEqual("access_revoked_before_result_delivery", result["reason"])

    def test_tool_result_output_limit_is_enforced(self):
        gateway = self.make_gateway(max_result_bytes=8)
        result = gateway.execute(self.request(), self.alice, {"path": "README.md"},
                                 lambda args: {"result": "this is too large"})
        self.assertEqual("result_size_limit_exceeded", result["reason"])

    def test_gateway_denies_unknown_tool_action_without_invoking_handler(self):
        calls = []
        gateway = self.make_gateway()
        req = self.request(tool="shell", action="exec", capability="shell.exec")
        result = gateway.execute(req, self.alice, {"cmd": "cat secret"}, lambda args: calls.append(args))
        self.assertEqual("denied", result["decision"])
        self.assertEqual([], calls)

    def test_gateway_uses_authenticated_principal_not_request_claim(self):
        calls = []
        gateway = self.make_gateway()
        req = self.request(principal="reviewer-b")
        result = gateway.execute(req, self.alice, {"path": "README.md"}, lambda args: calls.append(args))
        self.assertEqual("principal_spoofing", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_requires_invocation_to_principal_binding(self):
        calls = []
        gateway = self.make_gateway(bindings={"inv-1": "someone-else"})
        result = gateway.execute(self.request(), self.alice, {"path": "README.md"},
                                 lambda args: calls.append(args))
        self.assertEqual("invocation_binding_mismatch", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_binds_invocation_to_exact_workflow_run(self):
        calls = []
        gateway = self.make_gateway(run_workspaces={"run-1": "ws-a", "run-other": "ws-a"})
        request = self.request()
        request["workflow_run_id"] = "run-other"
        result = gateway.execute(request, self.alice, {"path": "README.md"},
                                 lambda args: calls.append(args))
        self.assertEqual("invocation_run_binding_mismatch", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_recomputes_canonical_arguments_digest(self):
        calls = []
        gateway = self.make_gateway()
        result = gateway.execute(self.request(), self.alice, {"path": "different"},
                                 lambda args: calls.append(args))
        self.assertEqual("arguments_digest_mismatch", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_is_deny_by_default_for_missing_capability(self):
        calls = []
        no_capability = Principal("reviewer-a", "agent", frozenset({"ws-a"}),
                                  frozenset({"task:task-1"}), frozenset({"doc-1"}))
        gateway = self.make_gateway(grants=[])
        result = gateway.execute(self.request(), no_capability, {"path": "README.md"},
                                 lambda args: calls.append(args))
        self.assertEqual("capability_grant_missing_or_out_of_scope", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_requires_exact_scope_capability_grant(self):
        calls = []
        wrong_scope = [CapabilityGrant("reviewer-a", "ws-a", "artifact.read", "task:other")]
        gateway = self.make_gateway(grants=wrong_scope)
        result = gateway.execute(self.request(), self.alice, {"path": "README.md"},
                                 lambda args: calls.append(args))
        self.assertEqual("capability_grant_missing_or_out_of_scope", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_rejects_same_scope_grant_from_another_workspace(self):
        calls = []
        foreign = [CapabilityGrant("reviewer-a", "ws-b", "artifact.read", "task:task-1")]
        gateway = self.make_gateway(grants=foreign)
        result = gateway.execute(self.request(), self.alice, {"path": "README.md"},
                                 lambda args: calls.append(args))
        self.assertEqual("capability_grant_missing_or_out_of_scope", result["reason"])
        self.assertEqual([], calls)

    def test_expired_or_revoked_capability_grants_are_denied(self):
        calls = []
        expired = CapabilityGrant("reviewer-a", "ws-a", "artifact.read", "task:task-1",
                                  expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        revoked = CapabilityGrant("reviewer-a", "ws-a", "artifact.read", "task:task-1", status="revoked")
        for grant in (expired, revoked):
            gateway = self.make_gateway(grants=[grant])
            result = gateway.execute(self.request(), self.alice, {"path": "README.md"},
                                     lambda args: calls.append(args))
            self.assertEqual("capability_grant_missing_or_out_of_scope", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_rejects_capability_not_matching_tool_registry(self):
        calls = []
        req = self.request(capability="repo.write")
        result = self.make_gateway().execute(req, self.alice, {"path": "README.md"},
                                             lambda args: calls.append(args))
        self.assertEqual("capability_mismatch", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_checks_run_workspace_and_target_scope(self):
        calls = []
        gateway = self.make_gateway(run_workspaces={"run-1": "ws-b"})
        result = gateway.execute(self.request(), self.alice, {"path": "README.md"},
                                 lambda args: calls.append(args))
        self.assertEqual("workflow_workspace_mismatch", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_binds_invocation_to_exact_resource_scope(self):
        calls = []
        gateway = self.make_gateway(invocation_scopes={"inv-1": "task:other"})
        result = gateway.execute(self.request(), self.alice, {"path": "README.md"},
                                 lambda args: calls.append(args))
        self.assertEqual("invocation_scope_mismatch", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_denies_side_effects_in_reference_pilot(self):
        calls = []
        gateway = self.make_gateway(side_effect=True, side_effects_enabled=False)
        args = {"path": "README.md", "content": "x"}
        req = self.request(action="write", capability="repo.write", approval_ref="approval-1", arguments=args)
        result = gateway.execute(req, self.alice, args, lambda value: calls.append(value))
        self.assertEqual("side_effects_disabled", result["reason"])
        self.assertEqual([], calls)

    def test_approval_binds_exact_target_and_arguments_digest(self):
        calls = []
        args = {"path": "README.md", "content": "x"}
        approval = self.approval("approval-1", args)
        gateway = self.make_gateway(side_effect=True, side_effects_enabled=True, approvals=[approval])
        req = self.request(action="write", capability="repo.write", approval_ref="approval-1", arguments=args)
        req["target"] = "doc-2"
        result = gateway.execute(req, self.alice, args, lambda value: calls.append(value))
        self.assertEqual("approval_binding_mismatch", result["reason"])
        self.assertEqual([], calls)

    def test_gateway_rejects_expired_and_replayed_approvals(self):
        calls = []
        args = {"path": "README.md", "content": "x"}
        expired = self.approval("expired", args, datetime.now(timezone.utc) - timedelta(seconds=1))
        gateway = self.make_gateway(side_effect=True, side_effects_enabled=True, approvals=[expired])
        req = self.request(action="write", capability="repo.write", approval_ref="expired", arguments=args)
        self.assertEqual("approval_expired",
                         gateway.execute(req, self.alice, args, lambda value: calls.append(value))["reason"])
        valid = self.approval("once", args)
        gateway = self.make_gateway(side_effect=True, side_effects_enabled=True, approvals=[valid])
        req["approval_ref"] = "once"
        first = gateway.execute(req, self.alice, args, lambda value: calls.append(value))
        second = gateway.execute(req, self.alice, args, lambda value: calls.append(value))
        self.assertEqual("allowed", first["decision"])
        self.assertEqual("approval_replayed", second["reason"])
        self.assertEqual(1, len(calls))

    def approval(self, ref, args, expiry=None):
        return ToolApproval(ref, "reviewer-a", "ws-a", "repo.write", "repo", "write", "doc-1",
                            ToolGateway.arguments_digest(args), "task:task-1", "cfm-03/1",
                            expiry or datetime.now(timezone.utc) + timedelta(minutes=5))

    def make_gateway(self, bindings=None, run_workspaces=None, invocation_scopes=None, invocation_runs=None, side_effect=False,
                     side_effects_enabled=False, approvals=(), grants=None, max_result_bytes=65536):
        return ToolGateway(
            self.policy, {"doc-1": self.doc, "doc-2": Resource("doc-2", "ws-a", "task:task-1",
                frozenset({"reviewer-a"}), frozenset({"reviewer-a"}))},
            [ToolDefinition("repo", "read", "artifact.read", max_result_bytes=max_result_bytes),
             ToolDefinition("repo", "write", "repo.write", side_effect=side_effect)],
            bindings if bindings is not None else {"inv-1": "reviewer-a"},
            run_workspaces if run_workspaces is not None else {"run-1": "ws-a"},
            invocation_scopes if invocation_scopes is not None else {"inv-1": "task:task-1"},
            invocation_runs if invocation_runs is not None else {"inv-1": "run-1"},
            approvals=approvals, grants=grants if grants is not None else [
                CapabilityGrant("reviewer-a", "ws-a", "artifact.read", "task:task-1"),
                CapabilityGrant("reviewer-a", "ws-a", "repo.write", "task:task-1")],
            side_effects_enabled=side_effects_enabled,
            clock=lambda: datetime.now(timezone.utc),
        )

    def request(self, tool="repo", action="read", capability="artifact.read",
                principal="reviewer-a", approval_ref=None, arguments=None):
        args = arguments if arguments is not None else {"path": "README.md"}
        request = {
            "id": "req-1", "workflow_run_id": "run-1", "invocation_id": "inv-1",
            "principal_ref": principal, "capability": capability, "tool_id": tool,
            "action": action, "target": "doc-1",
            "arguments_digest": ToolGateway.arguments_digest(args),
            "scope": "task:task-1", "policy_version": "cfm-03/1",
            "requested_at": "2026-12-04T10:00:00Z",
        }
        if approval_ref is not None:
            request["approval_ref"] = approval_ref
        return request


if __name__ == "__main__":
    unittest.main()
