import asyncio
import unittest

from bt_mvp.gui import DemoAgent
from bt_mvp.workspace import Workspace, parse_agent_messages, render_workspace_report, spec_sections


SPEC = "# Spec\n\n## Goals\n\nBuild it.\n\n## Availability\n\nTBD.\n"


def make_workspace(**kwargs):
    kwargs.setdefault("turn_timeout_seconds", 5)
    return Workspace(DemoAgent(delay=0.02), title="Test spec", markdown=SPEC,
                     source={"demo": True}, **kwargs)


class WorkspaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_initial_pass_runs_all_reviewing_agents_simultaneously(self):
        workspace = make_workspace()
        workspace.start()
        await workspace.wait_idle()

        authors = {m.author for m in workspace.messages}
        for role in ("coordinator-planner", "architecture-specialist", "implementation-specialist",
                     "risk-reviewer", "independent-critic"):
            self.assertIn(role, authors)
        self.assertNotIn("synthesizer", authors)
        self.assertTrue(workspace.messages)
        await workspace.close()

    async def test_human_mention_routes_to_that_agent_only(self):
        workspace = make_workspace()
        before = len(workspace.messages)
        workspace.post_human_message("@independent-critic is this complete?")
        await workspace.wait_idle()

        new = workspace.messages[before + 1:]
        authors = {m.author for m in new}
        self.assertIn("independent-critic", authors)
        self.assertNotIn("architecture-specialist", authors)
        self.assertEqual("independent-critic",
                         workspace.participants["independent-critic"].id)
        critic_messages = [m for m in new if m.author == "independent-critic"]
        human = workspace.messages[before]
        self.assertEqual(human.thread_id, critic_messages[0].thread_id)
        await workspace.close()

    async def test_unaddressed_human_message_reaches_reviewers_not_synthesizer(self):
        workspace = make_workspace()
        workspace.post_human_message("What are we missing?")
        await workspace.wait_idle()

        agent_authors = {m.author for m in workspace.messages if m.author != "human"}
        self.assertIn("architecture-specialist", agent_authors)
        self.assertNotIn("synthesizer", agent_authors)
        await workspace.close()

    async def test_spec_edit_versions_and_triggers_reassessment(self):
        workspace = make_workspace()
        version = workspace.edit_spec(SPEC + "\n## Security\n\nOAuth2.\n", note="add security")
        await workspace.wait_idle()

        self.assertEqual(2, version.version)
        self.assertEqual(2, workspace.spec.version)
        reassess_posts = [m for m in workspace.messages if m.author != "human"
                          and m.spec_version == 2]
        self.assertTrue(reassess_posts)
        identical = workspace.edit_spec(workspace.spec.markdown)
        self.assertEqual(2, identical.version)
        self.assertEqual(2, len(workspace.specs))
        await workspace.close()

    async def test_decision_requires_valid_outcome(self):
        workspace = make_workspace()
        with self.assertRaises(ValueError):
            workspace.record_decision("maybe", "unsure")
        decision = workspace.record_decision("request_changes", "needs a threat model")
        self.assertEqual("request_changes", decision.outcome)
        self.assertEqual(workspace.spec.version, decision.spec_version)
        await workspace.close()

    async def test_events_stream_to_subscriber(self):
        workspace = make_workspace()
        queue = workspace.subscribe()
        workspace.start()
        await workspace.wait_idle()

        types = set()
        while not queue.empty():
            types.add(queue.get_nowait()["type"])
        self.assertIn("agent_turn_started", types)
        self.assertIn("message_posted", types)
        self.assertIn("participant_status", types)
        workspace.unsubscribe(queue)
        await workspace.close()

    async def test_report_contains_spec_history_discussion_and_decision(self):
        workspace = make_workspace()
        workspace.start()
        await workspace.wait_idle()
        workspace.record_decision("accept", "good enough for a demo")
        report = render_workspace_report(workspace)

        self.assertIn("v1", report)
        self.assertIn("sha256", report)
        self.assertIn("accept", report)
        self.assertIn("Demo response", report)
        self.assertIn("Human decision", report)
        await workspace.close()

    async def test_agent_failure_marks_participant_without_stopping_others(self):
        class FailingCopilot(DemoAgent):
            async def run_role(self, role_id, prompt, *, timeout_seconds, on_text=None):
                if role_id == "risk-reviewer":
                    raise RuntimeError("backend exploded")
                return await super().run_role(role_id, prompt,
                                              timeout_seconds=timeout_seconds, on_text=on_text)

        workspace = Workspace(FailingCopilot(delay=0.02), title="t", markdown=SPEC,
                              source={}, turn_timeout_seconds=5)
        workspace.start()
        await workspace.wait_idle()

        self.assertEqual("error", workspace.participants["risk-reviewer"].status)
        self.assertTrue(any(m.author == "architecture-specialist" for m in workspace.messages))
        self.assertTrue(any(e["type"] == "agent_turn_failed" for e in workspace.events))
        await workspace.close()


