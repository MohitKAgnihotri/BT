#!/usr/bin/env python3
"""Validate BT v2 execution records and cross-record invariants."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "execution-records-v2.schema.json"


def load_schema() -> dict[str, Any]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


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


def validate_execution_graph(records: dict[str, list[dict[str, Any]]]) -> list[str]:
    """Validate referential integrity beyond JSON Schema's single-record scope."""
    errors: list[str] = []
    by_type: dict[str, dict[tuple[str, str, str], dict[str, Any]]] = {}
    for record_collection, items in records.items():
        for item in items:
            entity_type = item["identity"]["entity_type"]
            key = _key(item["identity"])
            if entity_type not in by_type:
                by_type[entity_type] = {}
            if key in by_type[entity_type]:
                errors.append(f"duplicate identity: {key}")
            by_type[entity_type][key] = item
            if record_collection.endswith("V2") and entity_type != record_collection.removesuffix("V2").lower():
                # Record schema names and domain entity names are intentionally distinct,
                # but the declared identity type must still be explicit and consistent.
                pass

    def resolve(ref: dict[str, Any], expected: str, owner: str) -> dict[str, Any] | None:
        key = _ref_key(ref)
        if ref.get("kind") != expected:
            errors.append(f"{owner}: expected {expected} reference, got {ref.get('kind')}")
            return None
        target = by_type.get(expected, {}).get(key)
        if target is None:
            errors.append(f"{owner}: unresolved {expected} reference {key}")
        return target

    for assignment in records.get("AssignmentV2", []):
        owner = f"assignment {_key(assignment['identity'])}"
        task = resolve(assignment["task_ref"], "task", owner)
        run = resolve(assignment["workflow_run_ref"], "workflow_run", owner)
        stage = resolve(assignment["stage_run_ref"], "stage_run", owner)
        if task and run and task["identity"]["workspace_id"] != run["identity"]["workspace_id"]:
            errors.append(f"{owner}: task and workflow run cross workspace")
        if run and stage and stage["workflow_run_ref"] != assignment["workflow_run_ref"]:
            errors.append(f"{owner}: stage run belongs to a different workflow run")
        if stage and stage.get("role_slot_ids") is not None and assignment["role_slot_id"] not in stage["role_slot_ids"]:
            errors.append(f"{owner}: role slot is not allowed by the stage run")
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

    for handoff in records.get("HandoffV2", []):
        owner = f"handoff {_key(handoff['identity'])}"
        resolve(handoff["workflow_run_ref"], "workflow_run", owner)
        if handoff["status"] in {"delivered", "acknowledged"} and not handoff.get("delivery_receipt_ref"):
            errors.append(f"{owner}: delivered handoff requires a durable receipt")
    return errors
