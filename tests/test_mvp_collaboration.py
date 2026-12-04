import asyncio
import tempfile
import unittest
from pathlib import Path

from bt_mvp.gui import DemoAgent
from bt_mvp.workspace import Workspace


SPEC = "# Goals\n\nBuild it.\n\n# Ops\n\nOwn it.\n"


class CollaborationStateTests(unittest.IsolatedAsyncioTestCase):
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
