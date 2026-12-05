#!/usr/bin/env python3
"""Check BT's selected dependency lock against installed package metadata."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import re
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PROFILES = {"py313-linux-x86_64": (3, 13), "py314-linux-x86_64": (3, 14)}
MODES = {"runtime", "dev"}
BOOTSTRAP_TOOLS = {"pip", "setuptools", "wheel"}
HEX_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
WHEEL_FILENAME = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)-([^-]+)-[^-]+-[^-]+-.+\.whl\Z")


def normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _lock_entries(path: Path, errors: list[str]) -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    current: dict[str, Any] | None = None
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        errors.append(f"Cannot read lock {path.name}: {exc}")
        return entries

    for line_number, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", line)
        if match:
            name, version = match.groups()
            normalized = normalize_name(name)
            if normalized in entries:
                errors.append(f"{path.name}:{line_number}: duplicate lock package {name}")
                current = entries[normalized]
            else:
                current = {"name": normalized, "version": version, "hashes": set()}
                entries[normalized] = current
            for digest in re.findall(r"--hash=sha256:([0-9a-fA-F]+)", line):
                current["hashes"].add(digest.lower())
            continue
        if current is None or not line.startswith("--hash=sha256:"):
            errors.append(f"{path.name}:{line_number}: unsupported lock entry")
            continue
        digests = re.findall(r"--hash=sha256:([0-9a-fA-F]+)", line)
        if not digests:
            errors.append(f"{path.name}:{line_number}: invalid SHA-256 lock entry")
        current["hashes"].update(digest.lower() for digest in digests)

    for name, entry in entries.items():
        if not entry["hashes"]:
            errors.append(f"{path.name}: package {name} has no SHA-256 hashes")
    return entries


def _validate_inventory(
    root: Path,
    profile: str,
    errors: list[str],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    inventory_path = root / "locks" / "dependency-inventory.json"
    try:
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"Cannot read dependency inventory: {exc}")
        return {}, {}

    if not isinstance(inventory, dict) or type(inventory.get("schema_version")) is not int:
        errors.append("Inventory schema_version must be an integer")
    elif inventory["schema_version"] != 1:
        errors.append(f"Unsupported inventory schema_version: {inventory['schema_version']}")

    profiles = inventory.get("profiles") if isinstance(inventory, dict) else None
    if not isinstance(profiles, dict) or set(profiles) != set(PROFILES):
        errors.append(f"Inventory profiles must be exactly {', '.join(sorted(PROFILES))}")
        return {}, {}
    profile_records: dict[str, dict[str, dict[str, Any]]] = {}
    required = {
        "name",
        "version",
        "modes",
        "wheel_filename",
        "wheel_sha256",
        "source",
        "license_expression",
        "notices",
        "license_evidence_status",
    }
    for profile_name in sorted(PROFILES):
        records = profiles[profile_name]
        by_name: dict[str, dict[str, Any]] = {}
        profile_records[profile_name] = by_name
        if not isinstance(records, list):
            errors.append(f"Inventory profile {profile_name} must contain a list")
            continue
        for index, record in enumerate(records):
            label = f"{profile_name}[{index}]"
            if not isinstance(record, dict):
                errors.append(f"Inventory {label} must be an object")
                continue
            missing = required - set(record)
            if missing:
                errors.append(f"Inventory {label} missing required fields: {', '.join(sorted(missing))}")
                continue
            name = record["name"]
            version = record["version"]
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
                errors.append(f"Inventory {label} has an invalid distribution name")
                continue
            normalized = normalize_name(name)
            if normalized in by_name:
                errors.append(f"Inventory {label} duplicates distribution {name}")
                continue
            if not isinstance(version, str) or not version or any(char.isspace() for char in version):
                errors.append(f"Inventory {label} has an invalid version")
                continue
            modes = record["modes"]
            if not isinstance(modes, list) or not modes or any(
                not isinstance(item, str) or item not in MODES for item in modes
            ):
                errors.append(f"Inventory {label} modes must be a nonempty unique subset of runtime, dev")
            else:
                if len(set(modes)) != len(modes):
                    errors.append(f"Inventory {label} modes must be a nonempty unique subset of runtime, dev")
                elif "runtime" in modes and "dev" not in modes:
                    errors.append(f"Inventory {label} runtime membership must also include dev")

            filename = record["wheel_filename"]
            safe_filename = (
                isinstance(filename, str)
                and Path(filename).name == filename
                and "/" not in filename
                and "\\" not in filename
            )
            wheel_match = WHEEL_FILENAME.fullmatch(filename) if safe_filename else None
            if (
                wheel_match is None
                or normalize_name(wheel_match.group(1)) != normalized
                or wheel_match.group(2) != version
            ):
                errors.append(f"Inventory {label} wheel filename does not match {name}=={version}")

            digest = record["wheel_sha256"]
            if not isinstance(digest, str) or HEX_SHA256.fullmatch(digest) is None:
                errors.append(f"Inventory {label} wheel_sha256 must be lowercase SHA-256")
            source = record["source"]
            if not isinstance(source, str) or not source.startswith("https://"):
                errors.append(f"Inventory {label} source must be an HTTPS artifact URL")

            expression = record["license_expression"]
            if expression is not None and (not isinstance(expression, str) or not expression.strip()):
                errors.append(f"Inventory {label} license_expression must be a string or null")
            notices = record["notices"]
            if not isinstance(notices, list):
                errors.append(f"Inventory {label} notices must be a list")
                notices = []
            else:
                for notice in notices:
                    if not isinstance(notice, dict) or set(notice) != {"filename", "sha256"}:
                        errors.append(f"Inventory {label} notice requires filename and sha256")
                        continue
                    notice_name = notice["filename"]
                    if (
                        not isinstance(notice_name, str)
                        or not notice_name
                        or notice_name.startswith(("/", "\\"))
                        or "\\" in notice_name
                        or ".." in Path(notice_name).parts
                    ):
                        errors.append(f"Inventory {label} notice filename must be archive-relative")
                    if not isinstance(notice["sha256"], str) or HEX_SHA256.fullmatch(notice["sha256"]) is None:
                        errors.append(f"Inventory {label} notice sha256 must be lowercase SHA-256")

            status = record["license_evidence_status"]
            if not isinstance(status, str) or status not in {"recorded", "unknown"}:
                errors.append(f"Inventory {label} license_evidence_status must be recorded or unknown")
            elif status == "unknown" and (expression is not None or notices):
                errors.append(f"Inventory {label} unknown license evidence must have null expression and no notices")
            elif status == "recorded" and expression is None and not notices:
                errors.append(f"Inventory {label} recorded license evidence requires an expression or notice")

            by_name[normalized] = record

    return profile_records.get(profile, {}), profiles


def _actual_installed() -> dict[str, str]:
    installed: dict[str, str] = {}
    for distribution in importlib.metadata.distributions():
        name = distribution.metadata.get("Name")
        if name:
            installed[normalize_name(name)] = distribution.version
    return installed


def _check_wheel_if_present(root: Path, record: dict[str, Any], label: str, errors: list[str]) -> None:
    wheelhouse = root / ".supply-chain-scratch" / "wheels"
    path = wheelhouse / record["wheel_filename"]
    if not path.is_file():
        return
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != record["wheel_sha256"]:
        errors.append(f"{label}: wheelhouse digest does not match inventory")
        return
    import zipfile

    try:
        with zipfile.ZipFile(path) as archive:
            metadata_files = [
                member for member in archive.namelist()
                if member.endswith(".dist-info/METADATA") and "/" not in member.rstrip("/").split(".dist-info/")[0]
            ]
            if len(metadata_files) != 1:
                errors.append(f"{label}: wheel must contain exactly one dist-info/METADATA")
                return
            from email.parser import Parser

            metadata = Parser().parsestr(archive.read(metadata_files[0]).decode("utf-8"))
    except (OSError, UnicodeDecodeError, zipfile.BadZipFile) as exc:
        errors.append(f"{label}: cannot inspect wheel metadata: {exc}")
        return
    if normalize_name(metadata.get("Name", "")) != normalize_name(record["name"]):
        errors.append(f"{label}: wheel metadata name does not match inventory")
    if metadata.get("Version") != record["version"]:
        errors.append(f"{label}: wheel metadata version does not match inventory")


def validate_project(
    root: Path,
    profile: str,
    mode: str,
    *,
    installed_distributions: dict[str, str] | None = None,
    python_version: tuple[int, int] | None = None,
    platform: str | None = None,
) -> list[str]:
    errors: list[str] = []
    if profile not in PROFILES:
        return [f"Unsupported profile: {profile}"]
    if mode not in MODES:
        return [f"Unsupported mode: {mode}"]

    version = python_version or sys.version_info[:2]
    platform_name = platform or (
        f"{sys.platform}-{platform_module_machine()}"
    )
    expected_version = PROFILES[profile]
    if version != expected_version:
        errors.append(
            f"Profile {profile} requires Python {expected_version[0]}.{expected_version[1]}, "
            f"running {version[0]}.{version[1]}"
        )
    if platform_name != "linux-x86_64":
        errors.append(f"Unsupported platform for {profile}: {platform_name}")
    expected_profile = f"py{version[0]}{version[1]}-{platform_name}"
    if expected_profile != profile:
        errors.append(f"Running interpreter/platform does not match selected profile {profile}")
    if errors:
        return errors

    inventory, _ = _validate_inventory(root, profile, errors)
    locks = {
        candidate_mode: _lock_entries(
            root / "locks" / f"{candidate_mode}-{profile}.txt",
            errors,
        )
        for candidate_mode in sorted(MODES)
    }
    locked = locks[mode]
    if not set(locks["runtime"]).issubset(locks["dev"]):
        errors.append("dev lock must include the complete runtime lock closure")

    for member_mode, member_lock in locks.items():
        member_inventory = {
            name: record
            for name, record in inventory.items()
            if isinstance(record.get("modes"), list) and member_mode in record["modes"]
        }
        if set(member_lock) != set(member_inventory):
            for name in sorted(set(member_lock) - set(member_inventory)):
                errors.append(f"{member_mode} lock package {name} is missing from inventory")
            for name in sorted(set(member_inventory) - set(member_lock)):
                errors.append(f"{member_mode} inventory package {name} is missing from lock")
        for name, record in member_inventory.items():
            lock_record = member_lock.get(name)
            if lock_record is None:
                continue
            if record.get("version") != lock_record["version"]:
                errors.append(f"{member_mode} lock and inventory versions differ for {name}")
            digest = record.get("wheel_sha256")
            if isinstance(digest, str) and digest not in lock_record["hashes"]:
                errors.append(f"{member_mode} lock does not permit inventory wheel digest for {name}")
            filename = record.get("wheel_filename")
            if (
                member_mode == mode
                and isinstance(filename, str)
                and Path(filename).name == filename
                and "/" not in filename
                and "\\" not in filename
                and isinstance(digest, str)
                and HEX_SHA256.fullmatch(digest) is not None
            ):
                _check_wheel_if_present(root, record, f"{member_mode} {name}", errors)

    installed = installed_distributions if installed_distributions is not None else _actual_installed()
    actual = {
        normalize_name(name): version
        for name, version in installed.items()
        if normalize_name(name) not in BOOTSTRAP_TOOLS or normalize_name(name) in locked
    }
    for name in sorted(set(locked) - set(actual)):
        errors.append(f"Locked package is not installed: {name}")
    for name in sorted(set(actual) - set(locked)):
        errors.append(f"Installed package is not in the {mode} lock/inventory: {name}")
    for name in sorted(set(locked) & set(actual)):
        if locked[name]["version"] != actual[name]:
            errors.append(
                f"Installed version for {name} is {actual[name]}, expected {locked[name]['version']}"
            )
    return errors


def platform_module_machine() -> str:
    machine = platform.machine().lower()
    return "x86_64" if machine in {"x86_64", "amd64"} else machine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, choices=sorted(PROFILES))
    parser.add_argument("--mode", required=True, choices=sorted(MODES))
    args = parser.parse_args(argv)
    errors = validate_project(ROOT, args.profile, args.mode)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"BT {args.profile} {args.mode} dependency validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
