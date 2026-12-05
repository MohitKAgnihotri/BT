import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bt_mvp.gui import DemoAgent
from bt_mvp.workspace import Workspace


SPEC = "# Goals\n\nBuild it.\n\n# Ops\n\nOwn it.\n"


class CollaborationStateTests(unittest.IsolatedAsyncioTestCase):
    async def test_persistence_failure_during_agent_response_ends_turn(self):
        ws = self.workspace()
        with patch.object(ws, "_persist", side_effect=OSError("private storage path")):
            ws.store_path = "unused.json"
            ws._schedule("risk-reviewer", "initial")
            await ws.wait_idle()
        self.assertEqual("error", ws.participants["risk-reviewer"].status)
        terminals = [e for e in ws.events if e["type"] == "agent_turn_failed"]
        self.assertEqual(1, len(terminals))
        self.assertNotIn("private storage path", str(terminals))
        self.assertEqual([], ws.messages)

    async def test_reply_to_detached_legacy_thread_never_invents_anchor(self):
        ws = self.workspace()
        message = ws._add_message("risk-reviewer", "comment", "Historical note")
        ws.threads[message.thread_id].anchor = None
        ws._add_message("human", "comment", "New discussion", thread_id=message.thread_id)
        self.assertIsNone(ws.threads[message.thread_id].anchor)
        self.assertTrue(ws.snapshot()["threads"][0]["outdated"])

    async def test_cancelling_a_queued_turn_clears_activity(self):
        ws = self.workspace()
        ws._semaphore = asyncio.Semaphore(0)
        ws._schedule("risk-reviewer", "initial")
        await asyncio.sleep(0)
        self.assertEqual("queued", ws.participants["risk-reviewer"].status)
        await ws.close()
        self.assertEqual("idle", ws.participants["risk-reviewer"].status)
        self.assertIn("agent_turn_cancelled", {e["type"] for e in ws.events})

    async def test_prompt_failure_ends_turn_with_sanitized_error(self):
        ws = self.workspace()
        with patch.object(ws, "_agent_prompt", side_effect=ValueError("private source")):
            ws._schedule("risk-reviewer", "initial")
            await ws.wait_idle()
        self.assertEqual("error", ws.participants["risk-reviewer"].status)
        failed = [e for e in ws.events if e["type"] == "agent_turn_failed"]
        self.assertEqual(1, len(failed))
        self.assertNotIn("private source", str(failed))

    def workspace(self):
        ws = Workspace(DemoAgent(delay=0), title="Spec", markdown=SPEC, source={})
        self.addAsyncCleanup(ws.close)
        return ws

    async def test_section_suggestion_preserves_other_section_and_checks_base(self):
        ws = self.workspace()
        section = ws.document.sections[0]
        proposal = ws.propose_section("implementation-specialist", section.id,
                                      section.digest, "# Goals\n\nChanged.\n\n", "Improve goals")
        ws.edit_spec(SPEC.replace("Own it.", "New owner."), expected_version=1)
        ws.resolve_edit(proposal.id, "applied", expected_version=2)
        self.assertIn("Changed.", ws.spec.markdown)
        self.assertIn("New owner.", ws.spec.markdown)

    async def test_changed_target_and_competing_tab_saves_fail(self):
        ws = self.workspace()
        section = ws.document.sections[0]
        proposal = ws.propose_section("implementation-specialist", section.id,
                                      section.digest, "# Goals\n\nChanged.\n\n", "Improve goals")
        ws.edit_spec(SPEC.replace("Build it.", "Human edit."), expected_version=1)
        with self.assertRaises(ValueError):
            ws.resolve_edit(proposal.id, "applied", expected_version=2)
        with self.assertRaises(ValueError):
            ws.edit_spec(SPEC, expected_version=1)
        self.assertIn("Human edit.", ws.spec.markdown)

    async def test_spec_limit_enforced_after_creation_and_restore(self):
        ws = self.workspace()
        ws.edit_spec("x" * 40000, expected_version=1)
        with self.assertRaises(ValueError):
            ws.edit_spec("x" * 40001, expected_version=2)
        with self.assertRaises(ValueError):
            Workspace(DemoAgent(), title="x", markdown="x" * 40001, source={})

    async def test_names_and_reactions_toggle_and_persist(self):
        ws = self.workspace()
        human = ws.register_participant("Reader")
        msg = ws.post_human_message("Note")
        self.assertEqual({human.id: "agree"}, ws.set_reaction(msg.id, human.id, "agree"))
        self.assertEqual({human.id: "disagree"}, ws.set_reaction(msg.id, human.id, "disagree"))
        self.assertEqual({}, ws.set_reaction(msg.id, human.id, "disagree"))
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "workspace.json")
            ws.store_path = path
            ws.set_reaction(msg.id, human.id, "agree")
            restored = Workspace.restore(DemoAgent(), path)
            self.addAsyncCleanup(restored.close)
            self.assertEqual("Reader", restored.participants[human.id].name)
            self.assertEqual({human.id: "agree"}, restored.messages[0].reactions)

    async def test_persistence_failure_rolls_back_state_and_events(self):
        ws = self.workspace()
        with tempfile.TemporaryDirectory() as tmp:
            ws.store_path = tmp
            before = ws.snapshot()
            queue = ws.subscribe()
            with self.assertRaises(OSError):
                ws.post_human_message("This must not appear")
            self.assertEqual(before, ws.snapshot())
            self.assertTrue(queue.empty())

    async def test_resolve_reopen_and_needs_you_for_human_question(self):
        ws = self.workspace()
        msg = ws._add_message("risk-reviewer", "question", "@human Who operates this?")
        self.assertTrue(ws.snapshot()["threads"][0]["needs_you"])
        ws.answer_question(msg.id, "human")
        self.assertFalse(ws.snapshot()["threads"][0]["needs_you"])
        ws.set_thread_status(msg.thread_id, "resolved", "human")
        self.assertEqual("resolved", ws.threads[msg.thread_id].status)
        ws.post_human_message("New issue", thread_id=msg.thread_id)
        self.assertEqual("open", ws.threads[msg.thread_id].status)

    async def test_agent_resolution_requires_current_unanimous_votes_and_answer(self):
        ws = self.workspace()
        question = ws._add_message("risk-reviewer", "question", "@human Ownership?")
        ws._add_message("architecture-specialist", "agreement", "Agreed",
                        thread_id=question.thread_id)
        thread = ws.threads[question.thread_id]
        revision = thread.discussion_revision
        ws.vote_resolution(thread.id, "risk-reviewer", revision)
        ws.vote_resolution(thread.id, "architecture-specialist", revision)
        self.assertEqual("open", thread.status)
        ws.answer_question(question.id, "human")
        ws.vote_resolution(thread.id, "risk-reviewer", revision)
        self.assertEqual("resolved", thread.status)
        ws._add_message("architecture-specialist", "comment", "Another point", thread_id=thread.id)
        self.assertEqual({}, thread.resolution_votes)
        with self.assertRaises(ValueError):
            ws.vote_resolution(thread.id, "risk-reviewer", revision)

    async def test_quote_in_agent_prompt_and_targeted_turn_events(self):
        ws = self.workspace()
        section = ws.document.sections[0]
        start = section.text.index("Build")
        msg = ws.post_human_message("@risk-reviewer Explain", anchor={
            "section_id": section.id, "quote": "Build", "start": start, "end": start + 5})
        prompt = ws._agent_prompt(ws.roles["risk-reviewer"], "respond", msg)
        self.assertIn('"quote": "Build"', prompt)
        await ws.wait_idle()
        starts = [e for e in ws.events if e["type"] == "agent_turn_started"]
        self.assertEqual(msg.thread_id, starts[0]["thread_id"])

    async def test_bounded_subscriber_falls_back_to_snapshot(self):
        ws = self.workspace()
        queue = ws.subscribe()
        for i in range(300):
            ws._emit("agent_delta", text=str(i))
        self.assertLessEqual(queue.qsize(), 256)
        self.assertIn("snapshot", {queue.get_nowait()["type"] for _ in range(queue.qsize())})

    async def test_queue_limit_rolls_back_rejected_human_action(self):
        ws = self.workspace()
        for i in range(8):
            ws.post_human_message(f"@risk-reviewer Question {i}")
        count = len(ws.messages)
        with self.assertRaises(ValueError):
            ws.post_human_message("@risk-reviewer Too much")
        self.assertEqual(count, len(ws.messages))
        await ws.wait_idle()

    async def test_legacy_threads_are_detached_and_whole_spec_edits_not_applied(self):
        import json
        ws = self.workspace()
        msg = ws._add_message("implementation-specialist", "proposal", "Old proposal",
                              edit=SPEC + "\nold edit\n")
        data = ws.snapshot()
        data.pop("format_version")
        data.pop("document")
        data["spec_versions"][0]["markdown"] = SPEC
        for thread in data["threads"]:
            thread.pop("anchor")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            restored = Workspace.restore(DemoAgent(), str(path))
            self.addAsyncCleanup(restored.close)
            self.assertTrue(restored.snapshot()["threads"][0]["outdated"])
            with self.assertRaises(ValueError):
                restored.resolve_edit(msg.id, "applied")
            self.assertEqual(SPEC, restored.spec.markdown)
