import copy
import hashlib
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from bt_mvp.confluence import ConfluenceReadError, fetch_page


ROOT = Path(__file__).resolve().parents[1]
PAGE_URL = "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design-review"


def load_page_fixture():
    with (ROOT / "tests" / "fixtures" / "confluence-page.json").open(encoding="utf-8") as fixture:
        return json.load(fixture)


class ConfluenceAdapterTests(unittest.TestCase):
    def test_rich_page_reads_one_published_html_snapshot(self):
        from bt_mvp.confluence import fetch_rich_page
        calls = []

        def runner(args, **kwargs):
            output = Path(args[args.index("--output-file") + 1])
            calls.append(output)
            self.assertEqual("html", args[args.index("--format") + 1])
            self.assertEqual("example.atlassian.net", args[args.index("--site") + 1])
            self.assertNotIn("--draft", args)
            self.assertEqual(120, kwargs["timeout"])
            output.write_bytes(b"<p>Exact\r\nbody</p>")
            payload = load_page_fixture()
            payload["data"]["body"] = {"format": "html", "outputFile": str(output)}
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

        page = fetch_rich_page(PAGE_URL, runner=runner)
        self.assertEqual("<p>Exact\r\nbody</p>", page.body_html)
        self.assertIsNone(page.lossy_conversion)
        self.assertEqual("7", page.version)
        self.assertEqual(1, len(calls))
        self.assertFalse(calls[0].exists())
        self.assertEqual(hashlib.sha256(page.body_html.encode()).hexdigest(), page.source_sha256)

    def test_rich_page_without_external_url_uses_matching_request_provenance(self):
        from bt_mvp.confluence import fetch_rich_page

        def runner(args, **kwargs):
            output = Path(args[args.index("--output-file") + 1])
            output.write_text("<p>Rich body</p>", encoding="utf-8")
            payload = load_page_fixture()
            del payload["data"]["externalUrl"]
            payload["request"] = {"urlOrId": PAGE_URL}
            payload["data"]["body"] = {"format": "html", "outputFile": str(output)}
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

        page = fetch_rich_page(PAGE_URL, runner=runner)
        self.assertEqual(PAGE_URL, page.source_url)
        self.assertEqual("12345", page.page_id)
        self.assertEqual("<p>Rich body</p>", page.body_html)

    def test_rich_page_missing_url_rejects_unbound_or_mismatched_identity(self):
        from bt_mvp.confluence import fetch_rich_page
        cases = [
            (None, "12345"),
            ({}, "12345"),
            ([], "12345"),
            ({"urlOrId": PAGE_URL.replace("example.", "other.")}, "12345"),
            ({"urlOrId": PAGE_URL.replace("12345", "99999")}, "12345"),
            ({"urlOrId": PAGE_URL}, "99999"),
        ]
        for request, page_id in cases:
            with self.subTest(request=request, page_id=page_id):
                def runner(args, **kwargs):
                    output = Path(args[args.index("--output-file") + 1])
                    output.write_text("<p>Rich body</p>", encoding="utf-8")
                    payload = load_page_fixture()
                    del payload["data"]["externalUrl"]
                    payload["request"] = request
                    payload["data"]["id"] = page_id
                    payload["data"]["body"] = {"format": "html", "outputFile": str(output)}
                    return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

                with self.assertRaises(ConfluenceReadError):
                    fetch_rich_page(PAGE_URL, runner=runner)

    def test_rich_page_rejects_identity_body_and_size_failures(self):
        from bt_mvp.confluence import fetch_rich_page
        changes = [
            lambda d: d.update(id="999"),
            lambda d: d.update(type="live_doc"),
            lambda d: d.update(externalUrl=PAGE_URL.replace("example.", "other.")),
            lambda d: d.update(externalUrl=""),
            lambda d: d.update(metadata={"version": {"number": 0}}),
            lambda d: d.update(metadata=[]),
            lambda d: d["body"].update(outputFile="/unrequested"),
            lambda d: d["body"].update(lossyConversion="false"),
            lambda d: d["body"].update(lostFeatures=[None]),
        ]
        for change in changes + [None]:
            paths = []

            def runner(args, **kwargs):
                output = Path(args[args.index("--output-file") + 1])
                paths.append(output)
                output.write_bytes(b"x" * (1_048_577 if change is None else 20))
                payload = load_page_fixture()
                payload["request"] = {"urlOrId": PAGE_URL}
                payload["data"]["body"] = {"format": "html", "outputFile": str(output)}
                change and change(payload["data"])
                return subprocess.CompletedProcess(args, 0, json.dumps(payload), "PRIVATE")

            with self.subTest(change=change), self.assertRaises(ConfluenceReadError) as raised:
                fetch_rich_page(PAGE_URL, runner=runner)
            self.assertNotIn("PRIVATE", str(raised.exception))
            self.assertFalse(paths[0].exists())

    def test_lossy_markdown_requires_opt_in_and_retains_reported_omissions(self):
        for flag, features in ((True, ["media", "macro:nested-table"]),
                               (False, ["media"]), (True, [])):
            with self.subTest(flag=flag, features=features):
                payload = load_page_fixture()
                payload["data"]["body"].update(lossyConversion=flag, lostFeatures=features)

                def runner(args, **kwargs):
                    return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

                with self.assertRaises(ConfluenceReadError):
                    fetch_page(PAGE_URL, runner=runner)
                try:
                    page = fetch_page(PAGE_URL, runner=runner, allow_lossy=True)
                except (ConfluenceReadError, TypeError) as error:
                    self.fail(f"Explicit limited import must preserve converted text: {error}")
                self.assertEqual("# Design review\n\nA sample page body.", page.body_markdown)
                self.assertTrue(page.lossy_conversion)
                self.assertEqual(tuple(features), page.lost_features)

    def test_lossy_opt_in_does_not_accept_malformed_feature_metadata(self):
        for features in ("media", [None], [""], [{"feature": "media"}]):
            with self.subTest(features=features):
                payload = load_page_fixture()
                payload["data"]["body"].update(lossyConversion=True, lostFeatures=features)

                def runner(args, **kwargs):
                    return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

                with self.assertRaises(ConfluenceReadError):
                    fetch_page(PAGE_URL, runner=runner, allow_lossy=True)

    def test_native_live_document_without_external_url_uses_explicit_site_and_echoed_request(self):
        payload = load_page_fixture()
        payload["data"]["type"] = "live_doc"
        del payload["data"]["externalUrl"]
        payload["request"] = {"urlOrId": PAGE_URL}

        def runner(args, **kwargs):
            self.assertIn("--site", args)
            self.assertEqual("example.atlassian.net", args[args.index("--site") + 1])
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

        page = fetch_page(PAGE_URL, runner=runner)
        self.assertEqual(PAGE_URL, page.source_url)
        self.assertEqual("live_doc", page.content_type)
        self.assertEqual("7", page.version)

    def test_absent_url_without_matching_request_provenance_is_rejected(self):
        for request in (None, {}, {"urlOrId": PAGE_URL.replace("12345", "99999")}):
            payload = load_page_fixture()
            payload["data"]["type"] = "live_doc"
            del payload["data"]["externalUrl"]
            payload["request"] = request

            def runner(args, **kwargs):
                return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

            with self.assertRaises(ConfluenceReadError):
                fetch_page(PAGE_URL, runner=runner)

    def test_fetch_page_uses_read_only_full_markdown_command(self):
        calls = []

        def runner(args, **kwargs):
            calls.append((args, kwargs))
            return subprocess.CompletedProcess(args, 0, json.dumps(load_page_fixture()), "")

        fetch_page(PAGE_URL, runner=runner)

        output_file = calls[0][0][calls[0][0].index("--output-file") + 1]
        self.assertEqual(
            [
                [
                    "twg",
                    "confluence",
                    "content",
                    "get",
                    PAGE_URL,
                    "--detail",
                    "full",
                    "--format",
                    "md",
                    "-o",
                    "json",
                    "--include-metadata",
                    "--body-only",
                    "--output-file",
                    output_file,
                    "--site",
                    "example.atlassian.net",
                ],
                {
                    "shell": False,
                    "capture_output": True,
                    "text": True,
                    "check": False,
                },
            ],
            list(calls[0]),
        )

    def test_fetch_page_extracts_inline_body_and_allowlisted_metadata(self):
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, json.dumps(load_page_fixture()), "")

        page = fetch_page(PAGE_URL, runner=runner)

        self.assertEqual("12345", page.page_id)
        self.assertEqual("Design review", page.title)
        self.assertEqual("page", page.content_type)
        self.assertEqual("7", page.version)
        self.assertEqual("# Design review\n\nA sample page body.", page.body_markdown)
        self.assertFalse(page.lossy_conversion)
        self.assertEqual(PAGE_URL, page.source_url)
        self.assertIsInstance(page.retrieved_at, datetime)
        self.assertEqual(timezone.utc, page.retrieved_at.tzinfo)
        self.assertNotIn("author", asdict(page))
        self.assertNotIn("analytics", asdict(page))

    def test_fetch_page_reads_emitted_body_file(self):
        output_files = []

        def runner(args, **kwargs):
            body_path = Path(args[args.index("--output-file") + 1])
            output_files.append(body_path)
            body_path.write_bytes("# From output file\r\n".encode("utf-8"))
            payload = load_page_fixture()
            payload["data"]["body"].pop("value")
            payload["data"]["body"]["outputFile"] = str(body_path)
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

        page = fetch_page(PAGE_URL, runner=runner)

        self.assertEqual("# From output file\r\n", page.body_markdown)
        self.assertEqual(1, len(output_files))
        self.assertFalse(output_files[0].exists())

    def test_fetch_page_does_not_read_an_unrequested_body_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            unrequested_path = Path(temp_dir) / "page.md"
            unrequested_path.write_text("# Unrequested content", encoding="utf-8")
            payload = load_page_fixture()
            payload["data"]["body"].pop("value")
            payload["data"]["body"]["outputFile"] = str(unrequested_path)

            def runner(args, **kwargs):
                return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

            with self.assertRaises(ConfluenceReadError):
                fetch_page(PAGE_URL, runner=runner)

            self.assertTrue(unrequested_path.exists())

    def test_fetch_page_reads_the_version_from_metadata(self):
        payload = load_page_fixture()
        del payload["data"]["version"]
        payload["data"]["metadata"]["version"] = {"number": 12}

        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

        page = fetch_page(PAGE_URL, runner=runner)

        self.assertEqual("12", page.version)

    def test_fetch_page_rejects_non_https_or_sensitive_url_components(self):
        invalid_urls = (
            "http://example.atlassian.net/wiki/pages/12345",
            "https://user:secret@example.atlassian.net/wiki/pages/12345",
            PAGE_URL + "?token=private",
            PAGE_URL + "#section",
            "https:///wiki/pages/12345",
            "https://example.atlassian.net/wiki/x/abc123",
            "https://example.atlassian.net/wiki/spaces/ENG/blog/12345/Design",
            "https://example.atlassian.net/wiki/pages/viewpage.action?pageId=12345",
            "not a URL",
        )

        for invalid_url in invalid_urls:
            with self.subTest(invalid_url=invalid_url):
                calls = []

                def runner(args, **kwargs):
                    calls.append(args)
                    return subprocess.CompletedProcess(args, 0, json.dumps(load_page_fixture()), "")

                with self.assertRaises(ConfluenceReadError):
                    fetch_page(invalid_url, runner=runner)
                self.assertEqual([], calls)

    def test_fetch_page_rejects_non_page_or_mismatched_response_identity(self):
        cases = (
            ("blog post", lambda data: data.update(type="blogpost")),
            ("mismatched id", lambda data: data.update(id="99999")),
            (
                "mismatched canonical URL",
                lambda data: data.update(
                    externalUrl="https://example.atlassian.net/wiki/spaces/ENG/pages/99999/Other"
                ),
            ),
            (
                "different canonical host",
                lambda data: data.update(
                    externalUrl="https://attacker.example/wiki/spaces/ENG/pages/12345/Design-review"
                ),
            ),
        )
        for name, change in cases:
            with self.subTest(name=name):
                payload = load_page_fixture()
                change(payload["data"])

                def runner(args, **kwargs):
                    return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

                with self.assertRaises(ConfluenceReadError):
                    fetch_page(PAGE_URL, runner=runner)

    def test_fetch_page_rejects_non_markdown_and_lost_features(self):
        cases = (
            ("wrong format", {"format": "html", "lossyConversion": False}),
            (
                "reported lost feature",
                {"format": "md", "lossyConversion": False, "lostFeatures": ["macro"]},
            ),
            ("missing conversion metadata", {"format": "md"}),
            ("invalid lost feature metadata", {
                "format": "md",
                "lossyConversion": False,
                "lostFeatures": "macro",
            }),
        )
        for name, body_metadata in cases:
            with self.subTest(name=name):
                payload = load_page_fixture()
                body = payload["data"]["body"]
                body.clear()
                body.update(body_metadata, value="# Body")

                def runner(args, **kwargs):
                    return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

                with self.assertRaises(ConfluenceReadError):
                    fetch_page(PAGE_URL, runner=runner)

    def test_fetch_page_wraps_invalid_utf8_in_body_file(self):
        output_files = []

        def runner(args, **kwargs):
            body_path = Path(args[args.index("--output-file") + 1])
            output_files.append(body_path)
            body_path.write_bytes(b"\xff")
            payload = load_page_fixture()
            payload["data"]["body"].pop("value")
            payload["data"]["body"]["outputFile"] = str(body_path)
            return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

        with self.assertRaises(ConfluenceReadError):
            fetch_page(PAGE_URL, runner=runner)

        self.assertEqual(1, len(output_files))
        self.assertFalse(output_files[0].exists())

    def test_fetch_page_rejects_command_error_malformed_empty_or_lossy_result(self):
        cases = (
            ("command error", None, 1, "", "private page text"),
            ("malformed JSON", "{", 0, "", ""),
            ("empty body", {**load_page_fixture(), "data": {
                **load_page_fixture()["data"],
                "body": {
                    "format": "md",
                    "value": " \n",
                    "lossyConversion": False,
                    "lostFeatures": [],
                },
            }}, 0, "", ""),
            ("lossy conversion", {**load_page_fixture(), "data": {
                **load_page_fixture()["data"],
                "body": {
                    "format": "md",
                    "value": "converted",
                    "lossyConversion": True,
                    "lostFeatures": [],
                },
            }}, 0, "", ""),
        )

        for name, payload, returncode, stderr, _ in cases:
            with self.subTest(name=name):
                stdout = payload if isinstance(payload, str) else json.dumps(payload)

                def runner(args, **kwargs):
                    return subprocess.CompletedProcess(args, returncode, stdout, stderr)

                with self.assertRaises(ConfluenceReadError) as raised:
                    fetch_page(PAGE_URL, runner=runner)
                self.assertNotIn("private page text", str(raised.exception))

    def test_fetch_page_rejects_non_allowlisted_host(self):
        with self.assertRaises(ConfluenceReadError):
            fetch_page("https://evil.example.com/wiki/spaces/ENG/pages/12345/x", runner=None)

    def test_fetch_page_rejects_host_suffix_lookalike(self):
        with self.assertRaises(ConfluenceReadError):
            fetch_page("https://atlassian.net.evil.com/wiki/spaces/ENG/pages/12345/x", runner=None)

    def test_real_page_reader_requires_approval_before_native_spawn(self):
        with tempfile.TemporaryDirectory() as directory:
            malformed_manifest = Path(directory) / "manifest.json"
            malformed_manifest.write_text('{"private": "manifest contents"', encoding="utf-8")
            for value in (None, str(malformed_manifest)):
                with self.subTest(manifest="absent" if value is None else "malformed"):
                    with patch.dict(os.environ, {}, clear=False):
                        if value is None:
                            os.environ.pop("BT_NATIVE_EXECUTABLES", None)
                        else:
                            os.environ["BT_NATIVE_EXECUTABLES"] = value
                        with patch(
                            "subprocess.Popen",
                            side_effect=OSError("test spawn should not be reached"),
                        ) as process:
                            with self.assertRaises(ConfluenceReadError) as raised:
                                fetch_page(PAGE_URL)

                    self.assertIn("BT_NATIVE_EXECUTABLES", str(raised.exception))
                    self.assertIsNotNone(raised.exception.__cause__)
                    self.assertNotIn("private", str(raised.exception))
                    process.assert_not_called()

    def test_self_hosted_host_allowed_via_environment(self):
        import os
        calls = []

        def runner(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps(load_page_fixture()), "")

        fixture = load_page_fixture()
        fixture["data"]["externalUrl"] = "https://conf.internal.example.com/wiki/spaces/ENG/pages/12345/Design-review"

        def internal_runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, json.dumps(fixture), "")

        original = os.environ.get("BT_CONFLUENCE_ALLOWED_HOSTS")
        os.environ["BT_CONFLUENCE_ALLOWED_HOSTS"] = "conf.internal.example.com"
        try:
            fetch_page("https://conf.internal.example.com/wiki/spaces/ENG/pages/12345/x",
                       runner=internal_runner)
            with self.assertRaises(ConfluenceReadError):
                fetch_page(PAGE_URL, runner=internal_runner)
        finally:
            if original is None:
                del os.environ["BT_CONFLUENCE_ALLOWED_HOSTS"]
            else:
                os.environ["BT_CONFLUENCE_ALLOWED_HOSTS"] = original

    def test_subdomain_of_self_hosted_host_is_rejected(self):
        import os

        original = os.environ.get("BT_CONFLUENCE_ALLOWED_HOSTS")
        os.environ["BT_CONFLUENCE_ALLOWED_HOSTS"] = "conf.internal.example.com"
        try:
            with self.assertRaises(ConfluenceReadError):
                fetch_page(
                    "https://evil.conf.internal.example.com/wiki/spaces/ENG/pages/12345/x",
                    runner=None,
                )
        finally:
            if original is None:
                del os.environ["BT_CONFLUENCE_ALLOWED_HOSTS"]
            else:
                os.environ["BT_CONFLUENCE_ALLOWED_HOSTS"] = original


if __name__ == "__main__":
    unittest.main()
