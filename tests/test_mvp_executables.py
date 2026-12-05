import hashlib
import importlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRATCH_DIR = Path(__file__).resolve().parents[1] / ".supply-chain-scratch" / "task2-tests"


class NativeExecutableApprovalTests(unittest.TestCase):
    def setUp(self):
        SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
        self.temp_dir = tempfile.TemporaryDirectory(dir=SCRATCH_DIR)
        self.root = Path(self.temp_dir.name)
        self.manifest_path = self.root / "native-executables.json"
        self.executable = self.root / "approved-tool"
        self.executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.executable.chmod(0o755)
        self.environment = patch.dict(os.environ, {}, clear=False)
        self.environment.start()
        os.environ.pop("BT_NATIVE_EXECUTABLES", None)

    def tearDown(self):
        self.environment.stop()
        self.temp_dir.cleanup()

    def approved_entry(self, path=None, **changes):
        executable = self.executable if path is None else Path(path)
        entry = {
            "path": str(executable),
            "sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
            "version": "test-version",
            "source": "synthetic test artifact",
            "license_review": "approved",
            "approved": True,
        }
        entry.update(changes)
        return entry

    def write_manifest(self, executables):
        self.manifest_path.write_text(
            json.dumps({"schema_version": 1, "executables": executables}),
            encoding="utf-8",
        )
        os.environ["BT_NATIVE_EXECUTABLES"] = str(self.manifest_path)

    def resolver(self):
        try:
            return importlib.import_module("bt_mvp.executables")
        except ImportError as exc:
            self.fail(f"native executable approval resolver is missing: {exc}")

    def assert_approved_path(self, name, expected):
        resolver = self.resolver()
        try:
            actual = resolver.verified_executable(name)
        except resolver.NativeExecutableError as exc:
            self.fail(f"Approved path was unexpectedly refused: {exc}")
        self.assertEqual(expected, actual)

    def test_missing_manifest_refuses_native_executable(self):
        resolver = self.resolver()

        with self.assertRaises(resolver.NativeExecutableError) as raised:
            resolver.verified_executable("copilot")

        self.assertIn("BT_NATIVE_EXECUTABLES", str(raised.exception))
        self.assertNotIn(str(self.root), str(raised.exception))

    def test_malformed_manifest_is_refused_without_echoing_manifest(self):
        resolver = self.resolver()
        self.manifest_path.write_text('{"private": "manifest contents"', encoding="utf-8")
        os.environ["BT_NATIVE_EXECUTABLES"] = str(self.manifest_path)

        with self.assertRaises(resolver.NativeExecutableError) as raised:
            resolver.verified_executable("copilot")

        self.assertNotIn("private", str(raised.exception))
        self.assertNotIn(str(self.root), str(raised.exception))

    def test_missing_approval_and_unexpected_fields_are_refused(self):
        resolver = self.resolver()
        valid = self.approved_entry()
        missing_approval = {key: value for key, value in valid.items() if key != "approved"}
        invalid_digest = self.approved_entry(sha256="A" * 64)
        unreviewed_license = self.approved_entry(license_review="pending")
        for entry in (missing_approval, invalid_digest, unreviewed_license,
                      self.approved_entry(unexpected="no")):
            with self.subTest(entry_keys=sorted(entry)):
                self.write_manifest({"copilot": entry})
                with self.assertRaises(resolver.NativeExecutableError):
                    resolver.verified_executable("copilot")

    def test_relative_and_missing_executable_paths_are_refused(self):
        resolver = self.resolver()
        for path in ("relative/tool", self.root / "missing"):
            with self.subTest(path=str(path)):
                entry = self.approved_entry()
                entry["path"] = str(path)
                self.write_manifest({"copilot": entry})
                with self.assertRaises(resolver.NativeExecutableError):
                    resolver.verified_executable("copilot")

    def test_non_executable_file_is_refused(self):
        resolver = self.resolver()
        self.executable.chmod(0o644)
        self.write_manifest({"copilot": self.approved_entry()})
        with self.assertRaises(resolver.NativeExecutableError):
            resolver.verified_executable("copilot")

    def test_approved_path_allows_in_place_upgrade_without_reapproval(self):
        entry = self.approved_entry()
        self.write_manifest({"copilot": entry, "twg": entry})
        self.executable.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")

        for name in ("copilot", "twg"):
            with self.subTest(name=name):
                self.assert_approved_path(name, str(self.executable))

    def test_approved_path_does_not_require_version_or_digest_metadata(self):
        entry = self.approved_entry()
        del entry["version"]
        del entry["sha256"]
        self.write_manifest({"copilot": entry, "twg": entry})

        for name in ("copilot", "twg"):
            with self.subTest(name=name):
                self.assert_approved_path(name, str(self.executable))

    def test_approved_symlink_path_allows_upgrade_target(self):
        link = self.root / "current-tool"
        link.symlink_to(self.executable)
        self.write_manifest({"copilot": self.approved_entry(path=link)})
        replacement = self.root / "next-tool"
        replacement.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
        replacement.chmod(0o755)
        link.unlink()
        link.symlink_to(replacement)

        self.assert_approved_path("copilot", str(replacement))

    def test_configured_absolute_path_wins_over_path_shadow(self):
        resolver = self.resolver()
        shadow_directory = self.root / "shadow"
        shadow_directory.mkdir()
        shadow = shadow_directory / "copilot"
        shadow.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        shadow.chmod(0o755)
        self.write_manifest({"copilot": self.approved_entry()})
        with patch.dict(os.environ, {"PATH": str(shadow_directory)}):
            self.assertEqual(str(self.executable), resolver.verified_executable("copilot"))

    def test_valid_synthetic_executable_is_approved(self):
        resolver = self.resolver()
        self.write_manifest({"copilot": self.approved_entry()})

        self.assertEqual(str(self.executable), resolver.verified_executable("copilot"))

    def test_manifest_example_is_a_valid_empty_approval_map(self):
        resolver = self.resolver()
        example = Path(__file__).resolve().parents[1] / "examples" / "native-executables.json"
        self.assertTrue(example.is_file(), "native executable example is missing")
        os.environ["BT_NATIVE_EXECUTABLES"] = str(example)

        with self.assertRaisesRegex(resolver.NativeExecutableError, "No approved 'twg' executable"):
            resolver.verified_executable("twg")


if __name__ == "__main__":
    unittest.main()
