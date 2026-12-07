import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from aiohttp.test_utils import TestClient, TestServer

from bt_mvp.gui import DemoAgent, create_workspace, make_app
from bt_mvp.confluence import ConfluencePage, ConfluenceReadError


SPEC = "# Spec\n\n## Goals\n\nBuild it.\n"


class GuiImportTests(unittest.TestCase):
    def test_no_source_opens_url_entry_without_starting_copilot(self):
        from bt_mvp.gui import main
        observed = []

        async def serve(workspace, *args, **kwargs):
            observed.append(workspace)
            raise KeyboardInterrupt()

        with patch("bt_mvp.copilot.CopilotAcpClient",
                   side_effect=AssertionError("Copilot must wait for browser consent")), \
                patch("bt_mvp.gui.serve", side_effect=serve):
            self.assertEqual(0, main([]))
        self.assertEqual([None], observed)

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


class BrowserImportApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_image_consent_is_strict_and_provider_waits(self):
        from tests.test_mvp_rich_document import rich_page
        with patch("bt_mvp.gui.fetch_rich_page", return_value=rich_page()), \
             patch("bt_mvp.rich_media.acquire_images", side_effect=AssertionError("no binaries")):
            for value in (None, "true", 1):
                response = await self.client.post("/api/import/preview", json={
                    "url": self.url, "mode": "rich", "retrieve_images": value},
                    headers=self.headers)
                self.assertEqual(400, response.status)
            for body in ({"url": self.url, "mode": "rich"},
                         {"url": self.url, "mode": "rich", "retrieve_images": False}):
                response = await self.client.post("/api/import/preview", json=body,
                                                  headers=self.headers)
                self.assertEqual(200, response.status)
        self.factory.assert_not_called()

    async def test_discard_waits_for_writing_worker(self):
        import threading
        from bt_mvp.rich_media import AssetStage
        from tests.test_mvp_rich_document import rich_page
        from bt_mvp.rich_document import normalize_rich_page
        stage = AssetStage()
        self.addCleanup(stage.discard)
        started, release = threading.Event(), threading.Event()
        def reader(url, **kwargs):
            started.set()
            release.wait(5)
            (stage.root / "writer-finished").write_text("done")
            page = rich_page()
            return page, normalize_rich_page(page), stage
        with patch("bt_mvp.gui._read_rich_page", side_effect=reader):
            pending = asyncio.create_task(self.client.post("/api/import/preview", json={
                "url": self.url, "mode": "rich", "retrieve_images": True}, headers=self.headers))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 3))
                invalidated = await asyncio.wait_for(self.client.delete(
                    "/api/import/preview", headers=self.headers), 1)
                self.assertEqual(200, invalidated.status)
                self.assertTrue(stage.root.exists())
            finally:
                release.set()
            response = await pending
            self.assertEqual(409, response.status)
        self.assertFalse(stage.root.exists())
        self.factory.assert_not_called()

    async def test_asset_endpoint_requires_header_and_current_manifest_membership(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        from bt_mvp.workspace import Workspace
        from bt_mvp.rich_media import RichAsset, verify_image
        from bt_mvp.rich_document import normalize_rich_page
        from tests.test_mvp_rich_document import rich_page
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "test.png"
            Image.new("RGB", (4, 3), "red").save(image)
            mime, width, height, size, digest = verify_image(image)
            image.rename(root / digest)
            (root / digest).chmod(0o600)
            page = rich_page('<p>Text</p><img data-id="file1" alt="Diagram">')
            document = normalize_rich_page(page)
            asset = RichAsset(document.nodes[1].id, "file1", digest, "att1", "2",
                              "current-at-import", mime, width, height, size, digest,
                              "Diagram", "", "verified", "Verified")
            workspace = Workspace(self.backend, title="Media", source={}, rich_document=
                                  normalize_rich_page(page, assets=(asset,)), asset_root=root)
            self.addAsyncCleanup(workspace.close)
            async with TestClient(TestServer(make_app(workspace, token="test-policy"))) as client:
                path = "/api/assets/" + digest
                self.assertEqual(403, (await client.get(path)).status)
                self.assertEqual(403, (await client.get(path + "?token=test-policy")).status)
                headers = {"x-bt-workspace": "test-policy"}
                response = await client.get(path, headers=headers)
                self.assertEqual(200, response.status)
                self.assertEqual("image/png", response.headers["Content-Type"])
                self.assertEqual("nosniff", response.headers["X-Content-Type-Options"])
                self.assertEqual((root / digest).read_bytes(), await response.read())
                for missing in ("not-a-digest", "a" * 64):
                    self.assertEqual(404, (await client.get(
                        "/api/assets/" + missing, headers=headers)).status)

    async def test_failed_snapshot_rolls_back_only_newly_adopted_assets(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        from bt_mvp.rich_media import AssetStage, RichAsset, verify_image
        from bt_mvp.rich_document import normalize_rich_page
        from tests.test_mvp_rich_document import rich_page
        for preexisting in (False, True):
            with self.subTest(preexisting=preexisting), tempfile.TemporaryDirectory() as directory:
                stage = AssetStage()
                self.addCleanup(stage.discard)
                image = stage.root / "source.png"
                Image.new("RGB", (4, 3), "red").save(image)
                mime, width, height, size, digest = verify_image(image)
                image.rename(stage.root / digest)
                (stage.root / digest).chmod(0o600)
                stage.files[digest] = stage.root / digest
                page = rich_page('<p>Text</p><img data-id="file1" alt="Diagram">')
                document = normalize_rich_page(page)
                asset = RichAsset(document.nodes[1].id, "file1", digest, "att1", "2",
                                  "current-at-import", mime, width, height, size, digest,
                                  "Diagram", "", "verified", "Verified")
                document = normalize_rich_page(page, assets=(asset,))
                store = Path(directory) / "workspace.json"
                store.write_text('{"retained":"existing store"}')
                root = Path(str(store) + ".assets")
                if preexisting:
                    root.mkdir()
                    (root / digest).write_bytes((stage.root / digest).read_bytes())
                    (root / digest).chmod(0o600)
                async with TestClient(TestServer(make_app(None, store_path=str(store)))) as client:
                    with patch("bt_mvp.gui._read_rich_page", return_value=(page, document, stage)):
                        preview = await (await client.post("/api/import/preview", json={
                            "url": self.url, "mode": "rich", "retrieve_images": True},
                            headers=self.headers)).json()
                    with patch("bt_mvp.workspace.save_workspace", side_effect=OSError("disk")):
                        response = await client.post("/api/import/confirm", json={
                            "preview_id": preview["preview_id"], "allow_copilot": True,
                            "accept_rich_review": True}, headers=self.headers)
                    self.assertEqual(503, response.status)
                    self.assertEqual('{"retained":"existing store"}', store.read_text())
                    self.assertEqual(preexisting, (root / digest).exists())
                    self.assertFalse(stage.root.exists())

    async def test_rich_preview_consent_invalidation_and_readonly_api(self):
        from tests.test_mvp_rich_document import rich_page
        with patch("bt_mvp.gui.fetch_rich_page", return_value=rich_page()), \
                patch("bt_mvp.gui.fetch_page", side_effect=AssertionError("HTML only")):
            response = await self.client.post("/api/import/preview",
                json={"url": self.url, "mode": "rich"}, headers=self.headers)
            self.assertEqual(200, response.status)
            preview = await response.json()
            self.assertTrue(preview["read_only"])
            self.assertIsNone(preview["fidelity"])
            self.assertNotIn("PRIVATE ALTERNATE", str(preview))
            self.factory.assert_not_called()
            for value in (None, False, "true", 1):
                denied = await self.client.post("/api/import/confirm", json={
                    "preview_id": preview["preview_id"], "allow_copilot": True,
                    "accept_rich_review": value}, headers=self.headers)
                self.assertEqual(400, denied.status)
            self.factory.assert_not_called()
            invalidated = await self.client.delete("/api/import/preview", headers=self.headers)
            self.assertEqual(200, invalidated.status)
            stale = await self.client.post("/api/import/confirm", json={
                "preview_id": preview["preview_id"], "allow_copilot": True,
                "accept_rich_review": True}, headers=self.headers)
            self.assertEqual(409, stale.status)
            response = await self.client.post("/api/import/preview",
                json={"url": self.url, "mode": "rich"}, headers=self.headers)
            preview = await response.json()
        confirmed = await self.client.post("/api/import/confirm", json={
            "preview_id": preview["preview_id"], "allow_copilot": True,
            "accept_rich_review": True}, headers=self.headers)
        self.assertEqual(200, confirmed.status)
        state = await (await self.client.get("/api/state")).json()
        self.assertEqual("rich", state["document"]["kind"])
        self.assertNotIn("body_html", str(state))
        self.assertNotIn("PRIVATE ALTERNATE", str(state))
        for path, body in (("/api/spec", {"markdown": "# New", "expected_version": 1}),
                           ("/api/messages/forged/edit/apply", {"expected_version": 1}),
                           ("/api/publish/prepare", {}), ("/api/publish/confirm", {})):
            method = self.client.put if path == "/api/spec" else self.client.post
            denied = await method(path, json=body, headers=self.headers)
            self.assertEqual(400, denied.status)
        self.assertEqual(200, (await self.client.post("/api/decision",
            json={"outcome": "accept", "rationale": "Evidence", "expected_version": 1},
            headers=self.headers)).status)
        self.assertEqual(200, (await self.client.get("/api/report")).status)

    async def test_invalid_mode_and_unauthorized_invalidation_are_rejected(self):
        self.assertEqual(403, (await self.client.delete("/api/import/preview")).status)
        for mode in ("unknown", None, 1, []):
            response = await self.client.post("/api/import/preview",
                json={"url": self.url, "mode": mode}, headers=self.headers)
            self.assertEqual(400, response.status)
        self.factory.assert_not_called()

    async def test_text_only_import_requires_separate_acknowledgment_and_persists_limits(self):
        import tempfile
        from pathlib import Path
        from dataclasses import replace
        from bt_mvp.workspace import Workspace
        from bt_mvp.publishing import Publisher, PublishUnsupported

        self.page = replace(self.page, content_type="page", lossy_conversion=True,
                            lost_features=("media", "macro:nested-table"))
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "workspace.json")
            async with TestClient(TestServer(make_app(None, store_path=path))) as client:
                self.client = client
                with patch("bt_mvp.gui.fetch_draft",
                           side_effect=ValueError("Incomplete import must not bind HTML")):
                    preview = await self.preview()
                self.assertTrue(preview["text_only"])
                self.assertEqual(["media", "macro:nested-table"], preview["lost_features"])
                for acknowledgment in (None, False, "true", 1):
                    response = await client.post("/api/import/confirm", json={
                        "preview_id": preview["preview_id"], "allow_copilot": True,
                        "accept_text_only": acknowledgment}, headers=self.headers)
                    self.assertEqual(400, response.status)
                self.factory.assert_not_called()
                response = await client.post("/api/import/confirm", json={
                    "preview_id": preview["preview_id"], "allow_copilot": True,
                    "accept_text_only": True}, headers=self.headers)
                self.assertEqual(200, response.status)
                state = await (await client.get("/api/state")).json()
                self.assertEqual(SPEC, state["spec"]["markdown"])
                self.assertTrue(state["source"]["text_only"])
                self.assertFalse(state["publishing_available"])
                restored = Workspace.restore(DemoAgent(), path, roles={})
                self.addAsyncCleanup(restored.close)
                self.assertEqual(["media", "macro:nested-table"],
                                 restored.snapshot()["source"]["lost_features"])
                restored.record_decision("accept", "Reviewed converted text only")
                with self.assertRaises(PublishUnsupported):
                    await Publisher().prepare(restored)

    async def asyncSetUp(self):
        self.url = "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design"
        self.page = ConfluencePage(self.url, "12345", "Design", "live_doc", "7",
                                  SPEC, False, datetime.now(timezone.utc))
        self.backend = DemoAgent(delay=0)
        provider = MagicMock()
        provider.__aenter__ = AsyncMock(return_value=self.backend)
        provider.__aexit__ = AsyncMock()
        self.provider = provider
        native = patch("bt_mvp.copilot.CopilotAcpClient", return_value=provider)
        self.factory = native.start()
        self.addCleanup(native.stop)
        self.client = TestClient(TestServer(make_app(None)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.headers = {"x-bt-workspace": "1"}

    async def preview(self):
        with patch("bt_mvp.gui.fetch_page", return_value=self.page):
            response = await self.client.post("/api/import/preview",
                json={"url": self.url}, headers=self.headers)
        self.assertEqual(200, response.status)
        return await response.json()

    async def test_preview_requires_consent_before_any_copilot_processing(self):
        denied = await self.client.post("/api/import/preview", json={"url": self.url})
        self.assertEqual(403, denied.status)
        preview = await self.preview()
        self.assertEqual("Design", preview["title"])
        self.assertEqual("7", preview["version"])
        self.assertEqual(len(SPEC), preview["characters"])
        self.assertNotIn(SPEC, str(preview))
        self.factory.assert_not_called()
        state = await (await self.client.get("/api/state")).json()
        self.assertTrue(state["needs_import"])
        blocked = await self.client.post("/api/debate", headers=self.headers)
        self.assertEqual(409, blocked.status)
        for consent in (False, None, "true", 1):
            response = await self.client.post("/api/import/confirm",
                json={"preview_id": preview["preview_id"], "allow_copilot": consent},
                headers=self.headers)
            self.assertEqual(400, response.status)
        self.factory.assert_not_called()
        response = await self.client.post("/api/import/confirm",
            json={"preview_id": preview["preview_id"], "allow_copilot": True},
            headers=self.headers)
        self.assertEqual(200, response.status)
        state = await (await self.client.get("/api/state")).json()
        self.assertEqual(SPEC, state["spec"]["markdown"])
        self.assertEqual("12345", state["source"]["page_id"])
        self.assertFalse(state["publishing_available"])
        self.provider.__aenter__.assert_awaited_once()

    async def test_invalid_or_failed_import_keeps_opening_screen_and_backend_stopped(self):
        for body in ([], {"url": 42}, {"url": "http://localhost/private"}):
            response = await self.client.post("/api/import/preview", json=body,
                                             headers=self.headers)
            self.assertEqual(400, response.status)
        with patch("bt_mvp.gui.fetch_page",
                   side_effect=ConfluenceReadError("Confluence page read failed")):
            response = await self.client.post("/api/import/preview",
                json={"url": self.url}, headers=self.headers)
        self.assertEqual(400, response.status)
        self.assertIn("Confluence", (await response.json())["error"])
        state = await (await self.client.get("/api/state")).json()
        self.assertTrue(state["needs_import"])
        self.factory.assert_not_called()

    async def test_preview_cannot_be_reused_or_replace_a_running_review(self):
        old = await self.preview()
        current = await self.preview()
        stale = await self.client.post("/api/import/confirm",
            json={"preview_id": old["preview_id"], "allow_copilot": True},
            headers=self.headers)
        self.assertEqual(409, stale.status)
        responses = await asyncio.gather(*[
            self.client.post("/api/import/confirm",
                json={"preview_id": current["preview_id"], "allow_copilot": True},
                headers=self.headers) for _ in range(2)])
        self.assertEqual([200, 409], sorted(response.status for response in responses))
        before = await (await self.client.get("/api/state")).json()
        response = await self.client.post("/api/import/preview",
            json={"url": self.url}, headers=self.headers)
        self.assertEqual(409, response.status)
        after = await (await self.client.get("/api/state")).json()
        self.assertEqual(before["id"], after["id"])
        self.assertEqual(before["spec"], after["spec"])
        self.provider.__aenter__.assert_awaited_once()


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