class ParserTests(unittest.TestCase):
    def test_parse_json_messages(self):
        text = '{"messages": [{"kind": "challenge", "section": "Goals", "body": "unclear"}]}'
        items = parse_agent_messages(text)
        self.assertEqual(1, len(items))
        self.assertEqual("challenge", items[0]["kind"])

    def test_parse_fenced_json(self):
        text = 'Here you go:\n```json\n{"messages": [{"kind": "finding", "body": "x"}]}\n```'
        items = parse_agent_messages(text)
        self.assertEqual("finding", items[0]["kind"])

    def test_invalid_kind_defaults_to_comment(self):
        items = parse_agent_messages('{"messages": [{"kind": "nonsense", "body": "x"}]}')
        self.assertEqual("comment", items[0]["kind"])

    def test_plain_text_degrades_to_single_comment(self):
        items = parse_agent_messages("just some prose")
        self.assertEqual(1, len(items))
        self.assertEqual("comment", items[0]["kind"])
        self.assertEqual("just some prose", items[0]["body"])

    def test_oversized_bodies_are_truncated(self):
        items = parse_agent_messages("x" * 5000)
        self.assertEqual(4000, len(items[0]["body"]))

    def test_spec_sections_ignores_fenced_headings(self):
        markdown = "# Real\n\n```\n# not a heading\n```\n## Also real\n"
        self.assertEqual(["Real", "Also real"], spec_sections(markdown))


if __name__ == "__main__":
    unittest.main()

class EditProposalTests(unittest.IsolatedAsyncioTestCase):
    async def test_apply_and_reject_edit_proposals(self):
        workspace = make_workspace()
        workspace.start()
        await workspace.wait_idle()

        proposals = [m for m in workspace.messages if m.edit]
        self.assertTrue(proposals, "demo agent should emit an edit proposal")
        proposal = proposals[0]
        self.assertEqual("pending", proposal.edit_status)

        workspace.resolve_edit(proposal.id, "applied")
        self.assertEqual("applied", proposal.edit_status)
        self.assertEqual(2, workspace.spec.version)
        self.assertIn("Acceptance criteria", workspace.spec.markdown)
        with self.assertRaises(ValueError):
            workspace.resolve_edit(proposal.id, "rejected")
        await workspace.close()

    async def test_rejected_edit_leaves_spec_unchanged(self):
        workspace = make_workspace()
        workspace.start()
        await workspace.wait_idle()
        proposal = next(m for m in workspace.messages if m.edit)
        workspace.resolve_edit(proposal.id, "rejected")
        self.assertEqual(1, workspace.spec.version)
        self.assertEqual("rejected", proposal.edit_status)
        await workspace.close()

    def test_parser_only_accepts_edits_on_proposals(self):
        payload = ('{"messages": [{"kind": "finding", "body": "x", "edit": "evil"},'
                   '{"kind": "proposal", "body": "y", "edit": "# New spec"}]}')
        items = parse_agent_messages(payload)
        self.assertIsNone(items[0]["edit"])
        self.assertEqual("# New spec", items[1]["edit"])

class RegressionTests(unittest.TestCase):
    def test_unhashable_kind_does_not_crash_parser(self):
        items = parse_agent_messages('{"messages": [{"kind": ["x"], "body": "hi"}]}')
        self.assertEqual(1, len(items))
        self.assertEqual("comment", items[0]["kind"])

    def test_messages_carry_turn_spec_version(self):
        pass  # covered via workspace integration below


class TurnVersionTests(unittest.IsolatedAsyncioTestCase):
    async def test_turn_started_before_edit_attributes_to_old_version(self):
        workspace_holder = {}

        class EditingAgent(DemoAgent):
            async def run_role(self, role_id, prompt, *, timeout_seconds, on_text=None):
                if role_id == "coordinator-planner":
                    workspace_holder["ws"].edit_spec(SPEC + "\nextra\n")
                return await super().run_role(role_id, prompt,
                                              timeout_seconds=timeout_seconds, on_text=on_text)

        workspace = Workspace(EditingAgent(delay=0.02), title="t", markdown=SPEC,
                              source={}, turn_timeout_seconds=5)
        workspace_holder["ws"] = workspace
        workspace.start()
        await workspace.wait_idle()
        coordinator_msgs = [m for m in workspace.messages if m.author == "coordinator-planner"]
        versions = {m.spec_version for m in coordinator_msgs}
        self.assertIn(1, versions, "initial turn output must be attributed to v1")
        self.assertIn(2, versions, "post-edit reassessment must be attributed to v2")
        await workspace.close()

class StaleEditTests(unittest.IsolatedAsyncioTestCase):
    async def test_stale_proposal_cannot_overwrite_newer_spec(self):
        workspace = make_workspace()
        workspace.start()
        await workspace.wait_idle()
        proposal = next(m for m in workspace.messages if m.edit)
        workspace.edit_spec(SPEC + "\nhuman addition\n")
        with self.assertRaises(ValueError):
            workspace.resolve_edit(proposal.id, "applied")
        self.assertEqual("pending", proposal.edit_status)
        self.assertIn("human addition", workspace.spec.markdown)
        workspace.resolve_edit(proposal.id, "rejected")
        self.assertEqual("rejected", proposal.edit_status)
        await workspace.close()

    def test_oversized_edit_is_dropped_not_truncated(self):
        big = "x" * (4000 * 12 + 10)
        items = parse_agent_messages(
            '{"messages": [{"kind": "proposal", "body": "y", "edit": "' + big + '"}]}')
        self.assertIsNone(items[0]["edit"])

    async def test_report_shows_proposal_disposition(self):
        workspace = make_workspace()
        workspace.start()
        await workspace.wait_idle()
        proposal = next(m for m in workspace.messages if m.edit)
        workspace.resolve_edit(proposal.id, "rejected")
        report = render_workspace_report(workspace)
        self.assertIn("edit rejected", report)
        await workspace.close()

class PersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_roundtrip_preserves_spec_threads_messages_and_decision(self):
        import tempfile, os
        workspace = make_workspace()
        path = tempfile.mktemp(suffix=".json")
        workspace.store_path = path
        workspace.start()
        await workspace.wait_idle()
        workspace.edit_spec(SPEC + "\nv2 text\n")
        await workspace.wait_idle()
        workspace.record_decision("accept", "ship it")
        await workspace.close()

        self.assertTrue(os.path.exists(path))
        restored = Workspace.restore(DemoAgent(delay=0.02), path)
        self.assertEqual(workspace.spec.version, restored.spec.version)
        self.assertEqual(workspace.spec.markdown, restored.spec.markdown)
        self.assertEqual(len(workspace.messages), len(restored.messages))
        self.assertEqual(len(workspace.threads), len(restored.threads))
        self.assertEqual("accept", restored.decision.outcome)
        self.assertEqual(len(workspace.specs), len(restored.specs))
        self.assertEqual(workspace.specs[0].digest, restored.specs[0].digest)
        props = [m for m in restored.messages if m.edit]
        self.assertTrue(props)
        self.assertEqual("pending", props[0].edit_status)
        os.unlink(path)

class PersistHardeningTests(unittest.IsolatedAsyncioTestCase):
    async def test_store_file_is_private(self):
        import tempfile, os, stat
        workspace = make_workspace()
        path = tempfile.mktemp(suffix=".json")
        workspace.store_path = path
        workspace.post_human_message("hello")
        mode = stat.S_IMODE(os.stat(path).st_mode)
        self.assertEqual(0o600, mode)
        self.assertFalse(os.path.exists(path + ".tmp"))
        await workspace.close()
        os.unlink(path)

    async def test_unwritable_store_raises_before_publishing(self):
        import tempfile, os
        workspace = make_workspace()
        path = tempfile.mktemp(suffix=".json")
        workspace.store_path = path
        workspace.post_human_message("first")
        os.unlink(path)
        os.mkdir(path)  # os.replace onto a directory fails
        queue = workspace.subscribe()
        with self.assertRaises(OSError):
            workspace.post_human_message("second")
        self.assertTrue(queue.empty(), "subscriber must not see events whose persist failed")
        await workspace.close()
        os.rmdir(path)

class DemoFidelityTests(unittest.IsolatedAsyncioTestCase):
    async def test_debate_and_synthesis_modes_emit_expected_kinds(self):
        workspace = make_workspace()
        workspace.start()
        await workspace.wait_idle()
        workspace.start_debate_round()
        await workspace.wait_idle()
        kinds = {m.kind for m in workspace.messages}
        self.assertIn("challenge", kinds)
        self.assertIn("agreement", kinds)
        workspace.request_synthesis()
        await workspace.wait_idle()
        summaries = [m for m in workspace.messages if m.kind == "summary"]
        self.assertTrue(summaries)
        self.assertEqual("synthesizer", summaries[0].author)
        await workspace.close()

class SeamlessRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_agent_mentions_trigger_addressed_agent(self):
        workspace = make_workspace()
        workspace.start()
        await workspace.wait_idle()
        workspace.start_debate_round()
        await workspace.wait_idle()
        challenges = [m for m in workspace.messages
                      if m.kind == "challenge" and "independent-critic" in m.mentions]
        self.assertTrue(challenges, "demo debate should mention the critic")
        critic_msgs = [m for m in workspace.messages if m.author == "independent-critic"]
        mention_threads = {m.thread_id for m in challenges}
        in_thread = [m for m in critic_msgs if m.thread_id in mention_threads]
        self.assertTrue(in_thread, "critic should respond in the challenge thread")
        await workspace.close()

    async def test_mention_depth_is_capped(self):
        workspace = make_workspace()
        chain_depth = workspace._MAX_MENTION_DEPTH
        self.assertEqual(3, chain_depth)
        await workspace.close()

class MentionInCodeTests(unittest.IsolatedAsyncioTestCase):
    async def test_mentions_inside_code_are_ignored(self):
        workspace = make_workspace()
        message = workspace._add_message("risk-reviewer", "comment",
                                         "see `@independent-critic` and ```\n@synthesizer\n```")
        self.assertEqual([], message.mentions)
        real = workspace._add_message("risk-reviewer", "comment", "@independent-critic thoughts?")
        self.assertEqual(["independent-critic"], real.mentions)
        await workspace.close()
