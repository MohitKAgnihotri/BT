import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from bt_mvp.confluence import (
    ConfluenceDraft,
    apply_native_edits,
    fetch_draft,
    fetch_page,
    fetch_space_instructions,
)
from bt_mvp.publishing import Publisher, PublishConflict, PublishUnsupported, bind_source
from bt_mvp.workspace import Workspace


URL = "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design"
MD = "# Goals\n\nBuild it.\n"
HTML = '<h1 data-local-id="000000000001">Goals</h1><p data-local-id="000000000002">Build it.</p>'


class NativeFixture:
    def __init__(self):
        self.html = HTML
        self.version = "7"
        self.token = "snapshot"
        self.draft_html = None
        self.writes = []
        self.timeout = False
        self.corrupt = False
        self.draft_metadata = None

    def fetch(self, url, *, draft=True):
        metadata = {"hasSpaceInstructions": False, "publication_state": {
            "title": "Design", "status": "current", "spaceId": "42", "metadata": {}}}
        return ConfluenceDraft("12345", URL, self.version, self.token if draft else "",
                               self.draft_html or self.html if draft else self.html,
                               self.draft_metadata if draft and self.draft_metadata is not None
                               else metadata)

    def instructions(self, draft):
        return ""

    def apply(self, draft, edits):
        from bs4 import BeautifulSoup
        self.writes.append(copy.deepcopy(edits))
        soup = BeautifulSoup(self.html, "html.parser")
        for edit in edits:
            target = soup.find(attrs={"data-local-id": edit.get("localId")})
            value = BeautifulSoup(edit.get("value", ""), "html.parser")
            if edit["name"] == "replaceNode":
                target.replace_with(value)
            elif edit["name"] == "deleteNode":
                target.decompose()
            elif edit["name"] == "insertNodeBefore":
                target.insert_before(value)
            else:
                soup.append(value)
        self.html = str(soup)
        if self.corrupt:
            self.html += "<p>Unexpected change</p>"
        self.version = "8"
        if self.timeout:
            raise TimeoutError("do not expose native output")
        return {"ok": True}


