import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from aiohttp.test_utils import TestClient, TestServer

from bt_mvp.gui import DemoAgent, create_workspace, make_app
from bt_mvp.confluence import ConfluencePage


SPEC = "# Spec\n\n## Goals\n\nBuild it.\n"


class GuiImportTests(unittest.TestCase):
    def test_live_document_import_is_review_only_and_skips_classic_html_binding(self):
        from bt_mvp.gui import main
        url = "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design"
        page = ConfluencePage(url, "12345", "Design", "live_doc", "7", SPEC,
                              False, datetime.now(timezone.utc))
        backend = MagicMock()
        backend.__aenter__ = AsyncMock(return_value=backend)
        backend.__aexit__ = AsyncMock()
        observed = []

        async def serve(workspace, *args, **kwargs):
            observed.append(workspace.snapshot())
            raise KeyboardInterrupt()

        with patch("bt_mvp.gui.fetch_page", return_value=page), \
                patch("bt_mvp.gui.fetch_draft", side_effect=AssertionError("not a classic page")), \
                patch("bt_mvp.copilot.CopilotAcpClient", return_value=backend), \
                patch("bt_mvp.gui.serve", side_effect=serve):
            self.assertEqual(0, main(["--page-url", url, "--yes"]))
        self.assertEqual("live_doc", observed[0]["source"]["type"])
        self.assertFalse(observed[0]["publishing_available"])


async def make_client(test_case):
    workspace = create_workspace(SPEC, title="t", source={}, copilot=DemoAgent(delay=0.02))
    client = TestClient(TestServer(make_app(workspace)))
    await client.start_server()
    test_case.addAsyncCleanup(client.close)
    test_case.addAsyncCleanup(workspace.close)
    return client, workspace


class GuiApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_collaboration_is_explicit_validated_and_persisted(self):
        import tempfile
        from pathlib import Path
        from bt_mvp.workspace import Workspace

        client, workspace = await make_client(self)
        self.assertEqual(403, (await client.post("/api/collaboration",
                         json={"enabled": True})).status)
        headers = {"x-bt-workspace": "1"}
        for enabled in (None, "true", 1, [], {}):
            response = await client.post("/api/collaboration", json={"enabled": enabled},
                                         headers=headers)
            self.assertEqual(400, response.status)
        self.assertFalse(workspace.snapshot()["peer_collaboration"])
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "workspace.json")
            workspace.store_path = path
            response = await client.post("/api/collaboration", json={"enabled": True},
                                         headers=headers)
            self.assertEqual(200, response.status)
            self.assertTrue((await (await client.get("/api/state")).json())["peer_collaboration"])
            restored = Workspace.restore(DemoAgent(), path)
            self.addAsyncCleanup(restored.close)
            self.assertTrue(restored.snapshot()["peer_collaboration"])
            self.assertEqual([], workspace.messages)
            self.assertEqual([], restored.messages)

    async def test_collaboration_persistence_failure_preserves_previous_setting(self):
        client, workspace = await make_client(self)
        workspace.store_path = "/unused/test-workspace.json"
        with patch("bt_mvp.workspace.save_workspace", side_effect=OSError("test failure")):
            response = await client.post("/api/collaboration", json={"enabled": True},
                                         headers={"x-bt-workspace": "1"})
        self.assertEqual(503, response.status)
        self.assertFalse(workspace.snapshot()["peer_collaboration"])

    async def test_message_markdown_uses_the_existing_safe_renderer(self):
        client, workspace = await make_client(self)
        workspace.post_human_message("**Strong** and `literal *code*`.\n\n"
                                     "![no image](https://invalid.example/track)\n\n"
                                     '<script>bad()</script>', recipients=[])
        message = (await (await client.get("/api/state")).json())["messages"][0]
        self.assertIn("<strong>Strong</strong>", message["html"])
        self.assertIn("<code>literal *code*</code>", message["html"])
        self.assertNotIn("<script", message["html"])
        self.assertNotIn("<img", message["html"])

    async def test_leading_indented_code_is_preserved_through_post_and_render(self):
        client, workspace = await make_client(self)
        body = "\n\n    if ready:\n        deploy()\n"
        response = await client.post("/api/messages", json={"body": body, "recipients": []},
                                     headers={"x-bt-workspace": "1"})
        self.assertEqual(200, response.status)
        state = await (await client.get("/api/state")).json()
        self.assertEqual(body, state["messages"][0]["body"])
        self.assertIn("<pre><code>if ready:\n    deploy()\n</code></pre>",
                      state["messages"][0]["html"])
        self.assertEqual("if ready:", state["threads"][0]["title"])

    async def test_explicit_recipients_route_only_selected_agents_and_persist(self):
        import tempfile
        from pathlib import Path
        from bt_mvp.workspace import Workspace

        client, workspace = await make_client(self)
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "workspace.json")
            workspace.store_path = path
            response = await client.post("/api/messages", json={
                "body": "Please review this question", "kind": "question",
                "recipients": ["risk-reviewer", "synthesizer", "risk-reviewer"]},
                headers={"x-bt-workspace": "1"})
            self.assertEqual(200, response.status)
            await workspace.wait_idle()
            self.assertEqual({"risk-reviewer", "synthesizer"},
                             {m.author for m in workspace.messages if m.author != "human"})
            restored = Workspace.restore(DemoAgent(), path)
            self.addAsyncCleanup(restored.close)
            self.assertEqual(["risk-reviewer", "synthesizer"], restored.messages[0].mentions)
            self.assertEqual("question", restored.messages[0].kind)

    async def test_explicit_empty_selection_overrides_body_mentions(self):
        client, workspace = await make_client(self)
        response = await client.post("/api/messages", json={
            "body": "@risk-reviewer quoted, but not notified", "recipients": []},
            headers={"x-bt-workspace": "1"})
        self.assertEqual(200, response.status)
        await workspace.wait_idle()
        self.assertEqual(["human"], [m.author for m in workspace.messages])
        self.assertEqual([], workspace.messages[0].mentions)

    async def test_invalid_recipients_are_rejected_without_posting_or_turns(self):
        client, workspace = await make_client(self)
        for recipients in ("risk-reviewer", ["human"], ["unknown-agent"], [[]], None):
            with self.subTest(recipients=recipients):
                response = await client.post("/api/messages", json={
                    "body": "Do not broadcast invalid targets", "recipients": recipients},
                    headers={"x-bt-workspace": "1"})
                self.assertEqual(400, response.status)
        await workspace.wait_idle()
        self.assertEqual([], workspace.messages)

    async def test_publish_routes_require_auth_accept_and_explicit_confirmation(self):
        from bt_mvp.publishing import Publisher, bind_source
        from tests.test_mvp_publishing import NativeFixture, URL, MD
        native = NativeFixture()
        workspace = create_workspace(MD, title="Design",
            source={"url": URL, "page_id": "12345", "version": "7"}, copilot=DemoAgent())
        bind_source(workspace, native.fetch(URL, draft=False))
        client = TestClient(TestServer(make_app(workspace, publisher=Publisher(adapter=native))))
        await client.start_server()
        self.addAsyncCleanup(client.close)
        self.addAsyncCleanup(workspace.close)
        self.assertEqual(403, (await client.post("/api/publish/prepare")).status)
        headers = {"x-bt-workspace": "1"}
        self.assertEqual(409, (await client.post("/api/publish/prepare", headers=headers)).status)
        state = await (await client.get("/api/state")).json()
        self.assertTrue(state["publishing_available"])
        self.assertNotIn("data-local-id", str(state))
        workspace.edit_spec(MD.replace("Build it.", "Build safely."))
        workspace.record_decision("accept", "Reviewed")
        preview = await (await client.post("/api/publish/prepare", headers=headers)).json()
        self.assertEqual([], native.writes)
        self.assertNotIn("snapshot", str(preview))
        receipt = await client.post("/api/publish/confirm", json={
            "preparation_id": preview["preparation_id"]}, headers=headers)
        self.assertEqual("verified", (await receipt.json())["status"])

    async def test_state_and_index(self):
        client, workspace = await make_client(self)
        response = await client.get("/api/state")
        self.assertEqual(200, response.status)
        state = await response.json()
        self.assertEqual(SPEC, state["spec"]["markdown"])
        index = await client.get("/")
        self.assertIn("BT collaborative spec workspace", await index.text())

    async def test_posting_requires_workspace_header(self):
        client, workspace = await make_client(self)
        denied = await client.post("/api/messages", json={"body": "hi"})
        self.assertEqual(403, denied.status)
        allowed = await client.post("/api/messages", json={"body": "hello agents"},
                                    headers={"x-bt-workspace": "1"})
        self.assertEqual(200, allowed.status)
        self.assertTrue(any(m.author == "human" for m in workspace.messages))

    async def test_spec_edit_and_decision_endpoints(self):
        client, workspace = await make_client(self)
        edit = await client.put("/api/spec", json={"markdown": SPEC + "\nmore\n", "note": "n",
                                                  "expected_version": 1},
                                headers={"x-bt-workspace": "1"})
        self.assertEqual(200, edit.status)
        self.assertEqual(2, workspace.spec.version)
        bad = await client.post("/api/decision", json={"outcome": "bogus"},
                                headers={"x-bt-workspace": "1"})
        self.assertEqual(400, bad.status)
        good = await client.post("/api/decision", json={"outcome": "defer", "rationale": "later",
                                                       "expected_version": 2},
                                 headers={"x-bt-workspace": "1"})
        self.assertEqual(200, good.status)
        self.assertEqual("defer", workspace.decision.outcome)

    async def test_report_endpoint(self):
        client, workspace = await make_client(self)
        response = await client.get("/api/report")
        self.assertEqual(200, response.status)
        self.assertIn("Collaborative Spec Review", await response.text())

    async def test_empty_spec_rejected(self):
        with self.assertRaises(ValueError):
            create_workspace("x" * 40001, title="t", source={}, copilot=DemoAgent())

    async def test_api_rejects_non_object_and_stale_mutations(self):
        client, workspace = await make_client(self)
        headers = {"x-bt-workspace": "1"}
        invalid = await client.post("/api/messages", json=[], headers=headers)
        self.assertEqual(400, invalid.status)
        missing = await client.put("/api/spec", json={"markdown": SPEC}, headers=headers)
        self.assertEqual(400, missing.status)
        stale = await client.put("/api/spec", json={"markdown": SPEC, "expected_version": 0},
                                 headers=headers)
        self.assertEqual(409, stale.status)

    async def test_history_and_safe_static_delivery(self):
        client, workspace = await make_client(self)
        response = await client.get("/api/history/compare?from=1&to=1",
                                    headers={"x-bt-workspace": "1"})
        self.assertEqual(200, response.status)
        self.assertEqual("equal", (await response.json())["diff"][0]["op"])
        asset = await client.get("/static/app.js")
        self.assertEqual(200, asset.status)
        denied = await client.get("/static/workspace.py")
        self.assertEqual(404, denied.status)


if __name__ == "__main__":
    unittest.main()

class HostGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_non_local_host_rejected(self):
        client, workspace = await make_client(self)
        response = await client.get("/api/state", headers={"Host": "evil.example.com"})
        self.assertEqual(403, response.status)

class TokenAuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_token_protects_writes_when_configured(self):
        workspace = create_workspace(SPEC, title="t", source={}, copilot=DemoAgent(delay=0.02))
        client = TestClient(TestServer(make_app(workspace, token="secret-token")))
        await client.start_server()
        self.addAsyncCleanup(client.close)
        self.addAsyncCleanup(workspace.close)
        denied = await client.post("/api/messages", json={"body": "hi"},
                                   headers={"x-bt-workspace": "1"})
        self.assertEqual(403, denied.status)
        ok = await client.post("/api/messages", json={"body": "hi"},
                               headers={"x-bt-workspace": "secret-token"})
        self.assertEqual(200, ok.status)
