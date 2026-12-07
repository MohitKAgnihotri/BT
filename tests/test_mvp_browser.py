import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


class WorkspaceBrowserTests(unittest.TestCase):
    def open_fidelity(self):
        page = self.page
        page.get_by_label("Confluence page URL", exact=True).fill(
            "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Fidelity")
        page.get_by_label("Review mode", exact=True).select_option("rich")
        page.locator("#retrieve-images").check()
        page.get_by_role("button", name="Open review", exact=True).click()
        expect(page.locator("#import-preview")).to_be_visible()
        page.locator("#allow-copilot").check()
        page.locator("#accept-rich-review").check()
        page.get_by_role("button", name="Start review", exact=True).click()
        page.locator("#document .rich-columns").wait_for()
        page.wait_for_function(
            "() => [...document.querySelectorAll('#document img')].every(i => i.complete && i.naturalWidth)")
        return page.request.get(self.url + "api/state").json()

    def test_import_fidelity_table_focus_overlay_and_invalid_anchor_do_not_change_source(self):
        state = self.open_fidelity()
        page = self.page
        section = next(s for s in state["document"]["sections"] if "Wide" * 30 in s["text"])
        start = section["text"].index("Wide" * 30) + 29 * 4
        anchor = {"version": 1, "section_id": section["id"], "section_digest": section["digest"],
                  "quote": "Wide", "start": start, "end": start + 4}
        before = page.locator("#document").text_content()
        page.set_viewport_size({"width": 390, "height": 650})
        page.evaluate("""async anchor => {
          window.Highlight = undefined;
          const {focusAnchor} = await import('/static/document.js'); focusAnchor(anchor);
        }""", anchor)
        expect(page.locator(".source-range-overlay").first).to_be_visible()
        self.assertGreater(page.locator(f'[data-section="{section["id"]}"]').evaluate(
            "el => el.scrollLeft"), 0)
        self.assertEqual(before, page.locator("#document").text_content())
        anchor["quote"] = "not the same"
        self.assertFalse(page.evaluate("""async anchor =>
          (await import('/static/document.js')).focusAnchor(anchor)""", anchor))
        expect(page.locator("#error")).to_contain_text("invalid source quote")
        self.assertEqual(0, page.locator(".source-range-overlay").count())

    def test_import_fidelity_table_layout_values_have_visible_effect(self):
        self.open_fidelity()
        page = self.page
        centered = page.locator(".rich-table-center")
        center = centered.evaluate("""el => {
          const box = el.getBoundingClientRect(), parent = el.parentElement.getBoundingClientRect();
          return Math.abs((box.left + box.right) / 2 - (parent.left + parent.right) / 2);
        }""")
        self.assertLess(center, 2)
        self.assertGreater(page.locator(".rich-table-wide").evaluate("el => el.offsetWidth"), 900)
        full = page.locator(".rich-table-full-width").evaluate(
            "el => el.offsetWidth / (el.parentElement.clientWidth - 40)")
        self.assertGreater(full, 0.95)

    def test_import_fidelity_blob_urls_are_owned_and_released_without_external_requests(self):
        requests = []
        self.page.on("request", lambda request: requests.append(request.url))
        self.page.evaluate("""() => {
          const revoke = URL.revokeObjectURL;
          window.revoked = [];
          URL.revokeObjectURL = url => { window.revoked.push(url); revoke.call(URL, url); };
        }""")
        self.open_fidelity()
        urls = self.page.locator("#document img").evaluate_all("els => els.map(el => el.src)")
        self.assertTrue(all(url.startswith("blob:" + self.url.rstrip("/")) for url in urls))
        self.page.evaluate("() => dispatchEvent(new Event('pagehide'))")
        self.assertEqual(set(urls), set(self.page.evaluate("window.revoked")))
        self.assertTrue(all(url.startswith(self.url) or url.startswith("blob:" + self.url.rstrip("/"))
                            for url in requests), requests)

    def focus_quote(self, state, quote, start):
        section = next(s for s in state["document"]["sections"] if s["heading"] == "Fidelity")
        anchor = {"version": 1, "section_id": section["id"], "section_digest": section["digest"],
                  "quote": quote, "start": start, "end": start + len(quote)}
        self.page.evaluate("""async anchor => {
          const {focusAnchor} = await import('/static/document.js'); focusAnchor(anchor);
        }""", anchor)
        return anchor

    def test_import_fidelity_repeated_unicode_quote_focus_is_exact_after_image_load(self):
        state = self.open_fidelity()
        section = next(s for s in state["document"]["sections"] if s["heading"] == "Fidelity")
        literal = "Fidelity😀 A quoted phrase / A quoted phrase 😀."
        self.assertTrue(section["text"].startswith(literal))
        quote = "quoted phrase 😀"
        start = literal.index(quote)
        self.focus_quote(state, quote, start)
        actual = self.page.evaluate("""() => {
          const range = [...CSS.highlights.get('bt-source')][0];
          const section = range.startContainer.parentElement.closest('.spec-section');
          const prefix = range.cloneRange(); prefix.selectNodeContents(section);
          prefix.setEnd(range.startContainer, range.startOffset);
          return {text: range.toString(), start: Array.from(prefix.toString()).length};
        }""")
        self.assertEqual({"text": quote, "start": start}, actual)
        before = self.page.locator("#document").text_content()
        self.page.set_viewport_size({"width": 390, "height": 650})
        self.page.emulate_media(color_scheme="dark")
        self.assertEqual("rgb(255, 255, 255)", self.page.locator(".rich-v2").first.evaluate(
            "el => getComputedStyle(el).backgroundColor"))
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 390)
        self.assertEqual(before, self.page.locator("#document").text_content())
        self.assertEqual(quote, self.page.evaluate(
            "() => [...CSS.highlights.get('bt-source')][0].toString()"))

    def test_import_fidelity_focus_opens_nested_expand_without_changing_text(self):
        state = self.open_fidelity()
        section = next(s for s in state["document"]["sections"] if s["heading"] == "Fidelity")
        self.page.locator("#document details").evaluate_all("els => els.forEach(el => el.open = false)")
        before = self.page.locator("#document").text_content()
        self.focus_quote(state, "Deep quoted phrase", section["text"].index("Deep quoted phrase"))
        self.assertTrue(self.page.locator("#document details").evaluate_all("els => els.every(el => el.open)"))
        self.assertEqual(before, self.page.locator("#document").text_content())
        self.page.keyboard.press("Escape")
        self.assertFalse(self.page.evaluate("() => CSS.highlights.has('bt-source')"))

    def test_import_fidelity_inline_media_keeps_paragraph_text_order_and_zoom_is_accessible(self):
        state = self.open_fidelity()
        page = self.page
        paragraph = page.locator("#document p").filter(has_text="Before ")
        expected = ("Before Image: inline diagram; browser-image. "
                    "Visible to people; image contents not reviewed by AI. after.")
        self.assertEqual(expected, paragraph.text_content())
        self.assertEqual(1, paragraph.count())
        self.assertEqual(0, paragraph.locator("figure").count())
        centered_image = page.locator("#document figure.rich-image").filter(has_text="Block diagram")
        self.assertLess(centered_image.evaluate("""el => {
          const box = el.getBoundingClientRect(), parent = el.parentElement.getBoundingClientRect();
          return Math.abs((box.left + box.right) / 2 - (parent.left + parent.right) / 2);
        }"""), 2)
        image = paragraph.locator("img")
        image.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("dialog")).to_be_visible()
        expect(page.get_by_role("dialog")).to_contain_text("image contents not reviewed by AI")
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).not_to_be_visible()
        expect(image).to_be_focused()
        for section in state["document"]["rendered"]:
            self.assertEqual(section["text"],
                             page.locator(f'[data-section="{section["section_id"]}"]').text_content())

    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.process = subprocess.Popen(
            [sys.executable, "-m", "tests.fixtures.workspace_browser_server",
             self.scratch.name] + (["--publish-fixture"] if
                  self._testMethodName.startswith("test_publish_") else []) +
                  (["--import-fixture"] if self._testMethodName.startswith("test_import_") else []),
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True)
        self.addCleanup(self.stop_server)
        ready = Path(self.scratch.name) / "ready"
        for _ in range(200):
            if ready.exists():
                break
            if self.process.poll() is not None:
                raise RuntimeError(self.process.communicate()[1])
            time.sleep(0.05)
        else:
            raise RuntimeError("browser fixture did not become ready")
        self.url = ready.read_text()
        with urlopen(self.url, timeout=5) as response:
            assert response.status == 200
        self.context = self.browser.new_context()
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.browser_errors = []
        self.page.on("pageerror", lambda error: self.browser_errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], self.browser_errors))
        self.dialogs = []
        self.page.on("dialog", lambda dialog: (self.dialogs.append(dialog.type), dialog.dismiss()))
        self.page.goto(self.url)
        if not self._testMethodName.startswith("test_import_"):
            self.page.locator("#document .spec-section").first.wait_for()

    def test_import_previews_then_requires_consent_before_opening_review(self):
        page = self.page
        expect(page.get_by_label("Confluence page URL", exact=True)).to_be_visible()
        page.get_by_label("Confluence page URL", exact=True).fill(
            "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design")
        page.get_by_role("button", name="Open review", exact=True).click()
        expect(page.locator("#import-preview")).to_contain_text("Imported design")
        self.assertTrue(page.request.get(self.url + "api/state").json()["needs_import"])
        page.get_by_role("button", name="Start review", exact=True).click()
        self.assertTrue(page.request.get(self.url + "api/state").json()["needs_import"])
        page.get_by_label("Allow Copilot to process this page and review discussion").check()
        page.get_by_role("button", name="Start review", exact=True).click()
        expect(page.locator("#document")).to_contain_text("Build it.")
        expect(page.locator("#title")).to_have_text("Imported design")
        self.assertFalse(page.locator("#open-page").is_visible())
        expect(page.locator(".message").first).to_be_visible()
        page.reload()
        expect(page.locator("#document")).to_contain_text("Build it.")
        self.assertFalse(page.locator("#open-page").is_visible())
        self.assertEqual([], self.dialogs)

    def test_import_rich_review_preserves_tables_quotes_coverage_and_readonly_controls(self):
        page = self.page
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        page.get_by_label("Confluence page URL", exact=True).fill(
            "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Rich")
        page.get_by_label("Review mode", exact=True).select_option("rich")
        page.get_by_role("button", name="Open review", exact=True).click()
        expect(page.locator("#rich-coverage")).to_contain_text("unavailable")
        expect(page.locator("#rich-coverage")).to_contain_text("unknown")
        consent = page.locator("#allow-copilot")
        acknowledgment = page.locator("#accept-rich-review")
        expect(consent).not_to_be_checked()
        expect(acknowledgment).not_to_be_checked()
        consent.check()
        page.get_by_role("button", name="Start review", exact=True).click()
        self.assertTrue(page.request.get(self.url + "api/state").json()["needs_import"])
        acknowledgment.check()
        page.get_by_label("Review mode", exact=True).select_option("markdown")
        expect(page.locator("#import-preview")).not_to_be_visible()
        page.get_by_label("Review mode", exact=True).select_option("rich")
        page.get_by_role("button", name="Open review", exact=True).click()
        expect(acknowledgment).not_to_be_checked()
        consent.check()
        acknowledgment.check()
        page.get_by_role("button", name="Start review", exact=True).click()
        expect(page.locator("#document")).to_contain_text("Legacy cell")
        expect(page.locator("#document")).to_contain_text("Nested cell")
        expect(page.locator("#document")).to_contain_text("Do not deploy.")
        inline = page.locator("#document p").filter(has_text="A normal inline word.").locator("span")
        self.assertEqual("inline", inline.evaluate("el => getComputedStyle(el).display"))
        expect(page.locator("#source-warning")).to_contain_text("Rich read-only")
        expect(page.locator("#edit-toggle")).to_be_disabled()
        expect(page.locator("#publish-toggle")).to_be_disabled()
        self.assertEqual(0, page.locator("#document img, #document iframe, #document input, #document script").count())
        self.assertEqual("2", page.locator("#document th").first.get_attribute("colspan"))
        snapshot = page.request.get(self.url + "api/state").json()
        for section in snapshot["document"]["rendered"]:
            self.assertEqual(section["text"], page.locator(
                f'[data-section="{section["section_id"]}"]').text_content())
        page.evaluate("""() => {
          const text = [...document.querySelectorAll('#document td')]
            .find(el => el.textContent === '😀 cell cell').firstChild;
          const range = document.createRange();
          range.setStart(text, 3); range.setEnd(text, 7);
          const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
          document.dispatchEvent(new Event('mouseup'));
        }""")
        page.get_by_role("button", name="Comment on selection").click()
        expect(page.locator("#selected-quote")).to_have_text("cell")
        page.locator("#comment-body").fill("Rich cell note")
        page.get_by_role("button", name="Post comment", exact=True).click()
        expect(page.locator(".message").filter(has_text="Rich cell note")).to_be_visible()
        state = page.request.get(self.url + "api/state").json()
        thread = next(t for t in state["threads"] if t["title"] == "Rich cell note")
        self.assertEqual("cell", thread["anchor"]["quote"])
        self.assertFalse(thread["outdated"])
        page.reload()
        expect(page.locator("#source-warning")).to_contain_text("unavailable")
        expect(page.locator(".message").filter(has_text="Rich cell note")).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 600})
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
        denied = page.request.put(self.url + "api/spec", data={
            "markdown": "# forged", "expected_version": 1}, headers={"x-bt-workspace": "1"})
        self.assertEqual(400, denied.status)
        self.assertTrue(all(url.startswith(self.url) for url in requests), requests)
        self.assertEqual([], self.dialogs)

    def test_import_mode_change_while_invalidation_waits_does_not_open_an_unrequested_preview(self):
        page = self.page
        page.get_by_label("Confluence page URL", exact=True).fill(
            "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design")
        expect(page.locator("#import-open")).to_be_enabled()
        page.evaluate("""() => {
          const fetch = window.fetch;
          window.fetch = async (...args) => {
            if (args[1]?.method === 'DELETE') {
              await new Promise(resolve => setTimeout(resolve, 300));
            }
            return fetch(...args);
          };
        }""")
        page.get_by_role("button", name="Open review", exact=True).click()
        page.get_by_label("Review mode", exact=True).select_option("rich")
        expect(page.locator("#import-open")).to_be_enabled()
        page.wait_for_timeout(500)
        expect(page.locator("#import-preview")).not_to_be_visible()

    def test_import_text_only_warns_requires_acknowledgment_and_keeps_warning_after_reload(self):
        page = self.page
        field = page.get_by_label("Confluence page URL", exact=True)
        field.fill("https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Rich")
        page.get_by_role("button", name="Open review", exact=True).click()
        expect(page.locator("#import-warning")).to_contain_text("macro:nested-table")
        expect(page.locator("#import-warning")).to_contain_text("media")
        acknowledgment = page.get_by_label("I understand this is a text-only review", exact=False)
        self.assertFalse(acknowledgment.is_checked())
        page.get_by_label("Allow Copilot to process this page and review discussion").check()
        page.get_by_role("button", name="Start review", exact=True).click()
        self.assertTrue(page.request.get(self.url + "api/state").json()["needs_import"])
        acknowledgment.check()
        page.get_by_role("button", name="Cancel", exact=True).click()
        page.get_by_role("button", name="Open review", exact=True).click()
        expect(acknowledgment).not_to_be_checked()
        page.get_by_label("Allow Copilot to process this page and review discussion").check()
        acknowledgment.check()
        page.get_by_role("button", name="Start review", exact=True).click()
        expect(page.locator("#document")).to_contain_text("Build it.")
        page.reload()
        expect(page.locator("#source-warning")).to_contain_text("Text-only review")
        expect(page.locator("#source-warning")).to_contain_text("macro:nested-table")
        expect(page.locator("#publish-toggle")).to_be_disabled()
        expect(page.locator("#publish-availability")).to_contain_text("Text-only")
        self.assertEqual([], self.dialogs)

    def test_import_error_can_be_corrected_and_preview_cancelled(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 600})
        field = page.get_by_label("Confluence page URL", exact=True)
        expect(field).to_be_visible()
        field.fill("https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Unavailable")
        page.get_by_role("button", name="Open review", exact=True).click()
        expect(page.get_by_role("alert")).to_contain_text("Page unavailable")
        expect(page.get_by_role("button", name="Open review", exact=True)).to_be_enabled()
        field.fill("https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design")
        page.get_by_role("button", name="Open review", exact=True).click()
        expect(page.locator("#import-preview")).to_contain_text("Imported design")
        page.get_by_role("button", name="Cancel", exact=True).click()
        expect(page.locator("#import-preview")).not_to_be_visible()
        self.assertTrue(page.request.get(self.url + "api/state").json()["needs_import"])
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)

    def stop_server(self):
        if self.process.poll() is None:
            self.process.terminate()
        self.process.communicate(timeout=10)

    def test_collaboration_toggle_is_opt_in_and_starts_no_agent_turns(self):
        page = self.page
        toggle = page.get_by_role("checkbox", name="Agent collaboration", exact=True)
        self.assertEqual(1, toggle.count())
        self.assertFalse(toggle.is_checked())
        toggle.check()
        page.wait_for_function(
            "() => document.querySelector('#collaboration-status').textContent.includes('On')")
        page.reload()
        toggle.wait_for()
        self.assertTrue(toggle.is_checked())
        state = page.request.get(self.url + "api/state").json()
        self.assertTrue(state["peer_collaboration"])
        self.assertEqual([], state["messages"])
        toggle.uncheck()
        page.wait_for_function(
            "() => document.querySelector('#collaboration-status').textContent.includes('Off')")

    def test_messages_render_markdown_and_keep_code_literal_without_external_images(self):
        page = self.page
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        self.open_comment()
        page.locator("#comment-body").fill(
            "**Important** @human\n\n- One\n- Two\n\n`@human **literal**`\n\n"
            "![blocked](https://invalid.example/track)\n\n<script>bad()</script>")
        page.get_by_role("button", name="Post comment", exact=True).click()
        message = page.locator(".message").filter(has_text="Important").first
        message.wait_for()
        self.assertEqual(1, message.locator(".message-body strong").count())
        self.assertEqual(2, message.locator(".message-body li").count())
        self.assertEqual("@human **literal**", message.locator(".message-body code").inner_text())
        self.assertEqual(0, message.locator("code .mention").count())
        self.assertEqual(1, message.locator(".mention").count())
        self.assertEqual(0, message.locator("img, script").count())
        self.assertTrue(all(url.startswith(self.url) for url in requests), requests)
        self.assertEqual(1, message.locator(".avatar").count())
        self.assertEqual("COMMENT", message.locator(".badge").inner_text())

    def test_thread_collapse_preserves_drafts_targets_and_state_through_refresh(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("Collapse this discussion")
        page.get_by_role("button", name="Post comment", exact=True).click()
        thread = page.locator(".thread").filter(has_text="Collapse this discussion").first
        thread.wait_for()
        collapse = thread.get_by_role("button", name="Collapse thread", exact=True)
        self.assertEqual(1, collapse.count())
        thread.locator("textarea").fill("Unsent draft")
        thread.locator(".message-kind").select_option("question")
        thread.locator(".agent-picker summary").click()
        thread.locator('input[value="risk-reviewer"]').check()
        collapse.click()
        self.assertFalse(thread.locator("textarea").is_visible())
        page.request.post(self.url + "api/participants", data={"display_name": "Refresh peer"},
                          headers={"x-bt-workspace": "1"})
        page.locator("#participants").filter(has_text="Refresh peer").wait_for()
        self.assertFalse(thread.locator("textarea").is_visible())
        page.get_by_role("button", name="Resolved", exact=False).click()
        thread.wait_for(state="hidden")
        page.get_by_role("button", name="Open (", exact=False).click()
        thread.get_by_role("button", name="Expand thread", exact=True).click()
        self.assertEqual("Unsent draft", thread.locator("textarea").input_value())
        self.assertEqual("question", thread.locator(".message-kind").input_value())
        self.assertTrue(thread.locator('input[value="risk-reviewer"]').is_checked())
        self.assertTrue(thread.get_by_role("button", name="Resolve thread", exact=True).is_visible())

    def test_themes_and_short_mobile_viewport_keep_composer_and_reply_actions_reachable(self):
        page = self.page
        colors = []
        for theme in ("light", "dark"):
            page.emulate_media(color_scheme=theme)
            colors.append(page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor"))
        self.assertNotEqual(*colors)
        page.set_viewport_size({"width": 390, "height": 440})
        self.open_comment()
        page.locator("#comment-body").fill("Mobile note")
        popup = page.get_by_role("dialog", name="Comment on selected text")
        page.wait_for_function("""() => {
          const r = document.querySelector('#comment-popover').getBoundingClientRect();
          return r.top >= 0 && r.left >= 0 && r.bottom <= innerHeight && r.right <= innerWidth;
        }""")
        popup.get_by_role("button", name="Post comment", exact=True).click()
        thread = page.locator(".thread").filter(has_text="Mobile note").first
        action = thread.get_by_role("button", name="Resolve thread", exact=True)
        action.scroll_into_view_if_needed()
        self.assertTrue(action.is_visible())
        box = action.bounding_box()
        self.assertGreaterEqual(box["x"], 0)
        self.assertLessEqual(box["x"] + box["width"], 390)
        self.assertGreaterEqual(box["y"], 0)
        self.assertLessEqual(box["y"] + box["height"], 440)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)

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
        page.wait_for_function("() => document.querySelector('#document').textContent.includes('Saved.')")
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

    def open_comment(self):
        self.select_quote()
        self.page.get_by_role("button", name="Comment on selection").click()

    def test_unchanged_section_anchor_survives_another_section_edit(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("Stable anchor")
        page.get_by_role("button", name="Post comment", exact=True).click()
        thread = page.locator(".thread").filter(has_text="Stable anchor").first
        thread.wait_for()
        page.get_by_role("button", name="Edit spec", exact=True).click()
        editor = page.locator("#spec-editor")
        editor.fill(editor.input_value().replace("Own it.", "Ownership updated."))
        page.get_by_role("button", name="Save version", exact=True).click()
        page.locator("#document").filter(has_text="Ownership updated.").wait_for()
        thread.locator(".anchor-button").click()
        self.assertEqual("hi", page.evaluate(
            "() => CSS.highlights.get('bt-source')?.values().next().value?.toString()"))

    def test_invalid_selection_discards_previous_comment_action(self):
        self.select_quote()
        expect(self.page.locator("#selection-comment")).to_be_visible()
        self.page.evaluate("""() => {
          const paragraphs = document.querySelectorAll('#document .spec-section p');
          const range = document.createRange();
          range.setStart(paragraphs[0].firstChild, 0);
          range.setEnd(paragraphs[1].firstChild, 2);
          getSelection().removeAllRanges(); getSelection().addRange(range);
          document.dispatchEvent(new Event('mouseup'));
        }""")
        expect(self.page.locator("#error")).to_contain_text("within one section")
        expect(self.page.locator("#selection-comment")).to_be_hidden()

    def test_discussion_action_focus_survives_state_refresh(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("Focused reaction")
        page.get_by_role("button", name="Post comment", exact=True).click()
        reaction = page.locator(".message").filter(has_text="Focused reaction").get_by_role(
            "button", name=re.compile(r"^👍 Agree"))
        reaction.wait_for()
        reaction.focus()
        page.request.post(self.url + "api/participants", data={"display_name": "Focus refresh"},
                          headers={"x-bt-workspace": "1"})
        page.locator("#participants").filter(has_text="Focus refresh").wait_for()
        expect(reaction).to_be_focused()

    def test_delayed_reconnect_fetch_cannot_replace_newer_snapshot(self):
        page = self.page
        page.add_init_script("""window.EventSource = class {
          constructor() { window.testEvents = this; }
          close() {}
        };""")
        page.reload()
        page.wait_for_function("() => window.testEvents?.onerror")
        state = page.request.get(self.url + "api/state").json()
        page.evaluate("""state => {
          const original = window.fetch;
          window.fetch = (url, options) => url === '/api/state' ?
            new Promise(resolve => { window.finishOldState = () =>
              resolve(new Response(JSON.stringify({...state, title: 'Old snapshot'}))); }) :
            original(url, options);
          window.testEvents.onerror();
          window.testEvents.onmessage({data: JSON.stringify({
            type: 'snapshot', state: {...state, title: 'New snapshot'}
          })});
        }""", state)
        page.evaluate("""async () => {
          window.finishOldState();
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        }""")
        expect(page.locator("#title")).to_have_text("New snapshot")

    def test_active_turn_snapshot_restores_typing_after_reload(self):
        page = self.page
        state = page.request.get(self.url + "api/state").json()
        state["active_turns"] = [{"turn": "in-flight", "participant": "risk-reviewer",
                                 "thread_id": None}]
        page.route("**/api/state", lambda route: route.fulfill(json=state))
        page.add_init_script("""window.EventSource = class {
          constructor() { window.testEvents = this; }
          close() {}
        };""")
        page.reload()
        expect(page.locator("#review-activity .typing")).to_contain_text("risk-reviewer")
        page.evaluate("""state => window.testEvents.onmessage({
          data: JSON.stringify({type: 'snapshot', state})
        })""", state)
        expect(page.locator("#review-activity .typing")).to_have_count(1)

    def test_comment_composer_floats_at_selection_without_scrolling_to_page_bottom(self):
        page = self.page
        # Leave room below the quote; short-window clamping has separate coverage.
        page.set_viewport_size({"width": 1280, "height": 1000})
        self.assertFalse(page.locator("#composer").is_visible())
        self.select_quote()
        selection = page.evaluate("""() => {
          const r = getSelection().getRangeAt(0).getBoundingClientRect();
          return {left: r.left, bottom: r.bottom};
        }""")
        action = page.get_by_role("button", name="Comment on selection")
        box = action.bounding_box()
        self.assertLess(abs(box["y"] - selection["bottom"]), 50)
        scroll = page.evaluate("window.scrollY")
        action.click()
        popup = page.get_by_role("dialog", name="Comment on selected text")
        popup.wait_for()
        box = popup.bounding_box()
        self.assertLess(abs(box["y"] - selection["bottom"]), 50)
        self.assertGreaterEqual(box["x"], 0)
        self.assertLessEqual(box["x"] + box["width"], page.viewport_size["width"])
        self.assertEqual(scroll, page.evaluate("window.scrollY"))
        self.assertTrue(page.locator("#comment-body").evaluate("el => el === document.activeElement"))
        page.locator("#comment-body").fill("Private draft")
        page.keyboard.press("Escape")
        self.assertFalse(popup.is_visible())
        self.assertEqual("Private draft", page.locator("#comment-body").input_value())
        self.assertTrue(page.locator(".spec-section").first.evaluate(
            "el => el === document.activeElement"))

    def test_agent_picker_and_reply_mentions_notify_only_the_selected_roles(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("Directed question")
        self.assertEqual(1, page.locator("#composer .message-kind").count())
        page.locator("#composer .message-kind").select_option("question")
        page.locator("#composer .agent-picker summary").click()
        page.locator('#composer input[value="risk-reviewer"]').check()
        page.get_by_role("button", name="Post comment", exact=True).click()
        thread = page.locator(".thread").filter(has_text="Directed question").first
        thread.get_by_role("button", name="Mark answered", exact=True).wait_for()
        state = page.request.get(self.url + "api/state").json()
        self.assertEqual({"human", "risk-reviewer"}, {m["author"] for m in state["messages"]})
        self.assertEqual("question", state["messages"][0]["kind"])
        self.assertEqual(["risk-reviewer"], state["messages"][0]["mentions"])

        reply = thread.locator("textarea")
        self.assertTrue(thread.locator('input[value="risk-reviewer"]').is_checked())
        reply.fill("@synth")
        thread.get_by_role("option").filter(has_text="@synthesizer").wait_for()
        page.request.post(self.url + "api/participants", data={"display_name": "While selecting"},
                          headers={"x-bt-workspace": "1"})
        page.locator("#participants").filter(has_text="While selecting").wait_for()
        self.assertTrue(thread.get_by_role("listbox", name="Mention an agent").is_visible())
        reply.press("ArrowDown")
        reply.press("Enter")
        self.assertIn("@synthesizer", reply.input_value())
        reply.fill(reply.input_value() + "Summarize this discussion")
        thread.get_by_role("button", name="Reply", exact=True).click()
        thread.locator(".message").filter(has_text="Demo response from synthesizer").wait_for()
        state = page.request.get(self.url + "api/state").json()
        self.assertEqual({"human", "synthesizer"},
                         {m["author"] for m in state["messages"][3:]})
        self.assertEqual(2, sum(m["author"] == "risk-reviewer" for m in state["messages"]))
        self.assertEqual([], self.dialogs)

    def test_untagged_reply_continues_with_the_last_agent(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("@risk-reviewer Continue this thread")
        page.get_by_role("button", name="Post comment", exact=True).click()
        thread = page.locator(".thread").filter(has_text="Continue this thread").first
        thread.get_by_role("button", name="Mark answered", exact=True).wait_for()
        self.assertTrue(thread.locator('input[value="risk-reviewer"]').is_checked())
        thread.locator("textarea").fill("Please expand on that")
        thread.get_by_role("button", name="Reply", exact=True).click()
        thread.locator(".message").filter(
            has_text="Demo response from risk-reviewer").nth(1).wait_for()
        state = page.request.get(self.url + "api/state").json()
        reply = next(m for m in state["messages"] if m["body"] == "Please expand on that")
        self.assertEqual(["risk-reviewer"], reply["mentions"])
        self.assertEqual({"human", "risk-reviewer"}, {m["author"] for m in state["messages"]})

        thread.locator(".agent-picker summary").click()
        thread.locator('input[value="architecture-specialist"]').check()
        self.assertFalse(thread.locator('input[value="risk-reviewer"]').is_checked())
        thread.locator("textarea").fill("Now consider the architecture")
        thread.get_by_role("button", name="Reply", exact=True).click()
        thread.locator(".message").filter(
            has_text="Demo response from architecture-specialist").wait_for()
        self.assertTrue(thread.locator('input[value="architecture-specialist"]').is_checked())
        self.assertFalse(thread.locator('input[value="risk-reviewer"]').is_checked())
        state = page.request.get(self.url + "api/state").json()
        self.assertEqual(4, sum(m["author"] == "risk-reviewer" for m in state["messages"]))

    def test_clearing_the_default_recipient_survives_refresh_and_stays_silent(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("@risk-reviewer Silent follow-up")
        page.get_by_role("button", name="Post comment", exact=True).click()
        thread = page.locator(".thread").filter(has_text="Silent follow-up").first
        thread.get_by_role("button", name="Mark answered", exact=True).wait_for()
        target = thread.locator('input[value="risk-reviewer"]')
        self.assertTrue(target.is_checked())
        thread.locator(".agent-picker summary").click()
        target.uncheck()
        thread.locator("textarea").fill("No reply please")
        page.request.post(self.url + "api/participants", data={"display_name": "Refresh peer"},
                          headers={"x-bt-workspace": "1"})
        page.locator("#participants").filter(has_text="Refresh peer").wait_for()
        self.assertFalse(target.is_checked())
        thread.get_by_role("button", name="Reply", exact=True).click()
        thread.locator(".message").filter(has_text="No reply please").wait_for()
        state = page.request.get(self.url + "api/state").json()
        self.assertEqual(["human", "risk-reviewer", "risk-reviewer", "human"],
                         [m["author"] for m in state["messages"]])
        self.assertEqual([], state["messages"][-1]["mentions"])

    def test_expanding_mentions_keeps_the_contextual_composer_inside_the_viewport(self):
        page = self.page
        self.open_comment()
        popup = page.get_by_role("dialog", name="Comment on selected text")
        box = popup.bounding_box()
        height = int(box["y"] + box["height"] + 24)
        page.set_viewport_size({"width": 1280, "height": height})
        page.locator("#comment-body").fill("@")
        page.get_by_role("listbox", name="Mention an agent").wait_for()
        page.wait_for_function("""() => {
          const box = document.querySelector('#comment-popover').getBoundingClientRect();
          return box.top >= 0 && box.bottom <= innerHeight;
        }""")
        box = popup.bounding_box()
        self.assertLessEqual(box["y"] + box["height"], height)

    def test_deselected_body_mention_does_not_notify_an_agent(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("@risk-reviewer quoted, not notified")
        self.assertEqual(1, page.locator("#composer .agent-picker").count())
        page.locator("#composer .agent-picker summary").click()
        target = page.locator('#composer input[value="risk-reviewer"]')
        self.assertTrue(target.is_checked())
        target.uncheck()
        page.locator("#comment-body").press("End")
        page.locator("#comment-body").type(".")
        page.get_by_role("button", name="Post comment", exact=True).click()
        page.locator(".thread").filter(has_text="quoted, not notified").wait_for()
        state = page.request.get(self.url + "api/state").json()
        self.assertEqual(["human"], [m["author"] for m in state["messages"]])
        self.assertEqual([], state["messages"][0]["mentions"])

    def test_select_quote_comment_and_anchor_highlight(self):
        self.select_quote()
        self.page.get_by_role("button", name="Comment on selection").click()
        self.assertEqual("hi", self.page.locator("#selected-quote").inner_text())
        self.page.locator("#comment-body").fill("@risk-reviewer Explain this text")
        self.page.get_by_role("button", name="Post comment", exact=True).click()
        thread = self.page.locator(".thread").filter(has_text="Explain this text").first
        thread.wait_for()
        thread.locator(".anchor-button").click()
        self.assertEqual("hi", self.page.evaluate(
            "() => [...CSS.highlights.get('bt-source')][0].toString()"))
        expect(thread).to_have_class(re.compile(r"\bsource-active\b"))
        self.assertNotEqual("@risk-reviewer Explain this text",
                            thread.locator(".anchor-button").inner_text())

    def test_composer_quote_is_not_silently_replaced_by_another_selection(self):
        page = self.page
        self.select_quote()
        page.get_by_role("button", name="Comment on selection").click()
        page.evaluate("""() => {
          const text = document.querySelectorAll('#document .spec-section p')[1].firstChild;
          const range = document.createRange();
          range.selectNodeContents(text);
          getSelection().removeAllRanges(); getSelection().addRange(range);
          document.dispatchEvent(new Event('mouseup'));
        }""")
        self.assertEqual("hi", page.locator("#selected-quote").inner_text())
        page.locator("#comment-body").fill("@risk-reviewer Preserve displayed quote")
        page.get_by_role("button", name="Post comment", exact=True).click()
        thread = page.locator(".thread").filter(has_text="Preserve displayed quote").first
        thread.wait_for()
        self.assertEqual("hi", thread.locator(".anchor-button").inner_text())

    def test_reply_draft_focus_and_cursor_survive_refresh_and_filter_switch(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("@risk-reviewer Draft retention thread")
        page.get_by_role("button", name="Post comment", exact=True).click()
        thread = page.locator(".thread").filter(has_text="Draft retention thread").first
        thread.get_by_role("button", name="Mark answered", exact=True).wait_for()
        reply = thread.locator("textarea")
        reply.fill("Unsent draft text")
        thread.locator(".agent-picker summary").click()
        thread.locator('input[value="synthesizer"]').check()
        thread.locator(".message-kind").select_option("question")
        reply.focus()
        reply.evaluate("el => el.setSelectionRange(3, 8)")
        page.request.post(self.url + "api/participants", data={"display_name": "Refresh peer"},
                          headers={"x-bt-workspace": "1"})
        page.locator("#participants").filter(has_text="Refresh peer").wait_for()
        self.assertTrue(reply.evaluate("el => el === document.activeElement"))
        self.assertEqual([3, 8], reply.evaluate("el => [el.selectionStart, el.selectionEnd]"))
        page.get_by_role("button", name="Resolved", exact=False).click()
        thread.wait_for(state="hidden")
        page.get_by_role("button", name="Open (", exact=False).click()
        self.assertEqual("Unsent draft text", reply.input_value())
        self.assertTrue(thread.locator('input[value="synthesizer"]').is_checked())
        self.assertEqual("question", thread.locator(".message-kind").input_value())

    def test_ordinary_reply_does_not_answer_question_and_clears_after_refresh(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("@risk-reviewer Explicit answer required")
        page.get_by_role("button", name="Post comment", exact=True).click()
        thread = page.locator(".thread").filter(has_text="Explicit answer required").first
        thread.get_by_role("button", name="Mark answered", exact=True).wait_for()
        question_id = thread.locator(".message").filter(
            has=page.get_by_role("button", name="Mark answered", exact=True)).get_attribute("data-message")
        held = []
        page.route("**/api/messages", lambda route: held.append(route))
        reply = thread.locator("textarea")
        reply.fill("Unrelated comment, not an answer")
        thread.get_by_role("button", name="Reply", exact=True).click()
        page.wait_for_function("() => document.querySelector('#threads')")
        page.request.post(self.url + "api/participants", data={"display_name": "Refresh while posting"},
                          headers={"x-bt-workspace": "1"})
        page.locator("#participants").filter(has_text="Refresh while posting").wait_for()
        self.assertEqual(1, len(held))
        held[0].continue_()
        thread.locator(".message").filter(has_text="Unrelated comment, not an answer").wait_for()
        self.assertTrue(thread.locator(f'[data-message="{question_id}"]').get_by_role(
            "button", name="Mark answered", exact=True).is_visible())
        page.wait_for_function("""() => {
          const card = [...document.querySelectorAll('.thread')].find(t =>
            t.textContent.includes('Explicit answer required'));
          return card && card.querySelector('textarea').value === '';
        }""")

    def test_typing_is_in_reply_thread_and_questions_need_human(self):
        self.open_comment()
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
        thread.wait_for()
        self.assertEqual(1, thread.get_by_role("button", name="Resolve thread", exact=True).count())
        thread.get_by_role("button", name="Resolve thread", exact=True).click()
        thread.wait_for(state="hidden")
        self.page.get_by_role("button", name="Resolved", exact=False).click()
        thread.get_by_role("button", name="Reopen thread", exact=True).click()
        thread.wait_for(state="hidden")
        self.page.get_by_role("button", name="Open (", exact=False).click()
        thread.wait_for()
        state = self.page.request.get(self.url + "api/state").json()
        self.assertEqual("open", state["threads"][0]["status"])
        self.assertEqual(["Anchored note"], [m["body"] for m in state["messages"]])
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
        self.page.wait_for_function("() => document.querySelector('#spec-version').textContent !== 'v1'")
        self.assertIn("My unsaved draft", editor.input_value())
        self.page.get_by_role("button", name="Save version", exact=True).click()
        self.page.locator("#error").filter(has_text="spec has changed").wait_for()
        self.assertIn("My unsaved draft", editor.input_value())

    def test_suggestion_diff_accept_history_and_inline_decision(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("@implementation-specialist Suggest measurable criteria")
        page.get_by_role("button", name="Post comment", exact=True).click()
        suggestion = page.locator(".message").filter(has=page.get_by_role(
            "button", name="Accept suggestion", exact=True)).first
        suggestion.wait_for()
        self.assertIn("Acceptance criteria", suggestion.locator(".diff").inner_text())
        suggestion.get_by_role("button", name="Accept suggestion", exact=True).click()
        page.wait_for_function(
            "() => document.querySelector('#document').textContent.includes('Acceptance criteria')")
        page.get_by_role("button", name="Page history", exact=True).click()
        page.locator("#compare-from").select_option("1")
        page.locator("#compare-to").select_option(label=page.locator(
            "#compare-to option").last.inner_text())
        page.get_by_role("button", name="Compare versions", exact=True).click()
        page.locator("#history .diff").filter(has_text="Acceptance criteria").wait_for()
        page.get_by_role("button", name="Record decision", exact=True).click()
        page.locator("#rationale").fill("Reviewed the criteria")
        page.get_by_role("button", name="Record outcome", exact=True).click()
        page.wait_for_function("() => document.querySelector('#spec-version').textContent.includes('accept')")
        self.assertEqual([], self.dialogs)

    def test_display_name_and_reaction_toggle(self):
        page = self.page
        page.get_by_role("button", name="Your name", exact=True).click()
        page.locator("#display-name").fill("Test reader")
        page.get_by_role("button", name="Save name", exact=True).click()
        self.open_comment()
        page.locator("#comment-body").fill("My named feedback")
        page.get_by_role("button", name="Post comment", exact=True).click()
        message = page.locator(".message").filter(has_text="My named feedback").last
        message.wait_for()
        self.assertIn("Test reader", message.locator(".meta").inner_text())
        agree = message.get_by_role("button", name=re.compile(r"^👍 Agree"))
        agree.click()
        message.get_by_role("button", name="👍 Agree (1)", exact=True).wait_for()
        message.get_by_role("button", name="👍 Agree (1)", exact=True).click()
        message.get_by_role("button", name="👍 Agree (0)", exact=True).wait_for()
        page.reload()
        page.locator("#document .spec-section").first.wait_for()
        page.locator(".message").filter(has_text="My named feedback").last.wait_for()
        self.assertEqual([], self.dialogs)

    def test_suggestion_rejection_and_changed_target_conflict(self):
        page = self.page
        self.open_comment()
        page.locator("#comment-body").fill("@implementation-specialist Suggest criteria")
        page.get_by_role("button", name="Post comment", exact=True).click()
        accept = page.get_by_role("button", name="Accept suggestion", exact=True).first
        accept.wait_for()
        page.get_by_role("button", name="Edit spec", exact=True).click()
        editor = page.locator("#spec-editor")
        editor.fill(editor.input_value().replace("Build it.", "Build something else."))
        page.get_by_role("button", name="Save version", exact=True).click()
        page.get_by_role("button", name="Outdated", exact=False).click()
        accept.click()
        page.locator("#error").filter(has_text="changed").wait_for()
        self.assertNotIn("Acceptance criteria", page.locator("#document").inner_text())
        page.get_by_role("button", name="Reject suggestion", exact=True).first.click()
        page.locator(".message").filter(has_text="Suggestion rejected").wait_for()
        self.assertEqual([], self.dialogs)

    def test_local_publish_disabled_with_explanation(self):
        self.assertTrue(self.page.get_by_role("button", name="Publish", exact=True).is_disabled())
        self.assertIn("export", self.page.locator("#publish-availability").inner_text().lower())

    def test_publish_preview_confirmation_and_verified_receipt(self):
        page = self.page
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        self.assertTrue(page.get_by_role("button", name="Publish", exact=True).is_disabled())
        page.get_by_role("button", name="Edit spec", exact=True).click()
        editor = page.locator("#spec-editor")
        editor.fill(editor.input_value().replace("Build it.", "Build safely."))
        page.get_by_role("button", name="Save version", exact=True).click()
        page.wait_for_function("() => document.querySelector('#document').textContent.includes('Build safely.')")
        page.get_by_role("button", name="Record decision", exact=True).click()
        page.locator("#rationale").fill("Approved for publication")
        page.get_by_role("button", name="Record outcome", exact=True).click()
        page.get_by_role("button", name="Publish", exact=True).click()
        page.locator("#publish .diff").filter(has_text="Build safely.").wait_for()
        self.assertIn("example.atlassian.net", page.locator("#publish").inner_text())
        self.assertNotIn("snapshot", page.locator("body").inner_text().lower())
        self.assertFalse(any("/publish/confirm" in url for url in requests))
        page.get_by_role("button", name="Confirm publication", exact=True).click()
        page.locator("#publish-status").filter(has_text="verified").wait_for()
        self.assertEqual([], self.dialogs)
        self.assertTrue(all(url.startswith(self.url) for url in requests), requests)
        page.get_by_role("button", name="Publish", exact=True).click()
        page.locator("#publish").filter(has_text="No unpublished changes").wait_for()
