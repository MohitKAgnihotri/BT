"""Production-facing ports for M4-05 and M4-06.

Implementations must be backed by authoritative identity, policy, resource and
persistence systems. The in-memory objects in scripts/security_boundary.py are
reference fixtures, not implementations of these ports.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping, Protocol, Sequence


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    principal_ref: str
    actor_type: str


@dataclass(frozen=True)
class ResourceDescriptor:
    reference: str
    workspace_id: str
    scope_ref: str
    source_version: str
    classification: str
    trust_label: str


@dataclass(frozen=True)
class InvocationBinding:
    invocation_id: str
    principal_ref: str
    workflow_run_id: str
    workspace_id: str
    scope_ref: str
    status: str


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    reason: str
    policy_version: str
    decision_ref: str


@dataclass(frozen=True)
class ToolDefinition:
    tool_id: str
    action: str
    capability: str
    side_effect: bool = False
    max_result_bytes: int = 65536


@dataclass(frozen=True)
class ApprovalBinding:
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


class IdentityProvider(Protocol):
    def authenticate(self, credential: Any) -> AuthenticatedPrincipal: ...


class AuthorizationService(Protocol):
    def authorize_read(self, principal: AuthenticatedPrincipal, resource: ResourceDescriptor,
                       workspace_id: str, phase: str) -> AuthorizationDecision: ...
    def authorize_action(self, principal: AuthenticatedPrincipal, resource: ResourceDescriptor,
                         capability: str, now: datetime) -> AuthorizationDecision: ...


class ResourceCatalog(Protocol):
    def describe(self, reference: str) -> ResourceDescriptor | None: ...


class ContextSource(Protocol):
    def read(self, resource: ResourceDescriptor) -> Any: ...


class ImmutableSnapshotStore(Protocol):
    def put_if_absent(self, snapshot: Mapping[str, Any]) -> None: ...


class InvocationStore(Protocol):
    def get_binding(self, invocation_id: str) -> InvocationBinding | None: ...


class ToolRegistry(Protocol):
    def resolve(self, tool_id: str, action: str) -> ToolDefinition | None: ...


class ApprovalService(Protocol):
    def validate_and_consume(self, approval_ref: str, expected: ApprovalBinding,
                             now: datetime) -> bool:
        """Atomically validate expiry/binding and consume a single-use approval."""
        ...


class ToolExecutor(Protocol):
    def execute(self, definition: ToolDefinition, arguments: Any,
                idempotency_key: str | None = None) -> Any: ...


class AuditSink(Protocol):
    def append(self, event: Mapping[str, Any]) -> None:
        """Append durably; implementations must not silently overwrite prior events."""
        ...


class Clock(Protocol):
    def now(self) -> datetime: ...
