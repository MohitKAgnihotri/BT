#!/usr/bin/env python3
"""Validate BT v2 execution records and cross-record invariants."""
from __future__ import annotations
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "execution-records-v2.schema.json"


_SCHEMA_CACHE: dict[str, Any] | None = None


def load_schema() -> dict[str, Any]:
    global _SCHEMA_CACHE
    if _SCHEMA_CACHE is None:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        _SCHEMA_CACHE = schema
    return _SCHEMA_CACHE


def map_v1_decision_status(status: str) -> dict[str, Any]:
    """Read-only compatibility interpretation; never mutate the source v1 record."""
    mapping = {
        "proposed": {"record_status": "pending"},
        "accepted": {"record_status": "recorded", "outcome": "accept"},
        "rejected": {"record_status": "recorded", "outcome": "reject"},
        "deferred": {"record_status": "recorded", "outcome": "defer"},
        "needs_more_work": {"record_status": "recorded", "outcome": "request_changes"},
    }
    if status not in mapping:
        raise ValueError(f"unsupported v1 decision status: {status}")
    return dict(mapping[status])


def validate_task_decision_transition(
    current_status: str, outcome: str, next_status: str
) -> list[str]:
    if outcome == "defer" and (
        current_status != "awaiting_review" or next_status != "awaiting_review"
    ):
        return ["defer is valid only from and must leave the task awaiting_review"]
    return []


def validate_core_workspace_references(record: dict[str, Any]) -> list[str]:
    """Keep internal core references inside their owning workspace."""
    errors: list[str] = []
    workspace_id = record.get("workspace_id")
    if not workspace_id:
        errors.append("core record requires workspace_id")

    def visit(value: Any, path: str) -> None:
        if isinstance(value, dict):
            if "kind" in value and "id" in value:
                if value["kind"] != "external":
                    reference_workspace = value.get("workspace_id")
                    if not reference_workspace:
                        errors.append(f"{path}: internal reference requires workspace_id")
                    elif reference_workspace != workspace_id:
                        errors.append(f"{path}: internal reference crosses workspace")
                return
            for key, child in value.items():
                if key != "metadata":
                    visit(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, f"{path}[{index}]")

    visit(record, "record")
    return errors


def parse_timestamp(value):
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


def canonical_json_digest(value: Any) -> str:
    """Return SHA-256 for a canonical UTF-8 JSON representation."""
    canonical = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def role_definition_digest(definition: dict[str, Any]) -> str:
    """Return the SHA-256 pin for a role's canonical JSON representation."""
    return canonical_json_digest(definition)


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
    return (identity["workspace_id"], identity["entity_type"], identity["local_id"])


def _ref_key(ref: dict[str, Any]) -> tuple[str, str, str]:
    return _key(ref["identity"])


