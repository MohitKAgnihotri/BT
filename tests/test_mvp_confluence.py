import copy
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tempfile
import unittest

from bt_mvp.confluence import ConfluenceReadError, fetch_page


ROOT = Path(__file__).resolve().parents[1]
PAGE_URL = "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design-review"


def load_page_fixture():
    with (ROOT / "tests" / "fixtures" / "confluence-page.json").open(encoding="utf-8") as fixture:
        return json.load(fixture)


class ConfluenceAdapterTests(unittest.TestCase):
    def test_fetch_page_uses_read_only_full_markdown_command(self):
        calls = []

        def runner(args, **kwargs):
            calls.append((args, kwargs))
            return subprocess.CompletedProcess(args, 0, json.dumps(load_page_fixture()), "")

        fetch_page(PAGE_URL, runner=runner)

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
        payload = load_page_fixture()
        payload["data"]["body"] = {"lossyConversion": False}

        with tempfile.TemporaryDirectory() as temp_dir:
            body_path = Path(temp_dir) / "page.md"
            body_path.write_text("# From output file\n", encoding="utf-8")
            payload["data"]["body"]["outputFile"] = str(body_path)

            def runner(args, **kwargs):
                return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

            page = fetch_page(PAGE_URL, runner=runner)

        self.assertEqual("# From output file\n", page.body_markdown)

    def test_fetch_page_rejects_non_https_or_sensitive_url_components(self):
        invalid_urls = (
            "http://example.atlassian.net/wiki/pages/12345",
            "https://user:secret@example.atlassian.net/wiki/pages/12345",
            PAGE_URL + "?token=private",
            PAGE_URL + "#section",
            "https:///wiki/pages/12345",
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

    def test_fetch_page_rejects_command_error_malformed_empty_or_lossy_result(self):
        cases = (
            ("command error", None, 1, "", "private page text"),
            ("malformed JSON", "{", 0, "", ""),
            ("empty body", {**load_page_fixture(), "data": {
                **load_page_fixture()["data"],
                "body": {"value": " \n", "lossyConversion": False},
            }}, 0, "", ""),
            ("lossy conversion", {**load_page_fixture(), "data": {
                **load_page_fixture()["data"],
                "body": {"value": "converted", "lossyConversion": True},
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


if __name__ == "__main__":
    unittest.main()