class PublishingTests(unittest.IsolatedAsyncioTestCase):
    async def test_text_only_source_cannot_publish_even_with_a_binding_and_accept_decision(self):
        self.workspace.source.update(text_only=True, lost_features=["media"])
        self.assertFalse(self.workspace.snapshot()["publishing_available"])
        with self.assertRaises(PublishUnsupported):
            await self.publisher.prepare(self.workspace)
        self.assertEqual([], self.native.writes)

    def setUp(self):
        self.native = NativeFixture()
        self.clock = 100
        self.publisher = Publisher(adapter=self.native, clock=lambda: self.clock)
        self.workspace = Workspace(None, title="Design", markdown=MD,
                                   source={"url": URL, "page_id": "12345", "version": "7"},
                                   roles={})
        bind_source(self.workspace, self.native.fetch(URL, draft=False))
        self.workspace.edit_spec(MD.replace("Build it.", "Build safely."), "fix")
        self.workspace.record_decision("accept", "Reviewed")

    async def test_confirmation_only_writes_once_and_persists_verified_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            self.workspace.store_path = str(Path(directory, "workspace.json"))
            prepared = await self.publisher.prepare(self.workspace)
            self.assertEqual([], self.native.writes)
            self.assertNotIn("snapshot", json.dumps(prepared))
            receipt = await self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
            self.assertEqual("verified", receipt["status"])
            self.assertEqual("8", self.workspace.source_binding["version"])
            self.assertEqual("replaceNode", self.native.writes[0][0]["name"])
            self.assertNotIn("source_binding", self.workspace.snapshot())
            restored = Workspace.restore(None, self.workspace.store_path, roles={})
            self.assertEqual(receipt, restored.publish_receipt)
            self.assertEqual(self.workspace.source_binding, restored.source_binding)
            with self.assertRaises(PublishConflict):
                await self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
            self.assertTrue((await self.publisher.prepare(self.workspace))["noop"])
            self.assertEqual(1, len(self.native.writes))

    async def test_current_accept_and_bound_source_required(self):
        for change in ("decision", "stale", "local", "legacy"):
            with self.subTest(change=change):
                workspace = copy.copy(self.workspace)
                if change == "decision":
                    workspace.decision = None
                elif change == "stale":
                    workspace.edit_spec(workspace.spec.markdown + "\nChanged\n")
                elif change == "local":
                    workspace.source = {"demo": True}
                else:
                    workspace.source_binding = None
                with self.assertRaises((PublishConflict, PublishUnsupported)):
                    await self.publisher.prepare(workspace)
        self.assertEqual([], self.native.writes)

    async def test_remote_drift_unrelated_draft_and_missing_token_block(self):
        for version, html, token in (
            ("9", None, "snapshot"), ("7", HTML + "<p>Draft</p>", "snapshot"), ("7", None, "")
        ):
            self.native.version, self.native.draft_html, self.native.token = version, html, token
            with self.assertRaises((PublishConflict, PublishUnsupported)):
                await self.publisher.prepare(self.workspace)
        self.assertEqual([], self.native.writes)

    async def test_expired_local_remote_and_decision_changes_invalidate(self):
        for change in ("expired", "local", "remote", "decision"):
            with self.subTest(change=change):
                prepared = await self.publisher.prepare(self.workspace)
                if change == "expired":
                    self.clock += 301
                elif change == "local":
                    self.workspace.title += " changed"
                elif change == "remote":
                    self.native.token += "changed"
                else:
                    self.workspace.record_decision("accept", "Different rationale")
                with self.assertRaises(PublishConflict):
                    await self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
        self.assertEqual([], self.native.writes)

    async def test_concurrent_confirmation_cannot_double_write(self):
        prepared = await self.publisher.prepare(self.workspace)
        outcomes = await asyncio.gather(*[
            self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
            for _ in range(2)], return_exceptions=True)
        self.assertEqual(1, len(self.native.writes))
        self.assertEqual(1, sum(isinstance(x, PublishConflict) for x in outcomes))

    async def test_unknown_write_reconciles_read_only_and_corrupt_readback_stays_unknown(self):
        self.native.timeout = True
        prepared = await self.publisher.prepare(self.workspace)
        receipt = await self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
        self.assertEqual("verified", receipt["status"])
        self.assertEqual(1, len(self.native.writes))
        self.setUp()
        self.native.corrupt = True
        prepared = await self.publisher.prepare(self.workspace)
        receipt = await self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
        self.assertEqual("unknown", receipt["status"])
        self.assertEqual("7", self.workspace.source_binding["version"])
        with self.assertRaises(PublishConflict):
            await self.publisher.prepare(self.workspace)

    async def test_opaque_nodes_preserved_but_changes_and_ambiguous_ids_refused(self):
        for html in (
            HTML.replace("Build it.</p>", 'Build it.</p><div data-extension-key="macro">Opaque</div>'),
            HTML.replace("<p ", '<p data-annotations="protected" '),
            HTML.replace("000000000002", "000000000001"),
        ):
            self.native.version = "7"
            self.native.html = html
            workspace = Workspace(None, title="Design", markdown=MD + (
                "\nOpaque\n" if "macro" in html else ""), source=self.workspace.source, roles={})
            bind_source(workspace, self.native.fetch(URL, draft=False))
            workspace.edit_spec(workspace.spec.markdown.replace("Build it.", "Changed."))
            workspace.record_decision("accept", "Reviewed")
            if "macro" in html:
                prepared = await self.publisher.prepare(workspace)
                receipt = await self.publisher.confirm(workspace, prepared["preparation_id"], "human")
                self.assertEqual("verified", receipt["status"])
                self.assertIn('data-extension-key="macro"', self.native.html)
            else:
                with self.assertRaises(PublishUnsupported):
                    await self.publisher.prepare(workspace)

    async def test_source_instructions_require_manual_review_and_are_not_ignored(self):
        self.native.instructions = lambda draft: "Use the approved template."
        with self.assertRaisesRegex(PublishUnsupported, "instructions"):
            await self.publisher.prepare(self.workspace)
        self.assertEqual([], self.native.writes)

    async def test_unrelated_draft_metadata_and_missing_metadata_are_refused(self):
        for metadata in (
            {"hasSpaceInstructions": False, "publication_state": {
                "title": "Another person's title", "status": "current",
                "spaceId": "42", "metadata": {}}},
            {"hasSpaceInstructions": False},
        ):
            self.native.draft_metadata = metadata
            with self.assertRaises((PublishUnsupported, PublishConflict)):
                await self.publisher.prepare(self.workspace)
        self.assertEqual([], self.native.writes)

    async def test_changed_space_instructions_invalidate_confirmation(self):
        prepared = await self.publisher.prepare(self.workspace)
        self.native.instructions = lambda draft: "New mandatory template."
        with self.assertRaises((PublishUnsupported, PublishConflict)):
            await self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
        self.assertEqual([], self.native.writes)

    async def test_native_draft_title_difference_blocks_publication(self):
        def runner(args, **kwargs):
            output = Path(args[args.index("--output-file") + 1])
            output.write_text(HTML)
            data = {"id": "12345", "externalUrl": URL, "type": "page",
                    "title": "Unpublished title" if "--draft" in args else "Design",
                    "status": "current", "spaceId": "42", "snapshotToken": "snapshot",
                    "version": 7, "metadata": {"hasSpaceInstructions": False},
                    "body": {"format": "html", "lossyConversion": False,
                             "outputFile": str(output)}}
            return subprocess.CompletedProcess(args, 0, json.dumps({"data": data}), "")

        self.native.fetch = lambda url, *, draft=True: fetch_draft(
            url, draft=draft, runner=runner)
        workspace = Workspace(None, title="Design", markdown=MD,
                              source=self.workspace.source, roles={})
        bind_source(workspace, self.native.fetch(URL, draft=False))
        workspace.edit_spec(MD.replace("Build it.", "Build safely."))
        workspace.record_decision("accept", "Reviewed")
        with self.assertRaises(PublishConflict):
            await self.publisher.prepare(workspace)
        self.assertEqual([], self.native.writes)

    async def test_unsupported_new_media_cannot_be_silently_flattened(self):
        self.workspace.edit_spec(MD + "\n![Architecture](https://example.com/image.png)\n")
        self.workspace.record_decision("accept", "Reviewed")
        with self.assertRaises(PublishUnsupported):
            await self.publisher.prepare(self.workspace)
        self.assertEqual([], self.native.writes)

    async def test_import_requires_matching_versions(self):
        self.native.version = "8"
        with self.assertRaises(PublishConflict):
            bind_source(self.workspace, self.native.fetch(URL, draft=False))

    async def test_insertion_deletion_and_formatting_preserve_neighbors(self):
        for markdown in ("# Goals\n\n**Build it.**\n\nMore.\n",
                         "# Goals\n", "Intro.\n\n# Goals\n\nBuild it.\n"):
            self.setUp()
            self.workspace.edit_spec(markdown)
            self.workspace.record_decision("accept", "Reviewed")
            prepared = await self.publisher.prepare(self.workspace)
            receipt = await self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
            self.assertEqual("verified", receipt["status"])

    async def test_edits_during_write_do_not_become_published_baseline(self):
        original_apply = self.native.apply

        def mutate(draft, edits):
            self.workspace.edit_spec("# Goals\n\nNew local edit after confirmation.\n")
            return original_apply(draft, edits)

        self.native.apply = mutate
        prepared = await self.publisher.prepare(self.workspace)
        receipt = await self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
        self.assertEqual("verified", receipt["status"])
        self.assertEqual("# Goals\n\nBuild safely.\n", self.workspace.source_binding["markdown"])
        self.assertIn("New local edit", self.workspace.spec.markdown)

    async def test_write_rejection_without_remote_change_is_unknown_and_never_retried(self):
        def reject(draft, edits):
            self.native.writes.append(edits)
            raise ValueError("stale snapshot or request rejected")

        self.native.apply = reject
        prepared = await self.publisher.prepare(self.workspace)
        receipt = await self.publisher.confirm(self.workspace, prepared["preparation_id"], "human")
        self.assertEqual("unknown", receipt["status"])
        with self.assertRaises(PublishConflict):
            await self.publisher.prepare(self.workspace)
        self.assertEqual(1, len(self.native.writes))


