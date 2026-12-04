#!/usr/bin/env python3
"""Validate exact-action approval records against tool requests."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "tool-request-v1.schema.json"


_SCHEMA_CACHE: dict[str, Any] | None = None


def load_schema() -> dict[str, Any]:
    global _SCHEMA_CACHE
    if _SCHEMA_CACHE is None:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        _SCHEMA_CACHE = schema
    return _SCHEMA_CACHE


def _record_errors(record: dict[str, Any], schema: dict[str, Any], ref: str | None) -> list[str]:
    target_schema = schema
    if ref is not None:
        target_schema = {"$schema": schema["$schema"], "$defs": schema.get("$defs", {}), "$ref": ref}
    validator = Draft202012Validator(
        target_schema,
        format_checker=FormatChecker(),
    )
    return [f"{list(error.absolute_path)}: {error.message}" for error in validator.iter_errors(record)]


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
    return parsed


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

    if approval["approved_by"]["principal_ref"] == request["principal_ref"]:
        errors.append("approval cannot be granted by the requesting principal")

    issued_at = _parse_timestamp(approval["issued_at"])
    expires_at = _parse_timestamp(approval["expires_at"])
    if issued_at is None:
        errors.append("approval issued_at is invalid or not timezone-aware")
    elif issued_at > now:
        errors.append("approval issued_at is in the future")
    if expires_at is None:
        errors.append("approval expires_at is invalid or not timezone-aware")
    elif expires_at <= now:
        errors.append("approval has expired")
    return errors
