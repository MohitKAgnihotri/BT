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

    def select_quote(self):
        self.page.evaluate("""() => {
          const text = document.querySelector('#document .spec-section p').firstChild;
          const range = document.createRange();
          range.setStart(text, 9); range.setEnd(text, 11);
          const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
          document.dispatchEvent(new Event('mouseup'));
        }""")

    def test_select_quote_comment_and_anchor_highlight(self):
        self.select_quote()
        self.page.get_by_role("button", name="Comment on selection").click()
        self.assertEqual("hi", self.page.locator("#selected-quote").inner_text())
        self.page.locator("#comment-body").fill("@risk-reviewer Explain this text")
        self.page.get_by_role("button", name="Post comment", exact=True).click()
        thread = self.page.locator(".thread").filter(has_text="Explain this text").first
        thread.wait_for()
        thread.locator(".anchor-button").click()
        self.assertTrue(self.page.locator(".anchor-highlight").count())
        self.assertNotEqual("@risk-reviewer Explain this text",
                            thread.locator(".anchor-button").inner_text())

    def test_typing_is_in_reply_thread_and_questions_need_human(self):
        self.page.locator("#comment-body").fill("@risk-reviewer Review for ownership")
        self.page.get_by_role("button", name="Post comment", exact=True).click()
        thread = self.page.locator(".thread").filter(has_text="Review for ownership").first
        thread.locator(".typing").wait_for()
        self.assertIn("risk-reviewer", thread.locator(".typing").inner_text())
        thread.get_by_role("button", name="Mark answered", exact=True).first.wait_for()
        self.page.get_by_role("button", name="Needs you", exact=False).click()
        thread.get_by_role("button", name="Mark answered", exact=True).first.click()
        thread.wait_for(state="hidden")

    def test_resolve_filter_outdated_and_no_native_dialogs(self):
        self.select_quote()
        self.page.get_by_role("button", name="Comment on selection").click()
        self.page.locator("#comment-body").fill("Anchored note")
        self.page.get_by_role("button", name="Post comment", exact=True).click()
        thread = self.page.locator(".thread").filter(has_text="Anchored note").first
        thread.get_by_role("button", name="Resolve", exact=True).click()
        self.page.get_by_role("button", name="Resolved", exact=False).click()
        self.page.locator(".thread").filter(has_text="Anchored note").first.wait_for()
        self.page.get_by_role("button", name="Edit spec", exact=True).click()
        editor = self.page.locator("#spec-editor")
        editor.fill(editor.input_value().replace("Build it.", "Changed by human."))
        self.page.get_by_role("button", name="Save version", exact=True).click()
        self.page.get_by_role("button", name="Outdated", exact=False).click()
        self.page.locator(".thread.outdated").filter(has_text="Anchored note").first.wait_for()
        self.assertEqual([], self.dialogs)

    def test_stale_save_retains_draft_and_sse_does_not_replace_it(self):
        self.page.get_by_role("button", name="Edit spec", exact=True).click()
        editor = self.page.locator("#spec-editor")
        editor.fill(editor.input_value() + "\nMy unsaved draft\n")
        other = self.context.new_page()
        other.goto(self.url)
        other.locator("#document .spec-section").first.wait_for()
        other.get_by_role("button", name="Edit spec", exact=True).click()
        second = other.locator("#spec-editor")
        second.fill(second.input_value() + "\nOther saved version\n")
        other.get_by_role("button", name="Save version", exact=True).click()
        self.page.wait_for_function("document.querySelector('#spec-version').textContent !== 'v1'")
        self.assertIn("My unsaved draft", editor.input_value())
        self.page.get_by_role("button", name="Save version", exact=True).click()
        self.page.locator("#error").filter(has_text="spec has changed").wait_for()
        self.assertIn("My unsaved draft", editor.input_value())
