from __future__ import annotations

import importlib.metadata
import importlib.util
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate_dependencies.py"
SPEC = importlib.util.spec_from_file_location("validate_dependencies", VALIDATOR)
VALIDATOR_MODULE = None
if VALIDATOR.exists() and SPEC is not None and SPEC.loader is not None:
    VALIDATOR_MODULE = importlib.util.module_from_spec(SPEC)
    sys.modules[SPEC.name] = VALIDATOR_MODULE
    SPEC.loader.exec_module(VALIDATOR_MODULE)


def artifact_record(
    name: str,
    version: str,
    modes: list[str],
    *,
    digest: str = "a" * 64,
    license_expression: str | None = "MIT",
    notices: list[dict[str, str]] | None = None,
) -> dict:
    return {
        "name": name,
        "version": version,
        "modes": modes,
        "wheel_filename": f"{name.replace('-', '_')}-{version}-py3-none-any.whl",
        "wheel_sha256": digest,
        "source": f"https://files.pythonhosted.org/packages/{name}-{version}.whl",
        "license_expression": license_expression,
        "notices": notices or [],
        "license_evidence_status": "recorded",
    }


class DependencyValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / ".supply-chain-scratch")
        self.root = Path(self.temp.name)
        (self.root / "locks").mkdir()
        self.profile = "py314-linux-x86_64"
        self.runtime = artifact_record(
            "pydantic",
            importlib.metadata.version("pydantic"),
            ["runtime", "dev"],
        )
        self.dev = artifact_record(
            "playwright",
            importlib.metadata.version("playwright"),
            ["dev"],
            digest="b" * 64,
            license_expression="Apache-2.0",
        )
        self.inventory = {
            "schema_version": 1,
            "profiles": {
                self.profile: [self.runtime, self.dev],
                "py313-linux-x86_64": [],
            },
        }
        self.write_lock("runtime", [self.runtime])
        self.write_lock("dev", [self.runtime, self.dev])
        self.write_inventory()
        self.installed = {
            "pydantic": self.runtime["version"],
            "playwright": self.dev["version"],
        }

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_lock(self, mode: str, records: list[dict]) -> None:
        lines = [
            f'{record["name"]}=={record["version"]} \\\n    --hash=sha256:{record["wheel_sha256"]}'
            for record in records
        ]
        (self.root / "locks" / f"{mode}-{self.profile}.txt").write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8",
        )

    def write_inventory(self) -> None:
        (self.root / "locks" / "dependency-inventory.json").write_text(
            json.dumps(self.inventory),
            encoding="utf-8",
        )

    def validate(self, mode: str = "runtime", *, installed: dict | None = None) -> list[str]:
        if VALIDATOR_MODULE is None:
            self.fail("dependency validator implementation is missing")
        return VALIDATOR_MODULE.validate_project(
            self.root,
            self.profile,
            mode,
            installed_distributions=self.installed if installed is None else installed,
            python_version=(3, 14),
            platform="linux-x86_64",
        )

    def test_runtime_accepts_only_runtime_closure(self) -> None:
        errors = self.validate("runtime", installed={"pydantic": self.runtime["version"]})
        self.assertEqual([], errors)

    def test_dev_mode_requires_dev_only_distribution(self) -> None:
        runtime_errors = self.validate(
            "runtime",
            installed={"pydantic": self.runtime["version"]},
        )
        dev_errors = self.validate(
            "dev",
            installed={"pydantic": self.runtime["version"]},
        )
        self.assertEqual([], runtime_errors)
        self.assertTrue(any("playwright" in error for error in dev_errors), dev_errors)

    def test_changed_lock_identity_is_rejected(self) -> None:
        lock_path = self.root / "locks" / f"runtime-{self.profile}.txt"
        lock_path.write_text(
            f'pydantic==0.0 \\\n    --hash=sha256:{"a" * 64}\n',
            encoding="utf-8",
        )
        errors = self.validate()
        self.assertTrue(any("pydantic" in error for error in errors), errors)

    def test_inventory_wheel_digest_must_be_permitted_by_lock(self) -> None:
        self.runtime["wheel_sha256"] = "c" * 64
        self.write_inventory()
        errors = self.validate()
        self.assertTrue(any("hash" in error.lower() or "digest" in error.lower() for error in errors), errors)

    def test_runtime_wheel_digest_must_be_permitted_by_both_member_locks(self) -> None:
        mismatched_dev = dict(self.runtime, wheel_sha256="d" * 64)
        self.write_lock("dev", [mismatched_dev, self.dev])
        errors = self.validate()
        self.assertTrue(any("dev lock does not permit" in error for error in errors), errors)

    def test_unlocked_and_uninventoried_installed_package_is_rejected(self) -> None:
        installed = {
            "pydantic": self.runtime["version"],
            "untracked-package": "9.1",
        }
        errors = self.validate(installed=installed)
        self.assertTrue(any("untracked-package" in error for error in errors), errors)

    def test_unsupported_python_and_platform_are_rejected(self) -> None:
        if VALIDATOR_MODULE is None:
            self.fail("dependency validator implementation is missing")
        python_errors = VALIDATOR_MODULE.validate_project(
            self.root,
            self.profile,
            "runtime",
            installed_distributions={"pydantic": self.runtime["version"]},
            python_version=(3, 12),
            platform="linux-x86_64",
        )
        platform_errors = VALIDATOR_MODULE.validate_project(
            self.root,
            self.profile,
            "runtime",
            installed_distributions={"pydantic": self.runtime["version"]},
            python_version=(3, 14),
            platform="linux-aarch64",
        )
        self.assertTrue(any("Python" in error for error in python_errors), python_errors)
        self.assertTrue(any("platform" in error.lower() for error in platform_errors), platform_errors)

    def test_missing_inventory_evidence_fields_are_rejected(self) -> None:
        for field in ("wheel_sha256", "source", "license_evidence_status"):
            with self.subTest(field=field):
                original = self.runtime.pop(field)
                self.write_inventory()
                errors = self.validate()
                self.assertTrue(any(field in error for error in errors), errors)
                self.runtime[field] = original

    def test_unsupported_inventory_schema_version_is_rejected(self) -> None:
        self.inventory["schema_version"] = 2
        self.write_inventory()
        errors = self.validate(installed={"pydantic": self.runtime["version"]})
        self.assertTrue(any("Unsupported inventory schema_version" in error for error in errors), errors)

    def test_duplicate_inventory_distribution_is_rejected(self) -> None:
        self.inventory["profiles"][self.profile].append(dict(self.runtime))
        self.write_inventory()
        errors = self.validate(installed={"pydantic": self.runtime["version"]})
        self.assertTrue(any("duplicates distribution pydantic" in error for error in errors), errors)

    def test_malformed_nonselected_profile_is_rejected(self) -> None:
        self.inventory["profiles"]["py313-linux-x86_64"] = {}
        self.write_inventory()
        errors = self.validate(installed={"pydantic": self.runtime["version"]})
        self.assertTrue(any("py313-linux-x86_64" in error and "list" in error for error in errors), errors)

    def test_invalid_license_evidence_type_is_rejected_without_crashing(self) -> None:
        self.runtime["license_evidence_status"] = []
        self.write_inventory()
        errors = self.validate(installed={"pydantic": self.runtime["version"]})
        self.assertTrue(any("license_evidence_status" in error for error in errors), errors)

    def test_wheel_embedded_identity_must_match_inventory(self) -> None:
        wheelhouse = self.root / ".supply-chain-scratch" / "wheels"
        wheelhouse.mkdir(parents=True)
        wheel_path = wheelhouse / self.runtime["wheel_filename"]
        with zipfile.ZipFile(wheel_path, "w") as archive:
            archive.writestr(
                f'pydantic-{self.runtime["version"]}.dist-info/METADATA',
                f'Metadata-Version: 2.1\nName: pydantic\nVersion: 0.0\n\n',
            )
        self.runtime["wheel_sha256"] = hashlib.sha256(wheel_path.read_bytes()).hexdigest()
        self.write_lock("runtime", [self.runtime])
        self.write_lock("dev", [self.runtime, self.dev])
        self.write_inventory()
        errors = self.validate(installed={"pydantic": self.runtime["version"]})
        self.assertTrue(any("wheel metadata version" in error for error in errors), errors)

    def test_unknown_license_evidence_is_explicit_and_valid(self) -> None:
        self.runtime["license_expression"] = None
        self.runtime["notices"] = []
        self.runtime["license_evidence_status"] = "unknown"
        self.write_inventory()
        errors = self.validate(installed={"pydantic": self.runtime["version"]})
        self.assertEqual([], errors)

    def test_cli_requires_profile_and_mode(self) -> None:
        self.assertTrue(VALIDATOR.exists(), "dependency validator implementation is missing")
        result = subprocess.run(
            [sys.executable, str(VALIDATOR)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(0, result.returncode)
        self.assertIn("required", result.stderr.lower())

    def test_cli_rejects_profile_mismatch(self) -> None:
        self.assertTrue(VALIDATOR.exists(), "dependency validator implementation is missing")
        current_minor = sys.version_info.minor
        requested = "py314-linux-x86_64" if current_minor == 13 else "py313-linux-x86_64"
        result = subprocess.run(
            [
                sys.executable,
                str(VALIDATOR),
                "--profile",
                requested,
                "--mode",
                "runtime",
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(0, result.returncode)
        self.assertIn("profile", result.stderr.lower())


if __name__ == "__main__":
    unittest.main()
