from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from PIL import Image

from test_mvp_rich_document import rich_page, walk


class RichMediaTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def png(self, path=None):
        path = path or self.root / "sample.png"
        Image.new("RGB", (4, 3), "red").save(path, "PNG")
        return path

    def page(self, count=1):
        return rich_page("<p>Neighbor</p>" + "".join(
            '<figure data-type="media-single"><div data-type="media" data-id="file-' +
            str(i) + '" data-alt="Diagram"></div><figcaption>Caption</figcaption></figure>'
            for i in range(count)))

    def native(self, *, change=None, download_error=False, page=None, page_changed=False):
        sample = self.png().read_bytes()
        selected_page = page or self.page()
        self.downloads = []
        self.calls = []
        def runner(args, **kwargs):
            self.calls.append((args, kwargs))
            self.assertEqual("example.atlassian.net", args[args.index("--site") + 1])
            self.assertGreater(kwargs["timeout"], 0)
            self.assertLessEqual(kwargs["timeout"], 120)
            if args[3] == "get":
                output = Path(args[args.index("--output-file") + 1])
                output.write_text(selected_page.body_html.replace(
                    "<p>", '<p data-local-id="native-generated-id">')
                    if page_changed == "generated-id" else selected_page.body_html)
                data = {"id": "12345", "title": "Design", "type": "page",
                        "metadata": {"version": {"number": 8 if page_changed is True else 7}},
                        "body": {"format": "html", "outputFile": str(output)}}
                return subprocess.CompletedProcess(args, 0, json.dumps({
                    "data": data, "request": {"urlOrId": selected_page.source_url}}), "")
            self.assertEqual(["none"], [args[args.index("--output-summary") + 1]])
            operation = args[4]
            record = {"id": "att1", "fileId": "file-0", "contentId": "12345",
                      "mediaType": "image/png", "fileSize": len(sample), "version": {"number": 2}}
            if change:
                record = change(operation, record)
            if operation == "list":
                data = {"results": record if isinstance(record, list) else [record], "_links": {}}
            elif operation == "get":
                self.assertEqual("2", args[args.index("--at-version") + 1])
                data = record
            else:
                self.downloads.append(args)
                self.assertEqual("2", args[args.index("--at-version") + 1])
                if download_error:
                    return subprocess.CompletedProcess(args, 1, "", "PRIVATE")
                Path(args[args.index("--out") + 1]).write_bytes(sample)
                data = {}
            return subprocess.CompletedProcess(args, 0, json.dumps({"data": data}), "")
        return runner

    def acquire(self, **kwargs):
        from bt_mvp.rich_document import normalize_rich_page
        from bt_mvp.rich_media import AssetStage, acquire_images
        stage = AssetStage()
        self.addCleanup(stage.discard)
        page = kwargs.pop("page", self.page())
        document = normalize_rich_page(page)
        assets = acquire_images(page, document, stage=stage, deadline=time.monotonic() + 180,
                                **kwargs)
        return stage, page, assets

    def test_verified_bytes_not_extension_determine_type(self):
        from bt_mvp.rich_media import verify_image
        path = self.png()
        mime, width, height, size, digest = verify_image(path)
        self.assertEqual(("image/png", 4, 3, len(path.read_bytes()),
                          hashlib.sha256(path.read_bytes()).hexdigest()),
                         (mime, width, height, size, digest))
        for body in (b"<html>not an image</html>", b"<svg></svg>"):
            path.write_bytes(body)
            with self.assertRaises(ValueError):
                verify_image(path)

    def test_native_image_is_pinned_verified_and_adopted_privately(self):
        from bt_mvp.rich_document import normalize_rich_page
        from bt_mvp.rich_media import verify_assets
        from bt_mvp.rich_rendering import render_rich_document, rich_model_evidence
        stage, page, assets = self.acquire(runner=self.native())
        self.assertEqual(1, len(assets))
        asset = assets[0]
        self.assertEqual(("verified", "2", "current-at-import", "metadata-only"),
                         (asset.status, asset.attachment_version, asset.source_binding,
                          asset.ai_visibility))
        target = self.root / "assets"
        created = stage.adopt(target, assets)
        self.assertEqual((target / asset.sha256,), created)
        self.assertEqual(0o700, target.stat().st_mode & 0o777)
        self.assertEqual(0o600, created[0].stat().st_mode & 0o777)
        self.assertEqual((), stage.adopt(target, assets))
        stage.discard()
        verify_assets(assets, target)
        document = normalize_rich_page(page, assets=assets)
        self.assertIn(asset.asset_id, render_rich_document(document)[0]["html"])
        self.assertIn("image contents not reviewed by AI", json.dumps(rich_model_evidence(document)))
        created[0].write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            verify_assets(assets, target)

    def test_existing_asset_with_public_permissions_is_rejected_on_adopt_and_restore(self):
        from bt_mvp.rich_media import verify_assets
        stage, _, assets = self.acquire(runner=self.native())
        root = self.root / "assets"
        stage.adopt(root, assets)
        path = root / assets[0].asset_id
        path.chmod(0o644)
        for operation in (lambda: stage.adopt(root, assets), lambda: verify_assets(assets, root)):
            with self.subTest(operation=operation):
                with self.assertRaises(ValueError):
                    operation()
        self.assertEqual(0o644, path.stat().st_mode & 0o777)

    def test_restore_rejects_non_private_asset_directory(self):
        from bt_mvp.rich_media import verify_assets
        stage, _, assets = self.acquire(runner=self.native())
        root = self.root / "assets"
        stage.adopt(root, assets)
        root.chmod(0o755)
        with self.assertRaises(ValueError):
            verify_assets(assets, root)

    def test_foreign_or_ambiguous_file_id_never_downloads(self):
        for change in (
            lambda op, r: {**r, "contentId": "foreign"},
            lambda op, r: [r, r] if op == "list" else r,
            lambda op, r: {**r, "fileId": "unrelated"},
            lambda op, r: {**r, "version": {}},
        ):
            with self.subTest(change=change):
                _, _, assets = self.acquire(runner=self.native(change=change))
                self.assertEqual(["unavailable"], [a.status for a in assets])
                self.assertEqual([], self.downloads)

    def test_metadata_drift_denial_and_malformed_envelopes_are_unavailable(self):
        for runner in (
            self.native(change=lambda op, r: {**r, "version": {"number": 3}} if op == "get" else r),
            self.native(download_error=True),
            lambda args, **kw: subprocess.CompletedProcess(args, 0, "data: YAML", ""),
            lambda args, **kw: subprocess.CompletedProcess(args, 0, '{"error":"denied","data":{}}', ""),
        ):
            _, _, assets = self.acquire(runner=runner)
            self.assertEqual("unavailable", assets[0].status)
            self.assertEqual("", assets[0].asset_id)

    def test_animation_size_pixels_and_symlinks_are_rejected(self):
        from bt_mvp.rich_media import verify_image
        path = self.root / "animation.png"
        Image.new("RGB", (2, 2), "red").save(
            path, "PNG", save_all=True, append_images=[Image.new("RGB", (2, 2), "blue")])
        with self.assertRaises(ValueError):
            verify_image(path)
        path = self.png()
        with patch("bt_mvp.rich_media.MAX_IMAGE_PIXELS", 11), self.assertRaises(ValueError):
            verify_image(path)
        with patch("bt_mvp.rich_media.MAX_IMAGE_BYTES", path.stat().st_size - 1):
            with self.assertRaises(ValueError):
                verify_image(path)
        symlink = self.root / "linked"
        symlink.symlink_to(path)
        with self.assertRaises(ValueError):
            verify_image(symlink)

    def test_inline_and_wrapped_references_do_not_duplicate_or_reparent(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_document import normalize_rich_page
        from bt_mvp.rich_rendering import render_rich_document
        page = rich_page('<p>A<span data-type="media-inline" data-media-id="file-0" '
                         'data-alt="inline"></span>B</p>' + self.page().body_html)
        document = normalize_rich_page(page)
        images = [n for n in walk(document.nodes) if n.kind == "image"]
        self.assertEqual(2, len(images))
        soup = BeautifulSoup(render_rich_document(document)[0]["html"], "html.parser")
        self.assertIsNone(soup.p.find("figure"))
        self.assertEqual(document.sections[0].text, soup.get_text())

    def test_reference_and_aggregate_deadline_bounds(self):
        from bt_mvp.rich_document import normalize_rich_page
        from bt_mvp.rich_media import AssetStage, acquire_images
        stage = AssetStage()
        self.addCleanup(stage.discard)
        page = self.page(21)
        runner = self.native()
        assets = acquire_images(page, normalize_rich_page(page), stage=stage,
                                deadline=time.monotonic() - 1, runner=runner)
        self.assertEqual(21, len(assets))
        self.assertTrue(all(a.status == "unavailable" for a in assets))
        self.assertEqual([], self.calls)

    def test_advertised_budget_rejects_before_download(self):
        for size in (8 * 1024 * 1024 + 1, -1):
            _, _, assets = self.acquire(
                runner=self.native(change=lambda op, r: {**r, "fileSize": size}))
            self.assertEqual("unavailable", assets[0].status)
            self.assertEqual([], self.downloads)

    def test_exact_and_aggregate_byte_pixel_and_reference_limits(self):
        from bt_mvp.rich_media import verify_image
        path = self.png()
        with patch("bt_mvp.rich_media.MAX_IMAGE_PIXELS", 12), patch(
                "bt_mvp.rich_media.MAX_IMAGE_BYTES", path.stat().st_size):
            self.assertEqual((4, 3), verify_image(path)[1:3])
        page = replace(self.page(21), body_html=self.page(21).body_html.replace(
            'data-id="file-', 'data-id="unused-'))
        # Twenty-one distinct locations deliberately reference the same native file.
        import re
        page = replace(page, body_html=re.sub(r'data-id="unused-[0-9]+"',
                                              'data-id="file-0"', page.body_html))
        _, _, assets = self.acquire(page=page, runner=self.native(page=page))
        self.assertEqual(20, sum(a.status == "verified" for a in assets))
        self.assertEqual(20, len(self.downloads))
        for setting, exact in (("MAX_TOTAL_BYTES", path.stat().st_size * 2),
                               ("MAX_TOTAL_PIXELS", 24)):
            with self.subTest(setting=setting), patch("bt_mvp.rich_media." + setting, exact):
                _, _, assets = self.acquire(page=page, runner=self.native(page=page))
                self.assertEqual(2, sum(a.status == "verified" for a in assets))
                self.assertIn("limit", assets[2].reason.lower())

    def test_native_pagination_is_bounded_and_deadline_propagates(self):
        from bt_mvp.confluence import fetch_attachment_metadata, ConfluenceReadError
        calls = []
        def runner(args, **kw):
            calls.append((args, kw["timeout"]))
            data = {"results": [], "_links": {"next": "/api/attachments?cursor=next"}}
            if "--cursor" in args:
                self.assertEqual("next", args[args.index("--cursor") + 1])
                data = {"results": [{"id": "second-page"}], "_links": {}}
            return subprocess.CompletedProcess(args, 0, json.dumps({"data": data}), "")
        self.assertEqual(({"id": "second-page"},), fetch_attachment_metadata(
            self.page(), timeout_seconds=0.5, runner=runner))
        self.assertEqual(2, len(calls))
        self.assertTrue(all(0 < timeout <= 0.5 for _, timeout in calls))
        def loop(args, **kw):
            return subprocess.CompletedProcess(
                args, 0, json.dumps({"data": {"results": [], "_links": {
                    "next": "/api?cursor=repeated"}}}), "")
        with self.assertRaises(ConfluenceReadError):
            fetch_attachment_metadata(self.page(), runner=loop)

    def test_owner_figure_display_width_is_not_intrinsic_raster_width(self):
        from bt_mvp.rich_document import normalize_rich_page
        document = normalize_rich_page(rich_page(
            '<figure data-type="media-single" data-width="50" data-width-type="percentage">'
            '<div data-type="media" data-id="file-0" data-width="1200"></div></figure>'))
        self.assertEqual("50", dict(document.nodes[0].attrs).get("view.width_percent"))
        self.assertNotIn("view.width_px", dict(document.nodes[0].attrs))

    def test_unproven_historical_binding_cannot_be_forged_in_manifest(self):
        from bt_mvp.rich_document import normalize_rich_page
        _, page, assets = self.acquire(runner=self.native())
        with self.assertRaisesRegex(ValueError, "binding"):
            normalize_rich_page(page, assets=(replace(assets[0], source_binding="page-version"),))

    def test_page_change_during_acquisition_invalidates_verified_image(self):
        stage, _, assets = self.acquire(runner=self.native(page_changed=True))
        self.assertEqual("unavailable", assets[0].status)
        self.assertIn("page", assets[0].reason.lower())
        self.assertEqual("", assets[0].asset_id)
        root = self.root / "not-adopted"
        self.assertEqual((), stage.adopt(root, assets))
        self.assertEqual([], list(root.iterdir()))

    def test_native_generated_export_ids_do_not_invalidate_same_published_version(self):
        _, _, assets = self.acquire(runner=self.native(page_changed="generated-id"))
        self.assertEqual("verified", assets[0].status)
