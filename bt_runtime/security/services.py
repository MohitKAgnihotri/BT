"""M4-05 context and M4-06 tool orchestration over authoritative ports."""
from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping
from jsonschema import Draft202012Validator, FormatChecker
from .ports import (
    ApprovalBinding, ApprovalService, AuditSink, AuthorizationService, Clock,
    ContextSource, IdentityProvider, ImmutableSnapshotStore, InvocationStore,
    ResourceCatalog, ToolExecutor, ToolRegistry,
)

ROOT = Path(__file__).resolve().parents[2]


def canonical_digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                         allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class ContextService:
    """M4-05 orchestration; policy is checked before fetch and before delivery."""
    def __init__(self, identity: IdentityProvider, policy: AuthorizationService,
                 catalog: ResourceCatalog, source: ContextSource,
                 snapshots: ImmutableSnapshotStore, audit: AuditSink,
                 clock: Clock | None = None):
        self.identity, self.policy, self.catalog = identity, policy, catalog
        self.source, self.snapshots, self.audit = source, snapshots, audit
        self.clock = clock or SystemClock()
        schema = json.loads((ROOT / "schemas/context-snapshot-v1.schema.json").read_text())
        self.validator = Draft202012Validator(schema, format_checker=FormatChecker())

    def assemble(self, credential: Any, references: Iterable[str], workspace_id: str,
                 snapshot_id: str) -> dict[str, Any]:
        principal = self.identity.authenticate(credential)
        if not workspace_id:
            raise PermissionError("workspace is required")
        items = []
        observed_versions: set[str] = set()

        def track_policy_version(version: str) -> None:
            observed_versions.add(version)
            if len(observed_versions) > 1:
                raise RuntimeError("authorization policy changed during context assembly")

        for reference in references:
            resource = self.catalog.describe(reference)
            if resource is None or resource.workspace_id != workspace_id:
                continue
            before = self.policy.authorize_read(principal, resource, workspace_id, "before_retrieval")
            track_policy_version(before.policy_version)
            if not before.allowed:
                self._audit("context.read.denied", principal.principal_ref, reference,
                            before.reason, before.policy_version)
                continue
            try:
                content = self.source.read(resource)
            except Exception:
                # Fail the assembly without propagating provider exception text.
                self._audit("context.read.failed", principal.principal_ref, reference,
                            "source_read_failed", before.policy_version)
                raise RuntimeError("context source read failed") from None
            after = self.policy.authorize_read(principal, resource, workspace_id, "before_delivery")
            track_policy_version(after.policy_version)
            if not after.allowed:
                self._audit("context.delivery.denied", principal.principal_ref, reference,
                            after.reason, after.policy_version)
                continue
            items.append({
                "reference": reference,
                "content_digest": canonical_digest(content),
                "source_version": resource.source_version,
                "captured_at": self.clock.now().isoformat(),
                "classification": resource.classification,
                "trust_label": resource.trust_label,
                "acl_decision_ref": after.decision_ref,
                "transformation_version": "identity/1",
            })
            self._audit("context.read.allowed", principal.principal_ref, reference,
                        "allowed", after.policy_version)
        delivered = []
        for item in items:
            resource = self.catalog.describe(item["reference"])
            if resource is None or resource.workspace_id != workspace_id:
                continue
            decision = self.policy.authorize_read(
                principal, resource, workspace_id, "before_snapshot_delivery")
            track_policy_version(decision.policy_version)
            if not decision.allowed:
                self._audit("context.delivery.denied", principal.principal_ref, item["reference"],
                            decision.reason, decision.policy_version)
                continue
            item["acl_decision_ref"] = decision.decision_ref
            delivered.append(item)
        policy_versions = observed_versions
        snapshot = {
            "id": snapshot_id, "workspace_id": workspace_id,
            "captured_at": self.clock.now().isoformat(), "items": delivered,
            "policy_version": next(iter(policy_versions), "unresolved"),
        }
        snapshot["digest"] = canonical_digest(snapshot)
        errors = list(self.validator.iter_errors(snapshot))
        if errors:
            raise ValueError("invalid context snapshot: " + "; ".join(e.message for e in errors))
        self.snapshots.put_if_absent(snapshot)
        return snapshot

    def _audit(self, event_type: str, principal_ref: str, resource_ref: str,
               reason: str, policy_version: str) -> None:
        self.audit.append({"event_type": event_type, "principal_ref": principal_ref,
                           "resource_ref": resource_ref, "reason": reason,
                           "policy_version": policy_version, "occurred_at": self.clock.now().isoformat()})