def validate_execution_graph(
    records: dict[str, list[dict[str, Any]]],
    role_definitions: dict[str, dict[str, Any]] | None = None,
) -> list[str]:
    """Validate referential integrity beyond JSON Schema's single-record scope."""
    errors: list[str] = []
    by_type: dict[str, dict[tuple[str, str, str], dict[str, Any]]] = {}

    def check_workspace(value: Any, workspace: str, owner: str) -> None:
        if isinstance(value, dict):
            if "kind" in value and "identity" in value:
                if value["kind"] != value["identity"]["entity_type"]:
                    errors.append(f"{owner}: reference kind and identity type mismatch")
                if value["kind"] != "external" and value["identity"]["workspace_id"] != workspace:
                    errors.append(f"{owner}: internal reference crosses workspace")
                return
            for name, child in value.items():
                if name != "metadata":
                    check_workspace(child, workspace, owner)
        elif isinstance(value, list):
            for child in value:
                check_workspace(child, workspace, owner)

    for record_collection, items in records.items():
        for item in items:
            entity_type = item["identity"]["entity_type"]
            key = _key(item["identity"])
            if entity_type not in by_type:
                by_type[entity_type] = {}
            if key in by_type[entity_type]:
                errors.append(f"duplicate identity: {key}")
            by_type[entity_type][key] = item
            check_workspace(item, item["identity"]["workspace_id"],
                            f"{record_collection} {key}")

    if role_definitions is not None:
        for run in by_type.get("workflow_run", {}).values():
            pinned_roles = run.get("config_pins", {}).get("role_digests", {})
            for role_key, pinned_digest in pinned_roles.items():
                definition = role_definitions.get(role_key)
                if definition is None:
                    errors.append(f"workflow run {_key(run['identity'])}: role definition {role_key} is unresolved")
                elif role_definition_digest(definition) != pinned_digest:
                    errors.append(f"workflow run {_key(run['identity'])}: role digest mismatch for {role_key}")

    def resolve(ref: dict[str, Any], expected: str, owner: str) -> dict[str, Any] | None:
        key = _ref_key(ref)
        if ref.get("kind") != expected:
            errors.append(f"{owner}: expected {expected} reference, got {ref.get('kind')}")
            return None
        target = by_type.get(expected, {}).get(key)
        if target is None:
            errors.append(f"{owner}: unresolved {expected} reference {key}")
        return target

    task_iterations = records.get("task_iteration", []) + records.get("TaskIterationV2", [])
    iteration_numbers: set[tuple[tuple[str, str, str], int]] = set()
    for iteration in task_iterations:
        owner = f"task iteration {_key(iteration['identity'])}"
        resolve(iteration["task_ref"], "task", owner)
        iteration_number = iteration["iteration"]
        number_key = (_ref_key(iteration["task_ref"]), iteration_number)
        if number_key in iteration_numbers:
            errors.append(f"{owner}: duplicate task iteration number")
        iteration_numbers.add(number_key)
        predecessor_ref = iteration.get("predecessor_ref")
        if iteration_number == 1 and predecessor_ref:
            errors.append(f"{owner}: first task iteration cannot have a predecessor")
        elif iteration_number > 1:
            if not predecessor_ref:
                errors.append(f"{owner}: later task iteration requires a predecessor")
            else:
                predecessor = resolve(predecessor_ref, "task_iteration", owner)
                if predecessor:
                    if predecessor["task_ref"] != iteration["task_ref"]:
                        errors.append(f"{owner}: predecessor belongs to a different task")
                    if predecessor["iteration"] != iteration_number - 1:
                        errors.append(f"{owner}: predecessor is not the previous task iteration")

    workflow_runs = records.get("workflow_run", []) + records.get("WorkflowRunV2", [])
    for run in workflow_runs:
        if not run.get("task_ref") or not run.get("task_iteration_ref"):
            continue
        owner = f"workflow run {_key(run['identity'])}"
        resolve(run["task_ref"], "task", owner)
        iteration = resolve(run["task_iteration_ref"], "task_iteration", owner)
        if iteration and iteration["task_ref"] != run["task_ref"]:
            errors.append(f"{owner}: iteration belongs to a different task")

    for assignment in records.get("AssignmentV2", []):
        owner = f"assignment {_key(assignment['identity'])}"
        task = resolve(assignment["task_ref"], "task", owner)
        run = resolve(assignment["workflow_run_ref"], "workflow_run", owner)
        stage = resolve(assignment["stage_run_ref"], "stage_run", owner)
        if task and run and task["identity"]["workspace_id"] != run["identity"]["workspace_id"]:
            errors.append(f"{owner}: task and workflow run cross workspace")
        if run and run.get("task_ref") and _ref_key(run["task_ref"]) != _ref_key(assignment["task_ref"]):
            errors.append(f"{owner}: assignment task differs from workflow run task")
        if run and stage and stage["workflow_run_ref"] != assignment["workflow_run_ref"]:
            errors.append(f"{owner}: stage run belongs to a different workflow run")
        if stage and assignment["role_slot_id"] not in stage.get("role_slot_ids", []):
            errors.append(f"{owner}: role slot is not allowed by the stage run")
        if run:
            role_ref = assignment["role_ref"]
            role_id = role_ref.get("identity", {}).get("local_id")
            role_version = role_ref.get("version")
            role_digests = run.get("config_pins", {}).get("role_digests", {})
            if role_ref.get("kind") != "role" or not role_version:
                errors.append(f"{owner}: role reference requires an exact pinned version")
            elif f"{role_id}@{role_version}" not in role_digests:
                errors.append(f"{owner}: role digest is not pinned for {role_id}@{role_version}")
        for relationship in ("task_ref", "workflow_run_ref", "stage_run_ref", "role_ref"):
            if assignment[relationship]["identity"]["workspace_id"] != assignment["identity"]["workspace_id"]:
                errors.append(f"{owner}: {relationship} crosses workspace")
        for dependency in assignment.get("depends_on", []):
            dep = resolve(dependency, "assignment", owner)
            if dep and dep["workflow_run_ref"] != assignment["workflow_run_ref"]:
                errors.append(f"{owner}: dependency crosses workflow run")

    for invocation in records.get("InvocationV2", []):
        owner = f"invocation {_key(invocation['identity'])}"
        assignment = resolve(invocation["assignment_ref"], "assignment", owner)
        run = resolve(invocation["workflow_run_ref"], "workflow_run", owner)
        stage = resolve(invocation["stage_run_ref"], "stage_run", owner)
        if assignment:
            if assignment["workflow_run_ref"] != invocation["workflow_run_ref"]:
                errors.append(f"{owner}: assignment/workflow run mismatch")
            if assignment["stage_run_ref"] != invocation["stage_run_ref"]:
                errors.append(f"{owner}: assignment/stage run mismatch")
        if run and stage and stage["workflow_run_ref"] != invocation["workflow_run_ref"]:
            errors.append(f"{owner}: stage run belongs to a different workflow run")
        for relationship in ("workflow_run_ref", "stage_run_ref", "assignment_ref",
                             "participant_binding_ref", "context_snapshot_ref", "output_contract_ref"):
            if invocation[relationship]["identity"]["workspace_id"] != invocation["identity"]["workspace_id"]:
                errors.append(f"{owner}: {relationship} crosses workspace")

    attempt_ordinals: set[tuple[tuple[str, str, str], int]] = set()
    for attempt in records.get("AttemptV2", []):
        owner = f"attempt {_key(attempt['identity'])}"
        invocation = resolve(attempt["invocation_ref"], "invocation", owner)
        key = (_ref_key(attempt["invocation_ref"]), attempt["ordinal"])
        if key in attempt_ordinals:
            errors.append(f"{owner}: duplicate attempt ordinal for invocation")
        attempt_ordinals.add(key)
        if invocation and attempt["binding_ref"] != invocation["participant_binding_ref"]:
            errors.append(f"{owner}: attempt binding differs from pinned invocation binding")

    for event in records.get("WorkflowEventV2", []):
        owner = f"event {_key(event['identity'])}"
        if event["entity_ref"]["identity"]["entity_type"] != event["entity_ref"]["kind"]:
            errors.append(f"{owner}: entity reference kind and identity type mismatch")
        target = resolve(event["entity_ref"], event["entity_ref"]["kind"], owner)
        if target and target["identity"]["workspace_id"] != event["identity"]["workspace_id"]:
            errors.append(f"{owner}: event and target entity cross workspace")
        if event["event_type"].startswith("lifecycle.transition") and event["actor_type"] in {"agent", "runtime_adapter"}:
            errors.append(f"{owner}: agents and runtime adapters cannot author lifecycle transitions")
        if event["event_type"] == "decision.recorded" and event["actor_type"] != "human":
            errors.append(f"{owner}: decision outcome must be recorded by a human actor")
        if event.get("workflow_run_ref"):
            run = resolve(event["workflow_run_ref"], "workflow_run", owner)
            if run and run["identity"]["workspace_id"] != event["identity"]["workspace_id"]:
                errors.append(f"{owner}: event and workflow run cross workspace")

    for stage in records.get("StageRunV2", []):
        if stage.get("status") != "skipped":
            continue
        owner = f"stage run {_key(stage['identity'])}"
        if not stage.get("required"):
            if stage.get("skip_policy") != "optional_only":
                errors.append(f"{owner}: optional skipped stage requires optional_only policy")
            continue
        if stage.get("skip_policy") != "explicit_waiver":
            errors.append(f"{owner}: required skipped stage needs explicit_waiver policy")
            continue
        waiver_ref = stage.get("waiver_ref")
        if not waiver_ref:
            errors.append(f"{owner}: required skipped stage needs a stage waiver record")
            continue
        waiver = resolve(waiver_ref, "stage_skip_waiver", owner)
        if not waiver:
            continue
        expected_stage_ref = {"kind": "stage_run", "identity": stage["identity"]}
        if waiver["stage_run_ref"] != expected_stage_ref:
            errors.append(f"{owner}: waiver targets a different stage run")
        if waiver["workflow_run_ref"] != stage["workflow_run_ref"]:
            errors.append(f"{owner}: waiver targets a different workflow run")
        if waiver["status"] != "approved":
            errors.append(f"{owner}: stage waiver is not approved")
        if waiver["authorized_by"].get("actor_type") != "human":
            errors.append(f"{owner}: stage waiver must be authorized by a human")
        if not waiver["authorization_decision_ref"]:
            errors.append(f"{owner}: stage waiver requires an authorization decision reference")
        if waiver["reason"] != stage["skip_reason"]:
            errors.append(f"{owner}: stage skip reason differs from waiver reason")
        waived_at = parse_timestamp(stage.get("waived_at"))
        issued_at = parse_timestamp(waiver.get("issued_at"))
        expires_at = parse_timestamp(waiver.get("expires_at"))
        if waived_at is None or issued_at is None or expires_at is None:
            errors.append(f"{owner}: invalid or missing waiver timestamp")
        else:
            if issued_at > waived_at:
                errors.append(f"{owner}: waiver was issued after the stage was skipped")
            if expires_at <= waived_at:
                errors.append(f"{owner}: stage waiver expired before the stage was skipped")

    for handoff in records.get("HandoffV2", []):
        owner = f"handoff {_key(handoff['identity'])}"
        run = resolve(handoff["workflow_run_ref"], "workflow_run", owner)
        if run and not any(
            participant_ref.get("kind") == "participant"
            and _ref_key(participant_ref) == _ref_key(handoff["recipient_ref"])
            for participant_ref in run.get("participant_refs", [])
        ):
            errors.append(f"{owner}: recipient is not bound to the workflow run")
        if handoff["status"] in {"delivered", "acknowledged", "declined"} and not handoff.get("delivery_receipt_ref"):
            errors.append(f"{owner}: delivered handoff requires a durable receipt")
        if handoff["status"] in {"acknowledged", "declined"}:
            acknowledgement_ref = handoff.get("acknowledgement_ref")
            if not acknowledgement_ref:
                errors.append(f"{owner}: recipient acknowledgement is required")
                continue
            acknowledgement = resolve(
                acknowledgement_ref, "handoff_acknowledgement", owner
            )
            if acknowledgement:
                acknowledged_handoff = resolve(
                    acknowledgement["handoff_ref"], "handoff", owner
                )
                if acknowledged_handoff and _key(acknowledged_handoff["identity"]) != _key(
                    handoff["identity"]
                ):
                    errors.append(f"{owner}: acknowledgement references a different handoff")
                if _ref_key(acknowledgement["actor_ref"]) != _ref_key(handoff["recipient_ref"]):
                    errors.append(f"{owner}: acknowledgement actor differs from recipient")
                expected_response = "accepted" if handoff["status"] == "acknowledged" else "declined"
                if acknowledgement["response"] != expected_response:
                    errors.append(f"{owner}: acknowledgement response does not match handoff status")
        if handoff["status"] == "expired":
            expires_at = handoff.get("expires_at")
            expired_at = handoff.get("expired_at")
            if not expires_at or not expired_at:
                errors.append(f"{owner}: expired handoff requires deadline and expired_at")
                continue
            deadline = parse_timestamp(expires_at)
            expiry = parse_timestamp(expired_at)
            if deadline is None or expiry is None:
                errors.append(f"{owner}: invalid handoff expiry timestamp")
            elif expiry < deadline:
                errors.append(f"{owner}: expired before its deadline")
    return errors
