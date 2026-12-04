#!/usr/bin/env python3
"""Validate BT collaboration records and cross-record authority/visibility invariants."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "collaboration-v1.schema.json"
TYPES = {
    "ConversationThread": "conversation_thread", "Comment": "comment",
    "Annotation": "annotation", "AuthorityGrant": "authority_grant",
    "Constraint": "constraint", "ConstraintWaiver": "constraint_waiver",
    "Feedback": "feedback", "Acknowledgement": "acknowledgement",
    "Resolution": "resolution", "ReviewSession": "review_session",
    "ReviewSubmission": "review_submission", "ReviewRelease": "review_release",
    "CollaborationEvent": "collaboration_event",
}

def load_schema() -> dict[str, Any]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema

def validate_record(record_type: str, record: dict[str, Any]) -> list[str]:
    schema = load_schema()
    if record_type not in schema["$defs"]:
        return [f"unknown record type: {record_type}"]
    validator = Draft202012Validator(
        {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": f"#/$defs/{record_type}"},
        format_checker=FormatChecker(),
    )
    return [f"{record_type} {list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(record)]

def _key(identity: dict[str, str]) -> tuple[str, str, str]:
    return identity["workspace_id"], identity["entity_type"], identity["local_id"]

def _refkey(ref: dict[str, Any]) -> tuple[str, str, str]:
    return _key(ref["identity"])

def validate_collaboration_graph(records: dict[str, list[dict[str, Any]]]) -> list[str]:
    """Check references, scope, authority grants, closure and reviewer release.

    Authentication, grantor entitlement, membership and live ACL decisions remain runtime duties.
    """
    errors: list[str] = []
    index: dict[str, dict[tuple[str, str, str], dict[str, Any]]] = {}
    for collection, items in records.items():
        if collection not in TYPES:
            errors.append(f"unknown record collection: {collection}")
            continue
        expected = TYPES[collection]
        for item in items:
            ident = item.get("identity", {})
            key = _key(ident)
            if ident.get("entity_type") != expected:
                errors.append(f"{collection}: identity entity_type must be {expected}")
            bucket = index.setdefault(expected, {})
            if key in bucket:
                errors.append(f"duplicate identity: {key}")
            bucket[key] = item

    def resolve(ref: dict[str, Any] | None, expected: str | set[str], owner: str,
                workspace: str | None = None) -> dict[str, Any] | None:
        if ref is None:
            return None
        kinds = {expected} if isinstance(expected, str) else set(expected)
        if ref.get("kind") not in kinds:
            errors.append(f"{owner}: expected {sorted(kinds)} reference, got {ref.get('kind')}")
            return None
        key = _refkey(ref)
        if workspace and key[0] != workspace:
            errors.append(f"{owner}: reference crosses workspace")
            return None
        target = index.get(ref["kind"], {}).get(key)
        if target is None:
            errors.append(f"{owner}: unresolved {ref['kind']} reference {key}")
        return target

    def require_grant(ref: dict[str, Any] | None, capability: str, principal: str,
                      scope_ref: dict[str, Any], owner: str) -> None:
        grant = resolve(ref, "authority_grant", owner)
        if not grant:
            errors.append(f"{owner}: required {capability} authority grant missing")
            return
        if grant.get("capability") != capability:
            errors.append(f"{owner}: grant capability must be {capability}")
        if grant.get("subject_principal_id") != principal:
            errors.append(f"{owner}: grant subject does not match actor")
        if grant.get("status") != "active":
            errors.append(f"{owner}: authority grant is not active")
        if grant.get("scope_ref") != scope_ref:
            errors.append(f"{owner}: authority grant scope must exactly match operation scope")

    for collection, items in records.items():
        if collection not in TYPES:
            continue
        for record in items:
            owner = f"{collection} {_key(record['identity'])}"
            workspace = record["identity"]["workspace_id"]
            if collection == "ConversationThread":
                scope = record["scope_type"]
                scope_ref = record.get("scope_ref")
                if scope == "workspace" and scope_ref is not None:
                    errors.append(f"{owner}: workspace thread must not carry scope_ref")
                elif scope != "workspace":
                    expected = {"task": "task", "workflow_run": "workflow_run",
                                "assignment": "assignment", "artifact": "artifact"}[scope]
                    resolve(scope_ref, expected, owner, workspace)
            elif collection == "Comment":
                thread = resolve(record["thread_ref"], "conversation_thread", owner, workspace)
                parent = resolve(record.get("parent_comment_ref"), "comment", owner, workspace)
                if parent and parent.get("thread_ref") != record["thread_ref"]:
                    errors.append(f"{owner}: parent comment belongs to a different thread")
                if thread and record["audience"]["scope"] == "workspace_members" and thread["audience"]["scope"] != "workspace_members":
                    errors.append(f"{owner}: comment audience cannot broaden its thread")
                resolve(record.get("target_ref"), {"task", "workflow_run", "assignment", "artifact", "finding", "decision", "evidence"}, owner, workspace)
                if record["author"]["actor_type"] == "agent":
                    resolve(record["author"]["participant_binding_ref"], "participant_binding", owner, workspace)
                    resolve(record["author"]["invocation_ref"], "invocation", owner, workspace)
            elif collection == "Annotation":
                resolve(record["comment_ref"], "comment", owner, workspace)
                resolve(record["target_ref"], {"artifact", "evidence", "finding", "decision", "task", "assignment"}, owner, workspace)
            elif collection == "AuthorityGrant":
                resolve(record["scope_ref"], {"task", "workflow_run", "assignment", "artifact", "workspace"}, owner, workspace)
                if record.get("valid_until") and record["valid_until"] <= record["created_at"]:
                    errors.append(f"{owner}: valid_until must be later than grant creation")
            elif collection == "Constraint":
                resolve(record["scope_ref"], {"task", "workflow_run", "assignment", "artifact", "tool_action", "workspace"}, owner, workspace)
                resolve(record.get("source_ref"), {"comment", "finding", "decision", "evidence", "feedback"}, owner, workspace)
                resolve(record.get("supersedes_ref"), "constraint", owner, workspace)
                if record["status"] == "active":
                    require_grant(record.get("authority_grant_ref"), "constraint.activate",
                                  record["issuer"]["principal_id"], record["scope_ref"], owner)
                if record["kind"] == "hard" and record["enforcement_mode"] not in {"deny", "require"}:
                    errors.append(f"{owner}: hard constraint must use deny/require")
                if record.get("effective_until") and record["effective_until"] <= record["effective_from"]:
                    errors.append(f"{owner}: effective_until must be later than effective_from")
            elif collection == "ConstraintWaiver":
                constraint = resolve(record["constraint_ref"], "constraint", owner, workspace)
                resolve(record["scope_ref"], {"task", "workflow_run", "assignment", "artifact", "tool_action"}, owner, workspace)
                require_grant(record["authority_grant_ref"], "constraint.waive",
                              record["issuer"]["principal_id"], record["scope_ref"], owner)
                if constraint and not constraint.get("waivable", False):
                    errors.append(f"{owner}: constraint is non-waivable")
                if constraint and constraint["scope_ref"] != record["scope_ref"]:
                    errors.append(f"{owner}: waiver scope differs from constraint scope")
                if record["issuer"]["actor_type"] == "agent":
                    errors.append(f"{owner}: agents cannot issue waivers")
            elif collection == "Feedback":
                resolve(record["origin_ref"], {"comment", "finding", "decision", "artifact", "task"}, owner, workspace)
                resolve(record["target_ref"], {"comment", "finding", "artifact", "task", "assignment", "decision"}, owner, workspace)
                if record["work_status"] == "closed":
                    resolution = resolve(record.get("resolution_ref"), "resolution", owner, workspace)
                    if resolution and resolution.get("status") != "accepted":
                        errors.append(f"{owner}: closed feedback requires an accepted resolution")
                    if record["disposition"] == "needs_clarification":
                        errors.append(f"{owner}: needs_clarification feedback cannot be closed")
            elif collection == "Acknowledgement":
                subject = resolve(record["subject_ref"], {"comment", "feedback", "constraint", "handoff"}, owner, workspace)
                if record["actor"]["actor_type"] == "agent":
                    resolve(record["actor"]["participant_binding_ref"], "participant_binding", owner, workspace)
                    resolve(record["actor"]["invocation_ref"], "invocation", owner, workspace)
                recipient = subject.get("recipient", {}) if subject else {}
                if recipient.get("principal_id") and recipient["principal_id"] != record["actor"]["principal_id"]:
                    errors.append(f"{owner}: acknowledgement actor is not the named recipient")
            elif collection == "Resolution":
                feedback = resolve(record["feedback_ref"], "feedback", owner, workspace)
                for evidence_ref in record.get("evidence_refs", []):
                    resolve(evidence_ref, {"evidence", "artifact"}, owner, workspace)
                if record["status"] == "accepted":
                    if record["resolver"]["actor_type"] == "agent":
                        errors.append(f"{owner}: agents cannot accept feedback resolution")
                    require_grant(record.get("authority_grant_ref"), "feedback.resolve",
                                  record["resolver"]["principal_id"], record["feedback_ref"], owner)
                    if not record.get("evidence_refs"):
                        errors.append(f"{owner}: accepted resolution requires evidence")
            elif collection == "ReviewSession":
                resolve(record["scope_ref"], {"task", "workflow_run", "assignment"}, owner, workspace)
                resolve(record.get("release_ref"), "review_release", owner, workspace)
            elif collection == "ReviewSubmission":
                session = resolve(record["session_ref"], "review_session", owner, workspace)
                if session and record["reviewer_principal_id"] not in session["reviewer_principal_ids"]:
                    errors.append(f"{owner}: reviewer is not assigned to session")
                for artifact_ref in record["artifact_snapshot_refs"]:
                    resolve(artifact_ref, {"artifact", "evidence"}, owner, workspace)
                for finding_ref in record["finding_refs"]:
                    resolve(finding_ref, "finding", owner, workspace)
            elif collection == "ReviewRelease":
                session = resolve(record["session_ref"], "review_session", owner, workspace)
                require_grant(record["authority_grant_ref"], "review.release",
                              record["released_by"]["principal_id"], record["session_ref"], owner)
                if session and session["release_policy"] == "all_submitted":
                    submitted = {x["reviewer_principal_id"] for x in records.get("ReviewSubmission", [])
                                 if x["session_ref"] == record["session_ref"]}
                    missing = set(session["reviewer_principal_ids"]) - submitted
                    if missing:
                        errors.append(f"{owner}: reviewers have not submitted: {sorted(missing)}")
            elif collection == "CollaborationEvent":
                resolve(record["subject_ref"], {"comment", "annotation", "constraint", "feedback", "resolution", "review_session"}, owner, workspace)
                if record.get("causation_id") == record["identity"]["local_id"]:
                    errors.append(f"{owner}: event cannot cause itself")
    return errors
