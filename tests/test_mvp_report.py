from datetime import datetime, timezone
import unittest

from bt_mvp.confluence import ConfluencePage
from bt_mvp.copilot import CopilotReply
from bt_mvp.report import render_report
from bt_mvp.workflow import ReviewResult, RoleResult


class ReviewReportTests(unittest.TestCase):
    def test_report_contains_source_and_all_role_outputs(self):
        page = ConfluencePage(
            source_url="https://example.atlassian.net/wiki/spaces/ENG/pages/123/Design",
            page_id="123",
            title="Technical design",
            content_type="page",
            version="7",
            body_markdown="# Source body must not be copied",
            lossy_conversion=False,
            retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        roles = [
            RoleResult(
                role_id,
                "1.0",
                CopilotReply(f"Finding from {role_id}", "end_turn"),
            )
            for role_id in (
                "coordinator-planner",
                "architecture-specialist",
                "implementation-specialist",
                "risk-reviewer",
                "independent-critic",
            )
        ]
        synthesis = RoleResult(
            "synthesizer", "1.0", CopilotReply("Options and trade-offs", "end_turn")
        )

        report = render_report(ReviewResult(page, roles, synthesis))

        for expected in (
            "Technical design",
            page.source_url,
            "123",
            "page",
            "7",
            "2026-01-01T00:00:00+00:00",
            *[role.role_id for role in roles],
            *[role.output.text for role in roles],
            "synthesizer",
            "Options and trade-offs",
            "No human decision was made",
            "model-provided and unverified",
        ):
            self.assertIn(expected, report)
        self.assertNotIn("Source body must not be copied", report)

    def test_model_output_is_rendered_as_inert_text(self):
        page = ConfluencePage(
            source_url="https://example.atlassian.net/wiki/spaces/ENG/pages/123/Design",
            page_id="123",
            title="Technical design",
            content_type="page",
            version="7",
            body_markdown="# Source",
            lossy_conversion=False,
            retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        malicious_output = (
            "![remote](https://evil.example/image.png)\n"
            "<script>fetch('https://evil.example')</script>\n"
            "```\n"
        )
        role = RoleResult("architecture-specialist", "1.0", CopilotReply(malicious_output, "end_turn"))
        synthesis = RoleResult("synthesizer", "1.0", CopilotReply("summary", "end_turn"))

        report = render_report(ReviewResult(page, [role], synthesis))

        self.assertIn(f"````\n{malicious_output.strip()}\n````", report)

    def test_report_includes_agent_identity_and_prompt_digests(self):
        from bt_mvp.copilot import CopilotReply

        page = ConfluencePage(
            source_url="https://example.atlassian.net/wiki/spaces/ENG/pages/123/Design",
            page_id="123",
            title="Design",
            content_type="page",
            version="7",
            body_markdown="# Design",
            lossy_conversion=False,
            retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        role = RoleResult("architecture-specialist", "1.0", CopilotReply("output", "end_turn"), "a" * 64)
        synthesis = RoleResult("synthesizer", "1.0", CopilotReply("summary", "end_turn"), "b" * 64)
        result = ReviewResult(page, [role], synthesis, "copilot", "1.0.120")

        report = render_report(result)

        self.assertIn("copilot", report)
        self.assertIn("1.0.120", report)
        self.assertIn("Prompt digest: `" + "a" * 64 + "`", report)
        self.assertIn("Prompt digest: `" + "b" * 64 + "`", report)


if __name__ == "__main__":
    unittest.main()
