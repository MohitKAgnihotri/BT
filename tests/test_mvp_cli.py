from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from bt_mvp.confluence import ConfluencePage, ConfluenceReadError
from bt_mvp.copilot import CopilotError, CopilotReply
from bt_mvp.workflow import ReviewResult, RoleResult


ROLE_IDS = (
    "coordinator-planner",
    "architecture-specialist",
    "implementation-specialist",
    "risk-reviewer",
    "independent-critic",
)


class FakeStdin:
    def __init__(self, interactive):
        self.interactive = interactive

    def isatty(self):
        return self.interactive


class FakeCopilot:
    def __init__(self, events, error=None):
        self.events = events
        self.error = error

    async def __aenter__(self):
        self.events.append("copilot")
        if self.error is not None:
            raise self.error
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False


def make_page(body="# Design\n\nSecret page content."):
    return ConfluencePage(
        source_url="https://example.atlassian.net/wiki/spaces/ENG/pages/123/Design",
        page_id="123",
        title="Design",
        content_type="page",
        version="7",
        body_markdown=body,
        lossy_conversion=False,
        retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def make_review(page):
    roles = [
        RoleResult(role_id, "1.0", CopilotReply(f"output from {role_id}", "end_turn"))
        for role_id in ROLE_IDS
    ]
    synthesis = RoleResult("synthesizer", "1.0", CopilotReply("synthesis output", "end_turn"))
    return ReviewResult(page, roles, synthesis)


class ReviewCliTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.output_path = Path(self.temporary_directory.name) / "report.md"

    def tearDown(self):
        self.temporary_directory.cleanup()

    def run_cli(
        self,
        page,
        *,
        response="y",
        interactive=True,
        fetch_error=None,
        review_error=None,
        copilot_error=None,
    ):
        from bt_mvp.__main__ import main

        events = []
        stdout = io.StringIO()

        def fetch(_url):
            events.append("fetch")
            if fetch_error is not None:
                raise fetch_error
            return page

        async def review(_page, _copilot):
            events.append("review")
            if review_error is not None:
                raise review_error
            return make_review(_page)

        with (
            patch("bt_mvp.__main__.fetch_page", side_effect=fetch),
            patch("bt_mvp.__main__.CopilotAcpClient", side_effect=lambda: FakeCopilot(events, copilot_error)),
            patch("bt_mvp.__main__.run_review", new=AsyncMock(side_effect=review)),
            patch("builtins.input", side_effect=lambda _prompt: (events.append("confirm"), response)[1]) as input_mock,
            patch("sys.stdin", FakeStdin(interactive)),
            redirect_stdout(stdout),
        ):
            status = main(["https://example.atlassian.net/wiki/spaces/ENG/pages/123/Design", "--output", str(self.output_path)])
        return status, events, stdout.getvalue(), input_mock

    def test_requires_confirmation_before_copilot(self):
        status, events, stdout, _ = self.run_cli(make_page())

        self.assertEqual(0, status)
        self.assertEqual(["fetch", "confirm", "copilot", "review"], events)
        self.assertTrue(self.output_path.exists())
        self.assertNotIn("Secret page content.", stdout)
        self.assertIn("will be sent to Copilot", stdout)

    def test_refusal_or_non_tty_starts_no_copilot_session(self):
        for response, interactive in (("n", True), ("y", False)):
            with self.subTest(response=response, interactive=interactive):
                self.output_path.unlink(missing_ok=True)
                status, events, _, input_mock = self.run_cli(
                    make_page(), response=response, interactive=interactive
                )
                self.assertNotEqual(0, status)
                self.assertNotIn("copilot", events)
                if interactive:
                    input_mock.assert_called_once()
                else:
                    input_mock.assert_not_called()
                self.assertFalse(self.output_path.exists())

    def test_accepts_40000_and_rejects_40001_characters_before_copilot(self):
        accepted = make_page("x" * 40000)
        status, events, _, _ = self.run_cli(accepted)
        self.assertEqual(0, status)
        self.assertIn("copilot", events)

        self.output_path.unlink()
        rejected = make_page("x" * 40001)
        status, events, _, _ = self.run_cli(rejected)
        self.assertNotEqual(0, status)
        self.assertNotIn("copilot", events)
        self.assertFalse(self.output_path.exists())

    def test_existing_output_is_not_overwritten(self):
        self.output_path.write_text("existing report", encoding="utf-8")

        status, events, _, _ = self.run_cli(make_page())

        self.assertNotEqual(0, status)
        self.assertNotIn("copilot", events)
        self.assertEqual("existing report", self.output_path.read_text(encoding="utf-8"))

    def test_role_failure_does_not_write_success_report(self):
        status, _, stdout, _ = self.run_cli(
            make_page(), review_error=CopilotError("Copilot role risk-reviewer timed out")
        )

        self.assertNotEqual(0, status)
        self.assertFalse(self.output_path.exists())
        self.assertIn("risk-reviewer timed out", stdout)

    def test_confluence_read_errors_are_reported_without_starting_copilot(self):
        status, events, stdout, _ = self.run_cli(
            make_page(),
            fetch_error=ConfluenceReadError("Confluence page Markdown conversion was lossy"),
        )

        self.assertNotEqual(0, status)
        self.assertIn("Markdown conversion was lossy", stdout)
        self.assertNotIn("copilot", events)

    def test_copilot_auth_failure_does_not_create_report(self):
        status, events, stdout, _ = self.run_cli(
            make_page(),
            copilot_error=CopilotError(
                "Copilot CLI initialization failed; verify installation and authentication"
            ),
        )

        self.assertNotEqual(0, status)
        self.assertIn("copilot", events)
        self.assertNotIn("review", events)
        self.assertFalse(self.output_path.exists())
        self.assertIn("verify installation and authentication", stdout)

    def test_unexpected_review_error_is_reported_without_traceback(self):
        status, _, stdout, _ = self.run_cli(
            make_page(), review_error=RuntimeError("unexpected internal detail")
        )

        self.assertNotEqual(0, status)
        self.assertIn("unexpectedly", stdout)
        self.assertNotIn("unexpected internal detail", stdout)
        self.assertFalse(self.output_path.exists())


if __name__ == "__main__":
    unittest.main()
