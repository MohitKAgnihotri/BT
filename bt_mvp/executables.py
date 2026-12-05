"""Approval and byte-identity checks for explicitly configured native tools."""

import hashlib
import json
import os
from pathlib import Path
import stat

from jsonschema import Draft202012Validator


_MANIFEST_ENVIRONMENT_VARIABLE = "BT_NATIVE_EXECUTABLES"
_SUPPORTED_EXECUTABLES = frozenset({"copilot", "twg"})
_SCHEMA_PATH = (
    Path(__file__).resolve().parents[1]
    / "schemas"
    / "native-executables-v1.schema.json"
)


class NativeExecutableError(ValueError):
    """Raised when a native executable does not have a valid local approval."""


def _refuse(reason: str, cause: BaseException | None = None) -> NativeExecutableError:
    error = NativeExecutableError(reason)
    if cause is not None:
        error.__cause__ = cause
    return error


def verified_executable(name: str) -> str:
    """Return the approved absolute path for a native executable or refuse."""
    if name not in _SUPPORTED_EXECUTABLES:
        raise _refuse("Unsupported native executable; approve only 'copilot' or 'twg'.")

    manifest_path_value = os.environ.get(_MANIFEST_ENVIRONMENT_VARIABLE)
    if not manifest_path_value:
        raise _refuse(
            "Native executable approval is missing; set BT_NATIVE_EXECUTABLES "
            "to an operator-reviewed local manifest."
        )

    try:
        with Path(manifest_path_value).open(encoding="utf-8") as manifest_file:
            manifest = json.load(manifest_file)
        with _SCHEMA_PATH.open(encoding="utf-8") as schema_file:
            schema = json.load(schema_file)
        Draft202012Validator.check_schema(schema)
        errors = list(Draft202012Validator(schema).iter_errors(manifest))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise _refuse(
            "Native executable approval manifest is unavailable or malformed; "
            "provide a valid v1 manifest at BT_NATIVE_EXECUTABLES.",
            exc,
        )
    except Exception as exc:
        raise _refuse(
            "Native executable approval manifest could not be validated; "
            "check the installed schema tooling and manifest.",
            exc,
        )

    if errors:
        raise _refuse(
            "Native executable approval manifest is invalid; check the v1 schema "
            "and add an approved entry for the requested executable."
        )

    entry = manifest["executables"].get(name)
    if entry is None:
        raise _refuse(
            f"No approved '{name}' executable is configured; add an explicitly "
            "approved entry to BT_NATIVE_EXECUTABLES."
        )

    configured_path = Path(entry["path"])
    if not configured_path.is_absolute():
        raise _refuse(
            f"The approved '{name}' executable path must be absolute; correct "
            "the path in BT_NATIVE_EXECUTABLES."
        )

    try:
        executable_path = configured_path.resolve(strict=True)
        file_stat = executable_path.stat()
        if not stat.S_ISREG(file_stat.st_mode) or not os.access(executable_path, os.X_OK):
            raise _refuse(
                f"The approved '{name}' path must resolve to an executable regular file."
            )
        digest = hashlib.sha256(executable_path.read_bytes()).hexdigest()
    except NativeExecutableError:
        raise
    except OSError as exc:
        raise _refuse(
            f"The approved '{name}' executable is missing or unreadable; "
            "check its configured absolute path.",
            exc,
        )

    if digest != entry["sha256"]:
        raise _refuse(
            f"The approved '{name}' executable digest does not match; review the "
            "artifact and update the approval record only after verification."
        )
    return str(executable_path)
