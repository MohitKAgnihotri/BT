import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


class WorkspaceBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.process = subprocess.Popen(
            [sys.executable, "-m", "tests.fixtures.workspace_browser_server",
             cls.scratch.name], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True)
        ready = Path(cls.scratch.name) / "ready"
        for _ in range(200):
            if ready.exists():
                break
            if cls.process.poll() is not None:
                raise RuntimeError(cls.process.communicate()[1])
            time.sleep(0.05)
        else:
            cls.process.terminate()
            cls.process.wait(timeout=10)
            raise RuntimeError("browser fixture did not become ready")
        cls.url = ready.read_text()
        with urlopen(cls.url, timeout=5) as response:
            assert response.status == 200
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.process.terminate()
        cls.process.communicate(timeout=10)
        cls.scratch.cleanup()

    def setUp(self):
        self.context = self.browser.new_context()
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.dialogs = []
        self.page.on("dialog", lambda dialog: (self.dialogs.append(dialog.type), dialog.dismiss()))
        self.page.goto(self.url)
        self.page.locator("#document .spec-section").first.wait_for()

    def test_rendered_read_mode_and_edit_cancel_save(self):
        page = self.page
        self.assertTrue(page.locator("#document h1").count())
        self.assertFalse(page.locator("#spec-editor").is_visible())
        page.get_by_role("button", name="Edit spec", exact=True).click()
        before = page.locator("#spec-editor").input_value()
        page.locator("#spec-editor").fill(before + "\nUnsaved.\n")
        page.get_by_role("button", name="Cancel edit", exact=True).click()
        page.get_by_role("button", name="Edit spec", exact=True).click()
        self.assertEqual(before, page.locator("#spec-editor").input_value())
        page.locator("#spec-editor").fill(before + "\nSaved.\n")
        page.locator("#version-note").fill("Browser save")
        page.get_by_role("button", name="Save version", exact=True).click()
        page.wait_for_function("document.querySelector('#document').textContent.includes('Saved.')")
        self.assertEqual([], self.dialogs)

    def test_no_external_content_requests(self):
        requests = []
        self.page.on("request", lambda r: requests.append(r.url))
        self.page.reload()
        self.page.locator("#document .spec-section").first.wait_for()
        self.assertTrue(all(url.startswith(self.url) for url in requests), requests)