class ToolGatewayService:
    """M4-06 deny-by-default gateway; approval consumption is an atomic port."""
    def __init__(self, identity: IdentityProvider, policy: AuthorizationService,
                 catalog: ResourceCatalog, invocations: InvocationStore,
                 registry: ToolRegistry, approvals: ApprovalService,
                 executor: ToolExecutor, audit: AuditSink,
                 side_effects_enabled: bool = False, clock: Clock | None = None):
        self.identity, self.policy, self.catalog = identity, policy, catalog
        self.invocations, self.registry, self.approvals = invocations, registry, approvals
        self.executor, self.audit = executor, audit
        self.side_effects_enabled = side_effects_enabled
        self.clock = clock or SystemClock()
        schema = json.loads((ROOT / "schemas/tool-request-v1.schema.json").read_text())
        self.validator = Draft202012Validator(schema, format_checker=FormatChecker())

    def execute(self, credential: Any, request: Mapping[str, Any], arguments: Any) -> dict[str, Any]:
        principal_ref = "unresolved"
        tool_execution = "not_started"
        try:
            errors = list(self.validator.iter_errors(dict(request)))
            if errors:
                return self._deny(request, principal_ref, "invalid_tool_request", "unresolved")
            principal = self.identity.authenticate(credential)
            principal_ref = principal.principal_ref
            if request["principal_ref"] != principal_ref:
                return self._deny(request, principal_ref, "principal_spoofing", "unresolved")
            binding = self.invocations.get_binding(request["invocation_id"])
            if binding is None or binding.status != "active":
                return self._deny(request, principal_ref, "invocation_unavailable", "unresolved")
            if (binding.principal_ref != principal_ref
                    or binding.workflow_run_id != request["workflow_run_id"]):
                return self._deny(request, principal_ref, "invocation_binding_mismatch", "unresolved")
            definition = self.registry.resolve(request["tool_id"], request["action"])
            if definition is None:
                return self._deny(request, principal_ref, "tool_action_not_registered", "unresolved")
            if definition.capability != request["capability"]:
                return self._deny(request, principal_ref, "capability_mismatch", "unresolved")
            if canonical_digest(arguments) != request["arguments_digest"]:
                return self._deny(request, principal_ref, "arguments_digest_mismatch", "unresolved")
            resource = self.catalog.describe(request["target"])
            if resource is None:
                return self._deny(request, principal_ref, "target_not_found", "unresolved")
            if (binding.workspace_id != resource.workspace_id
                    or binding.scope_ref != resource.scope_ref):
                return self._deny(request, principal_ref, "invocation_scope_mismatch", "unresolved")
            if request["scope"] != binding.scope_ref:
                return self._deny(request, principal_ref, "request_scope_mismatch", "unresolved")
            decision = self.policy.authorize_action(principal, resource, definition.capability, self.clock.now())
            if not decision.allowed:
                return self._deny(request, principal_ref, decision.reason, decision.policy_version)
            if request["policy_version"] != decision.policy_version:
                return self._deny(request, principal_ref, "policy_version_mismatch", decision.policy_version)
            if definition.side_effect:
                if not self.side_effects_enabled:
                    return self._deny(request, principal_ref, "side_effects_disabled", decision.policy_version)
                approval_ref = request.get("approval_ref")
                if not approval_ref:
                    return self._deny(request, principal_ref, "approval_required", decision.policy_version)
                expected = ApprovalBinding(approval_ref, principal_ref, resource.workspace_id,
                    definition.capability, definition.tool_id, definition.action, resource.reference,
                    request["arguments_digest"], resource.scope_ref, decision.policy_version)
                if not self.approvals.validate_and_consume(approval_ref, expected, self.clock.now()):
                    return self._deny(request, principal_ref, "approval_invalid_expired_or_replayed",
                                      decision.policy_version)
            try:
                result = self.executor.execute(definition, arguments, request.get("idempotency_key"))
                tool_execution = "completed"
            except Exception:
                # The action may have partially run; the audit record must not
                # describe this as a clean pre-execution denial.
                tool_execution = "error"
                return self._deny(request, principal_ref, "tool_execution_failed",
                                  decision.policy_version, tool_execution)
            # Re-check both action grant and resource visibility after execution.
            action_delivery = self.policy.authorize_action(
                principal, resource, definition.capability, self.clock.now())
            if not action_delivery.allowed:
                return self._deny(request, principal_ref, "action_revoked_before_result_delivery",
                                  action_delivery.policy_version, tool_execution)
            delivered = self.policy.authorize_read(principal, resource, resource.workspace_id,
                                                    "before_result_delivery")
            if not delivered.allowed:
                return self._deny(request, principal_ref, "access_revoked_before_result_delivery",
                                  delivered.policy_version, tool_execution)
            try:
                result_size = len(json.dumps(result, sort_keys=True, separators=(",", ":"),
                                             default=str).encode("utf-8"))
            except (TypeError, ValueError):
                return self._deny(request, principal_ref, "result_not_serializable",
                                  decision.policy_version, tool_execution)
            if result_size > definition.max_result_bytes:
                return self._deny(request, principal_ref, "result_size_limit_exceeded",
                                  decision.policy_version, tool_execution)
            self._audit(request, principal_ref, "allowed", "allowed", decision.policy_version, tool_execution)
            return {"decision": "allowed", "result": result}
        except Exception:
            # Fail closed without returning provider exception text or protected data.
            return self._deny(request, principal_ref, "security_service_failure", "unresolved",
                              tool_execution)

    def _deny(self, request: Mapping[str, Any], principal_ref: str, reason: str,
              policy_version: str, tool_execution: str = "not_started") -> dict[str, str]:
        self._audit(request, principal_ref, "denied", reason, policy_version, tool_execution)
        return {"decision": "denied", "reason": reason}

    def _audit(self, request: Mapping[str, Any], principal_ref: str, decision: str,
               reason: str, policy_version: str, tool_execution: str = "not_started") -> None:
        self.audit.append({"event_type": "tool.authorization", "request_id": str(request.get("id", "invalid")),
                           "principal_ref": principal_ref, "decision": decision, "reason": reason,
                           "policy_version": policy_version, "tool_execution": tool_execution,
                           "occurred_at": self.clock.now().isoformat()})
