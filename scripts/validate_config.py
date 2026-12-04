#!/usr/bin/env python3
"""Deterministic validation for the BT technical-design-review configuration.

Requires Python 3.10+ and jsonschema 4.x. No network references are resolved.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError as exc:
    raise SystemExit("Install validation dependencies: python -m pip install -r requirements-dev.txt") from exc

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "examples" / "technical-design-review"
SCHEMAS = ROOT / "schemas"


def load(path: Path) -> Any:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def schema_errors(instance: Any, schema_path: Path, instance_path: Path) -> list[str]:
    schema = load(schema_path)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return [
        f"SCHEMA {instance_path.relative_to(ROOT)} {list(error.absolute_path)}: {error.message}"
        for error in validator.iter_errors(instance)
    ]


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
        if member.get("min_participants", 0) > member.get("max_participants", 0):
            errors.append(f"CFG-003 invalid cardinality for slot {member.get('slot_id')}")
        if member.get("required") and member.get("min_participants", 0) < 1:
            errors.append(f"CFG-004 required slot has zero minimum: {member.get('slot_id')}")
        if (member.get("role_id"), member.get("role_version")) not in role_map:
            errors.append(f"CFG-002 unresolved role {member.get('role_id')}@{member.get('role_version')}")
    stages = workflow.get("stages", [])
    stage_ids = [s.get("id") for s in stages]
    if len(set(stage_ids)) != len(stage_ids):
        errors.append("CFG-001 duplicate workflow stage ID")
    stage_map = {s.get("id"): s for s in stages}
    producers: dict[str, str] = {}
    for stage in stages:
        for target in stage.get("target_slots", []):
            if target != "decision-owner" and target not in slot_map:
                errors.append(f"CFG-005 unknown target slot {target} in {stage.get('id')}")
        for dep in stage.get("depends_on", []):
            if dep not in stage_map:
                errors.append(f"CFG-006 unknown dependency {dep} in {stage.get('id')}")
            if dep == stage.get("id"):
                errors.append(f"CFG-006 self dependency in {dep}")
        for output in stage.get("produces", []):
            if output in producers:
                errors.append(f"CFG-001 duplicate output producer {output}")
            producers[output] = stage.get("id")
    # Kahn topological sort detects cycles and provides deterministic reachability.
    indegree = {sid: 0 for sid in stage_ids}
    children = {sid: [] for sid in stage_ids}
    for stage in stages:
        for dep in stage.get("depends_on", []):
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
    for stage in stages:
        for item in stage.get("required_inputs", []):
            if item in {"task", "design-material"}:
                continue
            producer = producers.get(item)
            if producer is None:
                errors.append(f"CFG-008 no producer for required input {item} in {stage['id']}")
            elif producer not in stage.get("depends_on", []) and producer not in ancestors(stage["id"], stage_map):
                errors.append(f"CFG-008 producer {producer} is not an ancestor of {stage['id']} for {item}")
    for stage in stages:
        if stage.get("type") == "human_review":
            if stage.get("target_slots") != ["decision-owner"]:
                errors.append("CFG-012 human review must target only decision-owner")
            if not stage.get("human_checkpoint", {}).get("required"):
                errors.append("CFG-012 human review checkpoint is mandatory")
    if not any(s.get("type") == "human_review" for s in stages):
        errors.append("CFG-012 workflow has no human decision stage")
    independent = [r for r in roles if r.get("independence", {}).get("first_pass_isolation")]
    investigation = next((s for s in stages if s.get("type") == "investigation"), None)
    if independent and investigation is None:
        errors.append("CFG-010 independent roles require an investigation stage")
    if investigation:
        if investigation.get("execution_mode") not in {"parallel", "fan_out"}:
            errors.append("CFG-010 independent investigation must use parallel/fan_out mode")
        if any(slot not in slot_map for slot in investigation.get("target_slots", [])):
            errors.append("CFG-010 investigation target does not resolve")
    task = task_bundle.get("task", {})
    known_roles = {r["id"] for r in roles}
    for assignment in task_bundle.get("assignments", []):
        if assignment.get("role_id") not in known_roles:
            errors.append(f"CFG-002 legacy task assignment has unknown role {assignment.get('role_id')}")
        if assignment.get("task_id") != task.get("id"):
            errors.append(f"CFG-001 assignment {assignment.get('id')} references a different task")
        if assignment.get("role_version") and (assignment["role_id"], assignment["role_version"]) not in role_map:
            errors.append(f"CFG-002 assignment role version does not resolve: {assignment.get('role_id')}")
    return errors


def ancestors(stage_id: str, stage_map: dict[str, dict]) -> set[str]:
    found: set[str] = set()
    pending = list(stage_map[stage_id].get("depends_on", []))
    while pending:
        item = pending.pop()
        if item in found or item not in stage_map:
            continue
        found.add(item)
        pending.extend(stage_map[item].get("depends_on", []))
    return found


def main() -> int:
    roles = load(BUNDLE / "roles.json")
    squad = load(BUNDLE / "squad.json")
    workflow = load(BUNDLE / "workflow.json")
    task_bundle = load(ROOT / "examples" / "technical-design-review.json")
    checks = [
        (roles, SCHEMAS / "role-catalog-v1.schema.json", BUNDLE / "roles.json"),
        (squad, SCHEMAS / "squad-v1.schema.json", BUNDLE / "squad.json"),
        (workflow, SCHEMAS / "workflow-v1.schema.json", BUNDLE / "workflow.json"),
        (task_bundle["task"], SCHEMAS / "core-v1.schema.json", ROOT / "examples" / "technical-design-review.json"),
    ]
    errors: list[str] = []
    role_schema = load(SCHEMAS / "role-v1.schema.json")
    for index, role in enumerate(roles):
        errors.extend(\n            f"SCHEMA roles.json[{index}] {list(error.absolute_path)}: {error.message}"\n            for error in Draft202012Validator(role_schema, format_checker=FormatChecker()).iter_errors(role)\n        )
    # Core Task is a $defs fragment, not a standalone schema.
    core = load(SCHEMAS / "core-v1.schema.json")
    checks[-1] = (task_bundle["task"], {"$schema": core["$schema"], "$ref": "#/$defs/Task", "$defs": core["$defs"]}, ROOT / "examples" / "technical-design-review.json")
    for instance, schema, path in checks:
        if isinstance(schema, Path):
            errors.extend(schema_errors(instance, schema, path))
        else:
            errors.extend(
                f"SCHEMA {path.relative_to(ROOT)} {list(error.absolute_path)}: {error.message}"
                for error in Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(instance)
            )
    errors.extend(semantic_errors(roles, squad, workflow, task_bundle))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("BT configuration validation passed: role catalogue, squad, workflow, task bundle and semantic rules.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
