#!/usr/bin/env python3
"""Validate BT collaboration records and cross-record authority/visibility invariants."""
from __future__ import annotations
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from jsonschema import Draft202012Validator, FormatChecker


def _parse_timestamp(value: Any) -> datetime | None:
    """Parse an RFC 3339 timestamp into an aware datetime, or return None."""
    if not isinstance(value, str):
        return None
    text = value
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    fraction = re.search(r"\.(\d+)(?=[+-]\d\d:\d\d$|$)", text)
    if fraction is not None and len(fraction.group(1)) not in (3, 6):
        # Python 3.10 fromisoformat only accepts 3- or 6-digit fractions.
        digits = (fraction.group(1) + "000000")[:6]
        text = text[:fraction.start(1)] + digits + text[fraction.end(1):]
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)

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

_SCHEMA_CACHE: dict[str, Any] | None = None


def load_schema() -> dict[str, Any]:
    global _SCHEMA_CACHE
    if _SCHEMA_CACHE is None:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        _SCHEMA_CACHE = schema
    return _SCHEMA_CACHE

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

def validate_collaboration_graph(records: dict[str, list[dict[str, Any]]],
                                known_references: set[tuple[str, str, str]] | None = None) -> list[str]:
    """Check references, scope, authority grants, closure and reviewer release.

    known_references supplies external BT-domain identities (task/artifact/finding/etc).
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
        if ref["identity"].get("entity_type") != ref["kind"]:
            errors.append(f"{owner}: reference kind and identity entity_type differ")
            return None
        if workspace and key[0] != workspace:
            errors.append(f"{owner}: reference crosses workspace")
            return None
        target = index.get(ref["kind"], {}).get(key)
        if target is None:
            if ref["kind"] in TYPES.values() or (known_references is not None and key not in known_references):
                errors.append(f"{owner}: unresolved {ref['kind']} reference {key}")
        return target

    def audience_narrows(parent: dict[str, Any], child: dict[str, Any]) -> bool:
        allowed = {
            "workspace_members": {"workspace_members", "task_participants", "run_participants", "explicit_principals", "review_group"},
            "task_participants": {"task_participants", "run_participants", "explicit_principals", "review_group"},
            "run_participants": {"run_participants", "explicit_principals", "review_group"},
            "explicit_principals": {"explicit_principals"},
            "review_group": {"review_group"},
        }
        if child["scope"] not in allowed[parent["scope"]]:
            return False
        if parent["scope"] == "explicit_principals":
            return (set(child.get("principal_ids", [])) <= set(parent.get("principal_ids", []))
                    and set(child.get("role_ids", [])) <= set(parent.get("role_ids", [])))
        if parent["scope"] == "review_group":
            return child.get("review_group_id") == parent.get("review_group_id")
        return True

    def review_pins(refs: list[dict[str, Any]], owner: str, workspace: str) -> set:
        pins = set()
        for snapshot_ref in refs:
            resolve(snapshot_ref, {"artifact", "evidence"}, owner, workspace)
            if not snapshot_ref.get("version"):
                errors.append(f"{owner}: review snapshot requires an exact version")
            pin = (_refkey(snapshot_ref), snapshot_ref.get("version"))
            if pin in pins:
                errors.append(f"{owner}: duplicate review snapshot reference")
            pins.add(pin)
        return pins

    def require_grant(ref: dict[str, Any] | None, capability: str, principal: str,
                      scope_ref: dict[str, Any], owner: str, workspace: str) -> None:
        grant = resolve(ref, "authority_grant", owner, workspace)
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
                allowed_audiences = {
                    "workspace": {"workspace_members"},
                    "task": {"task_participants", "explicit_principals", "review_group"},
                    "workflow_run": {"run_participants", "task_participants", "explicit_principals", "review_group"},
                    "assignment": {"run_participants", "explicit_principals", "review_group"},
                    "artifact": {"task_participants", "run_participants", "explicit_principals", "review_group"},
                }
                if record["audience"]["scope"] not in allowed_audiences[scope]:
                    errors.append(f"{owner}: audience is too broad or incompatible with scope")
            elif collection == "Comment":
                thread = resolve(record["thread_ref"], "conversation_thread", owner, workspace)
                parent = resolve(record.get("parent_comment_ref"), "comment", owner, workspace)
                if parent and parent.get("thread_ref") != record["thread_ref"]:
                    errors.append(f"{owner}: parent comment belongs to a different thread")
                if thread and not audience_narrows(thread["audience"], record["audience"]):
                    errors.append(f"{owner}: comment audience cannot broaden its thread")
                resolve(record.get("target_ref"), {"task", "workflow_run", "assignment", "artifact", "finding", "decision", "evidence"}, owner, workspace)
                if record["author"]["actor_type"] == "agent":
                    resolve(record["author"]["participant_binding_ref"], "participant_binding", owner, workspace)
                    resolve(record["author"]["invocation_ref"], "invocation", owner, workspace)
            elif collection == "Annotation":
                resolve(record["comment_ref"], "comment", owner, workspace)
                resolve(record["target_ref"], {"artifact", "evidence", "finding", "decision", "task", "assignment"}, owner, workspace)
                locator = record["locator"]
                if locator["kind"] == "line_range" and locator["start"] > locator["end"]:
                    errors.append(f"{owner}: line range start exceeds end")
            elif collection == "AuthorityGrant":
                resolve(record["scope_ref"], {"task", "workflow_run", "assignment", "artifact",
                                             "workspace", "feedback", "review_session", "tool_action"},
                        owner, workspace)
                if record.get("valid_until"):
                    valid_until = _parse_timestamp(record["valid_until"])
                    grant_created = _parse_timestamp(record["created_at"])
                    if valid_until is None or grant_created is None:
                        errors.append(f"{owner}: invalid authority grant timestamp")
                    elif valid_until <= grant_created:
                        errors.append(f"{owner}: valid_until must be later than grant creation")
            elif collection == "Constraint":
                resolve(record["scope_ref"], {"task", "workflow_run", "assignment", "artifact", "tool_action", "workspace"}, owner, workspace)
                resolve(record.get("source_ref"), {"comment", "finding", "decision", "evidence", "feedback"}, owner, workspace)
                resolve(record.get("supersedes_ref"), "constraint", owner, workspace)
                if record["issuer"]["actor_type"] == "agent":
                    resolve(record["issuer"]["participant_binding_ref"], "participant_binding", owner, workspace)
                    resolve(record["issuer"]["invocation_ref"], "invocation", owner, workspace)
                if record["status"] == "active":
                    if record["activated_by"]["actor_type"] != "human":
                        errors.append(f"{owner}: only a human authority may activate a constraint")
                    require_grant(record.get("authority_grant_ref"), "constraint.activate",
                                  record["activated_by"]["principal_id"], record["scope_ref"], owner, workspace)
                if record["status"] in {"revoked", "superseded"}:
                    if record["revoked_by"]["actor_type"] != "human":
                        errors.append(f"{owner}: only a human authority may revoke/supersede a constraint")
                    require_grant(record.get("revocation_grant_ref"), "constraint.revoke",
                                  record["revoked_by"]["principal_id"], record["scope_ref"], owner, workspace)
                if record["kind"] == "hard" and record["enforcement_mode"] not in {"deny", "require"}:
                    errors.append(f"{owner}: hard constraint must use deny/require")
                if record["kind"] == "soft" and record["enforcement_mode"] not in {"warn", "advisory"}:
                    errors.append(f"{owner}: soft constraint must use warn/advisory")
                if record.get("effective_until"):
                    effective_until = _parse_timestamp(record["effective_until"])
                    effective_from = _parse_timestamp(record.get("effective_from"))
                    if effective_until is None or effective_from is None:
                        errors.append(f"{owner}: invalid constraint effective timestamp")
                    elif effective_until <= effective_from:
                        errors.append(f"{owner}: effective_until must be later than effective_from")
            elif collection == "ConstraintWaiver":
                constraint = resolve(record["constraint_ref"], "constraint", owner, workspace)
                resolve(record["scope_ref"], {"task", "workflow_run", "assignment", "artifact", "tool_action"}, owner, workspace)
                require_grant(record["authority_grant_ref"], "constraint.waive",
                              record["issuer"]["principal_id"], record["scope_ref"], owner, workspace)
                if constraint and not constraint.get("waivable", False):
                    errors.append(f"{owner}: constraint is non-waivable")
                if constraint and constraint["scope_ref"] != record["scope_ref"]:
                    errors.append(f"{owner}: waiver scope differs from constraint scope")
                created = _parse_timestamp(record["created_at"])
                if created is None:
                    errors.append(f"{owner}: invalid waiver creation timestamp")
                elif record.get("expires_at"):
                    expires = _parse_timestamp(record["expires_at"])
                    if expires is None:
                        errors.append(f"{owner}: invalid waiver expiry timestamp")
                        expires = None
                    if expires is not None and expires <= created:
                        errors.append(f"{owner}: waiver expiry must be later than creation")
                    if expires is not None and constraint and constraint.get("effective_until"):
                        constraint_end = _parse_timestamp(constraint["effective_until"])
                        if constraint_end is not None and expires > constraint_end:
                            errors.append(f"{owner}: waiver cannot outlive its constraint")
                if record["issuer"]["actor_type"] == "agent":
                    errors.append(f"{owner}: agents cannot issue waivers")
            elif collection == "Feedback":
                origin = resolve(record["origin_ref"], {"comment", "finding", "decision", "artifact", "task"}, owner, workspace)
                resolve(record["target_ref"], {"comment", "finding", "artifact", "task", "assignment", "decision"}, owner, workspace)
                if origin and origin.get("identity", {}).get("entity_type") == "comment":
                    if not audience_narrows(origin["audience"], record["audience"]):
                        errors.append(f"{owner}: feedback audience cannot broaden its origin comment")
                if record["author"]["actor_type"] == "agent":
                    resolve(record["author"]["participant_binding_ref"], "participant_binding", owner, workspace)
                    resolve(record["author"]["invocation_ref"], "invocation", owner, workspace)
                if record["disposition"] != "open":
                    disposition_actor = record.get("disposition_actor")
                    if not disposition_actor:
                        errors.append(f"{owner}: non-open disposition requires disposition_actor")
                    else:
                        if disposition_actor["actor_type"] != "human":
                            errors.append(f"{owner}: agents cannot set authoritative feedback disposition")
                        feedback_scope = {"kind": "feedback", "identity": record["identity"]}
                        require_grant(record.get("disposition_grant_ref"), "feedback.disposition",
                                      disposition_actor["principal_id"], feedback_scope, owner, workspace)
                if record["work_status"] == "resolved":
                    resolution_ref = record.get("resolution_ref")
                    if not resolution_ref:
                        errors.append(f"{owner}: resolved feedback requires a resolution_ref")
                    resolution = resolve(resolution_ref, "resolution", owner, workspace)
                    expected_feedback_ref = {"kind": "feedback", "identity": record["identity"]}
                    if resolution and (resolution.get("status") != "accepted" or resolution.get("feedback_ref") != expected_feedback_ref):
                        errors.append(f"{owner}: resolved feedback requires its own accepted resolution")
                    if record["disposition"] == "needs_clarification":
                        errors.append(f"{owner}: needs_clarification feedback cannot be resolved")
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
                                  record["resolver"]["principal_id"], record["feedback_ref"], owner, workspace)
                    if not record.get("evidence_refs") and not record.get("verified_by_principal_id"):
                        errors.append(f"{owner}: accepted resolution requires evidence or verified non-code rationale")
            elif collection == "ReviewSession":
                resolve(record["scope_ref"], {"task", "workflow_run", "assignment"}, owner, workspace)
                review_pins(record["artifact_refs"], owner, workspace)
                release = resolve(record.get("release_ref"), "review_release", owner, workspace)
                if record["status"] == "released" and not release:
                    errors.append(f"{owner}: released session requires a release record")
                if record["status"] == "isolated" and release:
                    errors.append(f"{owner}: isolated session cannot already reference a release")
                if release and release.get("session_ref") != {"kind": "review_session", "identity": record["identity"]}:
                    errors.append(f"{owner}: release record belongs to a different review session")
            elif collection == "ReviewSubmission":
                session = resolve(record["session_ref"], "review_session", owner, workspace)
                if session and record["reviewer_principal_id"] not in session["reviewer_principal_ids"]:
                    errors.append(f"{owner}: reviewer is not assigned to session")
                duplicates = [x for x in records.get("ReviewSubmission", [])
                              if x["session_ref"] == record["session_ref"]
                              and x["reviewer_principal_id"] == record["reviewer_principal_id"]
                              and x["identity"] != record["identity"]]
                if duplicates:
                    errors.append(f"{owner}: reviewer has multiple first-pass submissions for one session")
                pins = review_pins(record["artifact_snapshot_refs"], owner, workspace)
                if session and pins != {(_refkey(r), r.get("version")) for r in session["artifact_refs"]}:
                    errors.append(f"{owner}: submission snapshot must match the session snapshot")
                for finding_ref in record["finding_refs"]:
                    resolve(finding_ref, "finding", owner, workspace)
            elif collection == "ReviewRelease":
                session = resolve(record["session_ref"], "review_session", owner, workspace)
                if record["released_by"]["actor_type"] != "human":
                    errors.append(f"{owner}: only a human authority may release reviews")
                require_grant(record["authority_grant_ref"], "review.release",
                              record["released_by"]["principal_id"], record["session_ref"], owner, workspace)
                if session and (session["status"] not in {"released", "closed"}
                                or session.get("release_ref") != {
                                    "kind": "review_release", "identity": record["identity"]}):
                    errors.append(f"{owner}: release requires its linked released or closed session")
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
                if record.get("causation_id") is not None:
                    causes = [x for x in records.get("CollaborationEvent", [])
                              if x["identity"]["workspace_id"] == workspace
                              and x["identity"]["local_id"] == record["causation_id"]]
                    if not causes:
                        errors.append(f"{owner}: causation_id does not resolve to a same-workspace collaboration event")
    return errors