class NativePublishingAdapterTests(unittest.TestCase):
    def test_real_native_helpers_require_approval_before_spawn(self):
        draft = ConfluenceDraft(
            "12345", URL, "7", "snapshot", HTML,
            {"spaceId": "42", "hasSpaceInstructions": True},
        )
        operations = (
            ("draft", lambda: fetch_draft(URL)),
            ("instructions", lambda: fetch_space_instructions(draft)),
            ("write", lambda: apply_native_edits(
                draft, [{"name": "deleteNode", "localId": "000000000002"}]
            )),
        )
        with tempfile.TemporaryDirectory() as directory:
            malformed_manifest = Path(directory) / "manifest.json"
            malformed_manifest.write_text('{"private": "manifest contents"', encoding="utf-8")
            for operation_name, operation in operations:
                for value in (None, str(malformed_manifest)):
                    with self.subTest(operation=operation_name,
                                      manifest="absent" if value is None else "malformed"):
                        with patch.dict(os.environ, {}, clear=False):
                            if value is None:
                                os.environ.pop("BT_NATIVE_EXECUTABLES", None)
                            else:
                                os.environ["BT_NATIVE_EXECUTABLES"] = value
                            with patch(
                                "subprocess.Popen",
                                side_effect=OSError("test spawn should not be reached"),
                            ) as process:
                                with self.assertRaises(ValueError) as raised:
                                    operation()

                        self.assertIn("BT_NATIVE_EXECUTABLES", str(raised.exception))
                        self.assertIsNotNone(raised.exception.__cause__)
                        self.assertNotIn("private", str(raised.exception))
                        process.assert_not_called()

    def test_approved_default_runner_uses_configured_absolute_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "twg"
            executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            executable.chmod(0o755)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "schema_version": 1,
                "executables": {
                    "twg": {
                        "path": str(executable),
                        "sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
                        "version": "test-version",
                        "source": "synthetic test artifact",
                        "license_review": "approved",
                        "approved": True,
                    }
                },
            }), encoding="utf-8")
            payload = json.dumps({
                "data": {
                    "id": "12345",
                    "externalUrl": URL,
                    "title": "Design",
                    "type": "page",
                    "body": {
                        "format": "md",
                        "value": "# Design",
                        "lossyConversion": False,
                        "lostFeatures": [],
                    },
                }
            })
            with patch.dict(os.environ, {"BT_NATIVE_EXECUTABLES": str(manifest)}), patch(
                "bt_mvp.confluence.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0, payload, ""),
            ) as real_runner:
                page = fetch_page(URL)

            self.assertEqual("12345", page.page_id)
            self.assertEqual(str(executable), real_runner.call_args.args[0][0])

    def test_private_bodies_and_edit_files_cleaned_and_draft_required(self):
        files = []

        def runner(args, **kwargs):
            self.assertFalse(kwargs["shell"])
            if "get" in args:
                self.assertIn("--draft", args)
                path = Path(args[args.index("--output-file") + 1])
                files.append(path)
                path.write_text(HTML)
                data = {"id": "12345", "externalUrl": URL, "type": "page",
                        "title": "Design", "status": "current", "spaceId": "42",
                        "snapshotToken": "snapshot", "metadata": {"version": {"number": 7}},
                        "body": {"format": "html", "outputFile": str(path),
                                 "lossyConversion": False}}
                return subprocess.CompletedProcess(args, 0, json.dumps({"data": data}), "")
            path = Path(args[args.index("--edits-file") + 1])
            files.append(path)
            self.assertEqual([{"name": "deleteNode", "localId": "000000000002"}],
                             json.loads(path.read_text()))
            self.assertNotIn("--draft", args)
            self.assertIn("--ack-body-formats", args)
            return subprocess.CompletedProcess(args, 0, '{"data":{"id":"12345"}}', "")

        draft = fetch_draft(URL, runner=runner)
        apply_native_edits(draft, [{"name": "deleteNode", "localId": "000000000002"}], runner=runner)
        self.assertTrue(all(not path.exists() for path in files))

    def test_malformed_lossy_and_unrequested_file_are_refused_and_cleaned(self):
        for malformed in ("lossy", "file", "identity", "token"):
            paths = []

            def runner(args, **kwargs):
                path = Path(args[args.index("--output-file") + 1])
                paths.append(path)
                path.write_text(HTML)
                data = {"id": "12345", "externalUrl": URL, "type": "page",
                        "snapshotToken": "snapshot", "version": 7,
                        "metadata": {}, "body": {"format": "html", "value": HTML,
                                                 "lossyConversion": False}}
                if malformed == "lossy":
                    data["body"]["lossyConversion"] = True
                elif malformed == "file":
                    data["body"]["outputFile"] = "/etc/passwd"
                elif malformed == "identity":
                    data["id"] = "999"
                else:
                    del data["snapshotToken"]
                return subprocess.CompletedProcess(args, 0, json.dumps({"data": data}), "")

            with self.assertRaises(ValueError):
                fetch_draft(URL, runner=runner)
            self.assertTrue(all(not path.exists() for path in paths))
