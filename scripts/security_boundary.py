"""Reference security-boundary adapters for CFM-03 contract integration tests.

This is not a production identity provider, policy service, persistence layer, or
deployment-ready gateway. Production adapters must preserve these decisions and
run the same contract suite against their real services.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Iterable
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Principal:
    principal_ref: str
    actor_type: str
    workspace_ids: frozenset[str]
    scope_refs: frozenset[str]
    resource_refs: frozenset[str]


@dataclass
class Resource:
    reference: str
    workspace_id: str
    scope_ref: str
    audience: frozenset[str]
    target_acl: frozenset[str]
    classification: str = "internal"
    trust_label: str = "trusted"
    source_version: str = "v1"
    content: Any = None
    review_session: str | None = None
    author_principal_ref: str | None = None


@dataclass
class ReviewSession:
    session_ref: str
    assigned_reviewers: frozenset[str]
    chair_principals: frozenset[str]
    submitted_reviewers: set[str] = field(default_factory=set)
    released: bool = False


@dataclass(frozen=True)
class CapabilityGrant:
    principal_ref: str
    workspace_id: str
    capability: str
    scope_ref: str
    status: str = "active"
    expires_at: datetime | None = None


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    policy_version: str = "cfm-03/1"


class AuthorizationPolicy:
    """Fail-closed intersection of workspace, scope, audience, target ACL and review."""

    def __init__(self, reviews: dict[str, ReviewSession] | None = None):
        self.reviews = reviews or {}

    def authorize_read(self, principal: Principal, resource: Resource) -> Decision:
        if resource.workspace_id not in principal.workspace_ids:
            return Decision(False, "workspace_membership_denied")
        if resource.scope_ref not in principal.scope_refs:
            return Decision(False, "scope_participation_denied")
        if principal.principal_ref not in resource.audience:
            return Decision(False, "record_audience_denied")
        if resource.reference not in principal.resource_refs:
            return Decision(False, "resource_participation_denied")
        if principal.principal_ref not in resource.target_acl:
            return Decision(False, "target_acl_denied")
        if resource.review_session:
            review = self.reviews.get(resource.review_session)
            if review is None:
                return Decision(False, "review_session_missing")
            chair = principal.principal_ref in review.chair_principals
            assigned = principal.principal_ref in review.assigned_reviewers
            if not review.released:
                author = assigned and principal.principal_ref == resource.author_principal_ref
                if not (author or chair):
                    return Decision(False, "review_isolation_denied")
            elif not (assigned or chair):
                return Decision(False, "review_assignment_denied")
        return Decision(True, "allowed")

    def authorize_action(self, principal: Principal, resource: Resource, capability: str,
                         grants: Iterable[CapabilityGrant], now: datetime) -> Decision:
        read = self.authorize_read(principal, resource)
        if not read.allowed:
            return read
        for grant in grants:
            if (grant.principal_ref == principal.principal_ref
                    and grant.workspace_id == resource.workspace_id
                    and grant.capability == capability
                    and grant.scope_ref == resource.scope_ref
                    and grant.status == "active"
                    and (grant.expires_at is None or grant.expires_at > now)):
                return Decision(True, "allowed")
        return Decision(False, "capability_grant_missing_or_out_of_scope")


class ContextAssembler:
    """Checks ACL before retrieval and again immediately before snapshot delivery."""

    def __init__(self, policy: AuthorizationPolicy,
                 source_reader: Callable[[str], Any],
                 resources: dict[str, Resource]):
        self.policy, self.source_reader, self.resources = policy, source_reader, resources
        self.read_log: list[str] = []

    def assemble(self, principal: Principal, references: Iterable[str],
                 workspace_id: str, snapshot_id: str = "ctx-1") -> dict[str, Any]:
        if workspace_id not in principal.workspace_ids:
            raise PermissionError("context workspace is not available to principal")
        included = []
        # Never return denied reference IDs: an exclusion list can leak existence.
        for reference in references:
            resource = self.resources.get(reference)
            if resource is None or resource.workspace_id != workspace_id:
                continue
            before = self.policy.authorize_read(principal, resource)
            if not before.allowed:
                continue
            self.read_log.append(reference)
            content = self.source_reader(reference)
            # Re-evaluate after retrieval to catch revocation during source access.
            after = self.policy.authorize_read(principal, resource)
            if not after.allowed:
                continue
            body = json.dumps(content, sort_keys=True, separators=(",", ":"), default=str)
            included.append({
                "reference": reference,
                "content_digest": hashlib.sha256(body.encode()).hexdigest(),
                "source_version": resource.source_version,
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "classification": resource.classification,
                "trust_label": resource.trust_label,
                "acl_decision_ref": f"acl:{principal.principal_ref}:{reference}:{after.policy_version}",
                "transformation_version": "identity/1",
            })
        delivered = []
        for item in included:
            resource = self.resources.get(item["reference"])
            if resource is None or resource.workspace_id != workspace_id:
                continue
            decision = self.policy.authorize_read(principal, resource)
            if decision.allowed:
                item["acl_decision_ref"] = (
                    f"acl:{principal.principal_ref}:{resource.reference}:{decision.policy_version}")
                delivered.append(item)
        manifest = {
            "id": snapshot_id, "workspace_id": workspace_id,
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "items": delivered, "policy_version": "cfm-03/1",
        }
        canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"))
        manifest["digest"] = hashlib.sha256(canonical.encode()).hexdigest()
        schema = json.loads((ROOT / "schemas/context-snapshot-v1.schema.json").read_text())
        errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(manifest))
        if errors:
            raise ValueError("invalid context snapshot: " + "; ".join(e.message for e in errors))
        return manifest


@dataclass(frozen=True)
class ToolApproval:
    approval_ref: str
    principal_ref: str
    workspace_id: str
    capability: str
    tool_id: str
    action: str
    target: str
    arguments_digest: str
    scope_ref: str
    policy_version: str
    expires_at: datetime
    single_use: bool = True


@dataclass(frozen=True)
class ToolDefinition:
    tool_id: str
    action: str
    capability: str
    side_effect: bool = False
    max_result_bytes: int = 65536


class ToolGateway:
    """Deny-by-default tool gateway contract with exact approval binding."""

    def __init__(self, policy: AuthorizationPolicy, resources: dict[str, Resource],
                 tools: Iterable[ToolDefinition], invocation_bindings: dict[str, str],
                 run_workspaces: dict[str, str], invocation_scopes: dict[str, str],
                 invocation_runs: dict[str, str],
                 approvals: Iterable[ToolApproval] = (), grants: Iterable[CapabilityGrant] = (),
                 side_effects_enabled: bool = False,
                 clock: Callable[[], datetime] | None = None):
        self.policy, self.resources = policy, resources
        self.tools = {(t.tool_id, t.action): t for t in tools}
        self.invocation_bindings, self.run_workspaces = invocation_bindings, run_workspaces
        self.invocation_scopes = invocation_scopes
        self.invocation_runs = invocation_runs
        self.approvals = {a.approval_ref: a for a in approvals}
        self.grants = tuple(grants)
        self.side_effects_enabled = side_effects_enabled
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.consumed_approvals: set[str] = set()
        self.audit: list[dict[str, str]] = []

    @staticmethod
    def arguments_digest(arguments: Any) -> str:
        canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode()).hexdigest()

    def execute(self, request: dict[str, Any], authenticated_principal: Principal,
                arguments: Any, handler: Callable[[Any], Any]) -> dict[str, Any]:
        schema = json.loads((ROOT / "schemas/tool-request-v1.schema.json").read_text())
        errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(request))
        if errors:
            return self._deny(request, "invalid_tool_request")
        if request["principal_ref"] != authenticated_principal.principal_ref:
            return self._deny(request, "principal_spoofing")
        if self.invocation_bindings.get(request["invocation_id"]) != authenticated_principal.principal_ref:
            return self._deny(request, "invocation_binding_mismatch")
        if self.invocation_runs.get(request["invocation_id"]) != request["workflow_run_id"]:
            return self._deny(request, "invocation_run_binding_mismatch")
        definition = self.tools.get((request["tool_id"], request["action"]))
        if definition is None:
            return self._deny(request, "tool_action_not_registered")
        if request["capability"] != definition.capability:
            return self._deny(request, "capability_mismatch")
        if request["arguments_digest"] != self.arguments_digest(arguments):
            return self._deny(request, "arguments_digest_mismatch")
        resource = self.resources.get(request["target"])
        if resource is None:
            return self._deny(request, "target_not_found")
        if self.run_workspaces.get(request["workflow_run_id"]) != resource.workspace_id:
            return self._deny(request, "workflow_workspace_mismatch")
        if self.invocation_scopes.get(request["invocation_id"]) != resource.scope_ref:
            return self._deny(request, "invocation_scope_mismatch")
        decision = self.policy.authorize_action(authenticated_principal, resource, definition.capability,
                                                 self.grants, self.clock())
        if not decision.allowed:
            return self._deny(request, decision.reason)
        if definition.side_effect:
            if not self.side_effects_enabled:
                return self._deny(request, "side_effects_disabled")
            approval = self.approvals.get(request.get("approval_ref", ""))
            if approval is None:
                return self._deny(request, "approval_required")
            expected = (authenticated_principal.principal_ref, resource.workspace_id, definition.capability,
                        definition.tool_id, definition.action, resource.reference,
                        request["arguments_digest"], resource.scope_ref, decision.policy_version)
            actual = (approval.principal_ref, approval.workspace_id, approval.capability, approval.tool_id,
                      approval.action, approval.target, approval.arguments_digest,
                      approval.scope_ref, approval.policy_version)
            if actual != expected:
                return self._deny(request, "approval_binding_mismatch")
            if approval.expires_at <= self.clock():
                return self._deny(request, "approval_expired")
            if approval.single_use and approval.approval_ref in self.consumed_approvals:
                return self._deny(request, "approval_replayed")
            if approval.single_use:
                self.consumed_approvals.add(approval.approval_ref)
        result = handler(arguments)
        # A read can be revoked while a remote tool is running; re-check before delivery.
        delivered = self.policy.authorize_read(authenticated_principal, resource)
        if not delivered.allowed:
            return self._deny(request, "access_revoked_before_result_delivery")
        try:
            result_size = len(json.dumps(result, sort_keys=True, separators=(",", ":"), default=str).encode())
        except (TypeError, ValueError):
            return self._deny(request, "result_not_serializable")
        if result_size > definition.max_result_bytes:
            return self._deny(request, "result_size_limit_exceeded")
        self.audit.append({"request_id": request["id"], "principal_ref": authenticated_principal.principal_ref,
                           "decision": "allowed", "policy_version": decision.policy_version,
                           "target": resource.reference})
        return {"decision": "allowed", "result": result}

    def _deny(self, request: dict[str, Any], reason: str) -> dict[str, Any]:
        self.audit.append({"request_id": str(request.get("id", "invalid")),
                           "claimed_principal_ref": str(request.get("principal_ref", "unknown")),
                           "decision": "denied", "reason": reason})
        return {"decision": "denied", "reason": reason}
