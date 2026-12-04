#!/usr/bin/env python3
"""Validate exact-action approval records against tool requests."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "tool-request-v1.schema.json"


def load_schema() -> dict[str, Any]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


def _record_errors(record: dict[str, Any], schema: dict[str, Any], ref: str | None) -> list[str]:
    target_schema = schema
    if ref is not None:
        target_schema = {"$schema": schema["$schema"], "$defs": schema.get("$defs", {}), "$ref": ref}
    validator = Draft202012Validator(
        target_schema,
        format_checker=FormatChecker(),
    )
    return [f"{list(error.absolute_path)}: {error.message}" for error in validator.iter_errors(record)]


def _parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def validate_tool_approval(
    request: dict[str, Any],
    approval: dict[str, Any] | None,
    approval_required: bool,
    now: datetime,
) -> list[str]:
    """Validate an approval's exact request binding, expiry and single-use state."""
    if not approval_required:
        return []

    schema = load_schema()
    errors = _record_errors(request, schema, None)
    if errors:
        return [f"ToolRequest {error}" for error in errors]
    if approval is None or not request.get("approval_ref"):
        return ["required approval is missing"]

    errors = _record_errors(approval, schema, "#/$defs/ApprovalV1")
    if errors:
        return [f"ApprovalV1 {error}" for error in errors]
    if now.tzinfo is None or now.utcoffset() is None:
        return ["now must be timezone-aware"]

    if approval["id"] != request["approval_ref"]:
        errors.append("approval id does not match request approval_ref")
    for field in (
        "principal_ref",
        "capability",
        "tool_id",
        "action",
        "arguments_digest",
        "target",
        "scope",
        "policy_version",
    ):
        if approval[field] != request[field]:
            errors.append(f"approval {field} does not match request")

    if approval["status"] == "consumed":
        errors.append("approval has already been consumed and cannot be replayed")
    elif approval["status"] != "approved":
        errors.append(f"approval status is {approval['status']}, not approved")

    if _parse_timestamp(approval["expires_at"]) <= now:
        errors.append("approval has expired")
    return errors
