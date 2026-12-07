#!/usr/bin/env python3
"""Validate BT's reference configuration. Requires Python 3.10+ and jsonschema 4.x."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError as exc:
    raise SystemExit("Install validation dependencies: python -m pip install -r requirements-dev.txt") from exc

try:
    from scripts.validate_execution_contracts import validate_core_workspace_references
except ModuleNotFoundError:
    from validate_execution_contracts import validate_core_workspace_references

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "examples" / "technical-design-review"
SCHEMAS = ROOT / "schemas"


def load(path: Path) -> Any:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def schema_errors(instance: Any, schema: dict, label: str) -> list[str]:
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return [
        f"SCHEMA {label} {list(error.absolute_path)}: {error.message}"
        for error in validator.iter_errors(instance)
    ]


def dependency_stage_id(dependency: Any) -> str | None:
    if isinstance(dependency, dict):
        stage_id = dependency.get("stage_id")
        return stage_id if isinstance(stage_id, str) else None
    return dependency if isinstance(dependency, str) else None


def ancestors(stage_id: str, stage_map: dict[str, dict]) -> set[str]:
    found: set[str] = set()
    pending = [
        dependency_stage_id(dependency)
        for dependency in stage_map[stage_id].get("depends_on", [])
    ]
    while pending:
        item = pending.pop()
        if item is None or item in found or item not in stage_map:
            continue
        found.add(item)
        pending.extend(
            dependency_stage_id(dependency)
            for dependency in stage_map[item].get("depends_on", [])
        )
    return found


def semantic_errors(roles: list[dict], squad: dict, workflow: dict, task_bundle: dict) -> list[str]:
    errors: list[str] = []
    role_map = {(r["id"], r["version"]): r for r in roles}
    if len(role_map) != len(roles):
        errors.append("CFG-001 duplicate role ID/version")

    slots = squad.get("members", [])
    slot_ids = [m.get("slot_id") for m in slots]
    if len(set(slot_ids)) != len(slot_ids):
        errors.append("CFG-003 duplicate squad slot")
    slot_map = {m.get("slot_id"): m for m in slots}
    for member in slots:
        slot = member.get("slot_id")
        if member.get("min_participants", 0) > member.get("max_participants", 0):
            errors.append(f"CFG-003 invalid cardinality for slot {slot}")
        if member.get("required") and member.get("min_participants", 0) < 1:
            errors.append(f"CFG-004 required slot has zero minimum: {slot}")
        if (member.get("role_id"), member.get("role_version")) not in role_map:
            errors.append(f"CFG-002 unresolved role {member.get('role_id')}@{member.get('role_version')}")

    workflow_ref = squad.get("workflow_ref")
    if isinstance(workflow_ref, dict):
        if (workflow_ref.get("id"), workflow_ref.get("version")) != (
            workflow.get("id"),
            workflow.get("version"),
        ):
            errors.append("CFG-005 workflow_ref ID/version does not match workflow definition")
    else:
        errors.append("CFG-005 workflow_ref must identify a versioned workflow definition")

    stages = workflow.get("stages", [])
    stage_ids = [s.get("id") for s in stages]
    if len(set(stage_ids)) != len(stage_ids):
        errors.append("CFG-001 duplicate workflow stage ID")
    stage_map = {s.get("id"): s for s in stages}
    producers: dict[str, str] = {}
    for stage in stages:
        stage_id = stage.get("id")
        completion_policy = workflow.get("completion_policy", {})
        if stage.get("required"):
            if stage.get("failure_policy") == "allow_optional_failure":
                errors.append(f"CFG-013 required stage cannot allow optional failure: {stage_id}")
            if stage.get("skip_policy") == "optional_only":
                errors.append(f"CFG-013 required stage cannot use optional-only skip policy: {stage_id}")
        if (
            stage.get("skip_policy") == "explicit_waiver"
            or stage.get("failure_policy") == "explicit_waiver"
        ) and completion_policy.get("allow_explicit_waiver") is not True:
            errors.append(f"CFG-013 explicit waiver policy is not enabled for {stage_id}")

        for target in stage.get("target_slots", []):
            if target != "decision-owner" and target not in slot_map:
                errors.append(f"CFG-005 unknown target slot {target} in {stage.get('id')}")
        dependency_ids: set[str] = set()
        for dependency in stage.get("depends_on", []):
            dependency_id = dependency_stage_id(dependency)
            if dependency_id is None:
                errors.append(f"CFG-006 invalid dependency in {stage_id}")
                continue
            if dependency_id in dependency_ids:
                errors.append(f"CFG-006 duplicate dependency {dependency_id} in {stage_id}")
            dependency_ids.add(dependency_id)
            if dependency_id not in stage_map:
                errors.append(f"CFG-006 unknown dependency {dependency_id} in {stage_id}")
                continue
            if dependency_id == stage_id:
                errors.append(f"CFG-006 self dependency in {dependency_id}")
                continue
            if not isinstance(dependency, dict):
                errors.append(f"CFG-006 dependency {dependency_id} in {stage_id} must declare a condition")
                continue
            condition = dependency.get("condition")
            if not isinstance(condition, dict):
                errors.append(f"CFG-006 dependency {dependency_id} in {stage_id} has no condition")
                continue
            if condition.get("type") == "human_waiver" and workflow.get(
                "completion_policy", {}
            ).get("allow_explicit_waiver") is not True:
                errors.append(f"CFG-013 human waiver dependency is not enabled in {stage_id}")
        for output in stage.get("produces", []):
            if output in producers:
                errors.append(f"CFG-001 duplicate output producer {output}")
            producers[output] = stage.get("id")

    for stage in stages:
        for dependency in stage.get("depends_on", []):
            dependency_id = dependency_stage_id(dependency)
            condition = dependency.get("condition") if isinstance(dependency, dict) else None
            if not isinstance(condition, dict) or dependency_id not in stage_map:
                continue
            if condition.get("type") == "output_type":
                output_type = condition.get("output_type")
                if producers.get(output_type) != dependency_id:
                    errors.append(
                        f"CFG-016 output type {output_type} is not produced by dependency {dependency_id}"
                    )
            elif condition.get("type") == "completed_members_minimum":
                capacity = sum(
                    slot_map[slot].get("max_participants", 0)
                    for slot in stage_map[dependency_id].get("target_slots", [])
                    if slot in slot_map
                )
                if condition.get("minimum_completed_members", 0) > capacity:
                    errors.append(
                        f"CFG-016 completed-member minimum exceeds capacity of dependency {dependency_id}"
                    )

    indegree = {sid: 0 for sid in stage_ids}
    children = {sid: [] for sid in stage_ids}
    for stage in stages:
        for dependency in stage.get("depends_on", []):
            dep = dependency_stage_id(dependency)
            if dep in stage_map:
                indegree[stage["id"]] += 1
                children[dep].append(stage["id"])
    ready = sorted(sid for sid, degree in indegree.items() if degree == 0)
    ordered: list[str] = []
    while ready:
        sid = ready.pop(0)
        ordered.append(sid)
        for child in sorted(children[sid]):
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
                ready.sort()
    if len(ordered) != len(stage_ids):
        errors.append("CFG-006 workflow dependency cycle")

    starts = {sid for sid in stage_ids if not stage_map[sid].get("depends_on")}
    reachable = set(starts)
    for sid in ordered:
        if sid in reachable:
            reachable.update(children[sid])
    if len(reachable) != len(stage_ids):
        errors.append("CFG-007 one or more stages are unreachable")
    terminals = {sid for sid in stage_ids if not children[sid]}
    close_out = {s["id"] for s in stages if s.get("type") == "close_out"}
    if not close_out or not close_out.issubset(terminals):
        errors.append("CFG-007 workflow must terminate in a close_out stage")
    can_reach_close_out = set(close_out)
    for close_id in close_out:
        can_reach_close_out.update(ancestors(close_id, stage_map))
    if can_reach_close_out != set(stage_ids):
        errors.append("CFG-007 every workflow stage must lead to close_out")

    for stage in stages:
        for item in stage.get("required_inputs", []):
            if item in {"task", "design-material"}:
                continue
            producer = producers.get(item)
            if producer is None:
                errors.append(f"CFG-008 no producer for required input {item} in {stage['id']}")
            elif producer not in ancestors(stage["id"], stage_map):
                errors.append(f"CFG-008 producer {producer} is not an ancestor of {stage['id']} for {item}")

    for stage in stages:
        if stage.get("type") == "human_review":
            if stage.get("target_slots") != ["decision-owner"]:
                errors.append("CFG-012 human review must target only decision-owner")
            checkpoint = stage.get("human_checkpoint", {})
            if checkpoint.get("required") is not True or checkpoint.get("decision_owner_required") is not True:
                errors.append("CFG-012 human review checkpoint and decision owner are mandatory")
    if not any(s.get("type") == "human_review" for s in stages):
        errors.append("CFG-012 workflow has no human decision stage")

    isolated_roles = {r["id"] for r in roles if r.get("independence", {}).get("first_pass_isolation")}
    investigation = next((s for s in stages if s.get("type") == "investigation"), None)
    if isolated_roles and investigation is None:
        errors.append("CFG-010 independent roles require an investigation stage")
    if investigation:
        if investigation.get("execution_mode") not in {"parallel", "fan_out"}:
            errors.append("CFG-010 independent investigation must use parallel/fan_out mode")
        investigation_roles = {
            slot_map[slot]["role_id"]
            for slot in investigation.get("target_slots", [])
            if slot in slot_map
        }
        if not isolated_roles.intersection(investigation_roles):
            errors.append("CFG-010 investigation stage does not include isolated review roles")

    for stage in stages:
        earlier_roles = {
            slot_map[slot]["role_id"]
            for ancestor in ancestors(stage["id"], stage_map)
            for slot in stage_map[ancestor].get("target_slots", []) if slot in slot_map}
        for slot in stage.get("target_slots", []):
            member = slot_map.get(slot, {})
            role = role_map.get((member.get("role_id"), member.get("role_version")), {})
            if not role.get("independence", {}).get("first_pass_isolation") or role["id"] in earlier_roles:
                continue
            forbidden = set(role["independence"].get("must_not_receive", []))
            for item in stage.get("required_inputs", []):
                producer = stage_map.get(producers.get(item), {})
                producer_roles = {slot_map[s]["role_id"] for s in producer.get("target_slots", [])
                                  if s in slot_map}
                if (item in forbidden or (producer_roles & isolated_roles) - {role["id"]}
                        or ("synthesized_conclusions" in forbidden and producer.get("type") == "synthesis")):
                    errors.append(f"CFG-010 isolated first pass {role['id']} cannot receive {item} in {stage['id']}")

    task = task_bundle.get("task", {})
    for record in [task, *task_bundle.get("assignments", [])]:
        for error in validate_core_workspace_references(record):
            errors.append(f"CFG-001 core record {record.get('id')}: {error}")
    known_roles = {r["id"] for r in roles}
    for assignment in task_bundle.get("assignments", []):
        role_id = assignment.get("role_id")
        if role_id not in known_roles:
            errors.append(f"CFG-002 task assignment has unknown role {role_id}")
        if assignment.get("task_id") != task.get("id"):
            errors.append(f"CFG-001 assignment {assignment.get('id')} references a different task")
        if assignment.get("workspace_id") != task.get("workspace_id"):
            errors.append(f"CFG-001 assignment {assignment.get('id')} crosses workspace")
        if assignment.get("role_version") and (role_id, assignment["role_version"]) not in role_map:
            errors.append(f"CFG-002 assignment role version does not resolve: {role_id}")
    assignments = task_bundle.get("assignments", [])
    assignment_ids = [a.get("id") for a in assignments]
    if len(set(assignment_ids)) != len(assignment_ids):
        errors.append("CFG-001 duplicate assignment ID")
    assignment_map = {a.get("id"): a for a in assignments}
    assignment_indegree = {aid: 0 for aid in assignment_ids}
    assignment_children = {aid: [] for aid in assignment_ids}
    for assignment in assignments:
        for dependency in assignment.get("depends_on", []):
            if dependency not in assignment_map:
                errors.append(f"CFG-006 unknown assignment dependency {dependency}")
            else:
                assignment_indegree[assignment["id"]] += 1
                assignment_children[dependency].append(assignment["id"])
    queue = [aid for aid, degree in assignment_indegree.items() if degree == 0]
    visited = 0
    while queue:
        aid = queue.pop()
        visited += 1
        for child in assignment_children[aid]:
            assignment_indegree[child] -= 1
            if assignment_indegree[child] == 0:
                queue.append(child)
    if visited != len(assignment_ids):
        errors.append("CFG-006 assignment dependency cycle")
    return errors


def main() -> int:
    roles = load(BUNDLE / "roles.json")
    squad = load(BUNDLE / "squad.json")
    workflow: dict[str, Any] = {}
    workflow_label = "workflow.json"
    task_bundle = load(ROOT / "examples" / "technical-design-review.json")
    errors: list[str] = []
    for schema_path in sorted(SCHEMAS.glob("*.schema.json")):
        try:
            Draft202012Validator.check_schema(load(schema_path))
        except Exception as exc:
            errors.append(f"SCHEMA-DEFINITION {schema_path.name}: {exc}")

    catalog_schema = load(SCHEMAS / "role-catalog-v1.schema.json")
    errors.extend(schema_errors(roles, catalog_schema, "roles.json"))
    workflow_ref = squad.get("workflow_ref", "")
    if not isinstance(workflow_ref, dict):
        errors.append("CFG-005 workflow_ref must identify a versioned workflow definition")
    else:
        ref_path = Path(workflow_ref.get("path", ""))
        if ref_path.is_absolute() or ".." in ref_path.parts:
            errors.append("CFG-005 workflow_ref must be a local relative path inside the configuration bundle")
        else:
            resolved_workflow = (BUNDLE / ref_path).resolve()
            try:
                resolved_workflow.relative_to(BUNDLE.resolve())
                if not resolved_workflow.is_file():
                    errors.append("CFG-005 workflow_ref does not resolve to a workflow definition")
                else:
                    referenced_workflow = load(resolved_workflow)
                    workflow = referenced_workflow
                    workflow_label = ref_path.as_posix()
                    if (
                        referenced_workflow.get("id") != workflow_ref.get("id")
                        or referenced_workflow.get("version") != workflow_ref.get("version")
                    ):
                        errors.append("CFG-005 workflow_ref does not match referenced workflow ID/version")
            except ValueError:
                errors.append("CFG-005 workflow_ref escapes the configuration bundle")

    role_schema = load(SCHEMAS / "role-v1.schema.json")
    for index, role in enumerate(roles):
        errors.extend(schema_errors(role, role_schema, f"roles.json[{index}]"))
    errors.extend(schema_errors(squad, load(SCHEMAS / "squad-v1.schema.json"), "squad.json"))
    errors.extend(schema_errors(workflow, load(SCHEMAS / "workflow-v1.schema.json"), workflow_label))

    core = load(SCHEMAS / "core-v1.schema.json")
    core_records = [("Task", task_bundle["task"], "task")] + [
        ("Assignment", record, f"assignments/{index}")
        for index, record in enumerate(task_bundle.get("assignments", []))]
    for kind, record, pointer in core_records:
        record_schema = {"$schema": core["$schema"], "$ref": f"#/$defs/{kind}",
                         "$defs": core["$defs"]}
        errors.extend(schema_errors(record, record_schema,
                                    f"technical-design-review.json#/{pointer}"))
    errors.extend(semantic_errors(roles, squad, workflow, task_bundle))

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("BT configuration validation passed: schemas and semantic rules.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
