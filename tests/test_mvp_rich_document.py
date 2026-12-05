from dataclasses import replace
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import unittest

from bt_mvp.confluence import ConfluenceRichPage
from bt_mvp.rich_document import normalize_rich_page


def rich_page(body=None):
    if body is None:
        body = (Path(__file__).parent / "fixtures/confluence-rich.html").read_text()
    return ConfluenceRichPage(
        "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design",
        "12345", "Design", "page", "7", body, datetime(2026, 1, 1, tzinfo=timezone.utc),
        "twg:confluence-content-get:html-v1", None, (),
    )


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.children)


class RichDocumentTests(unittest.TestCase):
    def test_inline_whitespace_is_preserved(self):
        document = normalize_rich_page(rich_page(
            "<h1><b>Do</b> <i>not</i> deploy</h1><p>A <span>normal</span> inline word</p>"))
        self.assertEqual("Do not deployA normal inline word", document.sections[0].text)

    def test_inline_span_is_not_rendered_as_block_content(self):
        from bt_mvp.rich_rendering import render_rich_document
        document = normalize_rich_page(rich_page("<p>A <span>normal</span> inline word</p>"))
        self.assertIn("<p>A <span>normal</span> inline word</p>",
                      render_rich_document(document)[0]["html"])

    def test_browser_reordered_table_groups_are_unsupported(self):
        document = normalize_rich_page(rich_page(
            "<p>Neighbor</p><table><tbody><tr><td>Body first</td></tr></tbody>"
            "<thead><tr><th>Header last</th></tr></thead></table>"))
        self.assertFalse(any(n.kind == "table" for n in walk(document.nodes)))
        self.assertTrue(any(c.classification == "unsupported" for c in document.coverage))

    def test_payload_with_visible_children_accounts_for_alternate_body(self):
        document = normalize_rich_page(rich_page(
            '<div data-extension-key="nested-table" data-parameters="' +
            html.escape(json.dumps({"cxhtml": "<p>Chosen payload</p>"}), quote=True) +
            '"><p>Alternate body</p></div>'))
        self.assertEqual("Chosen payload", "".join(n.text for n in walk(document.nodes)))
        self.assertTrue(any(c.classification == "opaque" and "children" in c.reason.lower()
                            for c in document.coverage))

    def test_large_table_hits_node_limit_without_quadratic_preview_work(self):
        import time
        started = time.process_time()
        with self.assertRaisesRegex(ValueError, "node.*limit"):
            normalize_rich_page(rich_page("<table>" + "<tr><td>x</td></tr>" * 15_000 + "</table>"))
        self.assertLess(time.process_time() - started, 3.0)

    def test_media_metadata_and_status_labels_are_evidence_not_downloaded_content(self):
        document = normalize_rich_page(rich_page(
            '<figure data-type="media" data-id="reference-1" data-alt="Alt description">'
            '<figcaption>Visible caption</figcaption></figure>'
            '<p><span data-type="status" data-text="Ready"></span>Neighbor</p>'))
        text = "".join(n.text for n in walk(document.nodes))
        for value in ("reference-1", "Alt description", "Visible caption", "Ready", "not retrieved"):
            self.assertIn(value, text)

    def test_workspace_validation_rejects_untrusted_source_identity(self):
        from bt_mvp.rich_rendering import validate_rich_document
        page = rich_page()
        for change in ({"page_id": "999"}, {"version": "0"}, {"content_type": "live_doc"},
                       {"lossy_conversion": "false"}, {"adapter_id": "unknown"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_rich_document(normalize_rich_page(replace(page, **change)))

    def test_decoded_input_budget_and_model_budget_fail_closed(self):
        from bt_mvp.rich_rendering import validate_rich_document
        def embedded(text):
            return ('<div data-extension-key="nested-table" data-parameters="' +
                    html.escape(json.dumps({"cxhtml": text}), quote=True) + '"></div>')
        normalize_rich_page(rich_page(embedded(embedded("<p>" + "x" * 600_000 + "</p>"))))
        with self.assertRaisesRegex(ValueError, "limit"):
            normalize_rich_page(rich_page(embedded(embedded("<p>" + "x" * 710_000 + "</p>"))))
        overhead = sum(len(s.encode()) for s in ("<p></p>", embedded("<p></p>"),
                                                  embedded(embedded("<p></p>"))))
        count, padding = divmod(2_097_152 - overhead, 3)
        exact = embedded(embedded("<p>" + "x" * count + "</p>")) + " " * padding
        normalize_rich_page(rich_page(exact))
        with self.assertRaisesRegex(ValueError, "limit"):
            normalize_rich_page(rich_page(exact + " "))
        with self.assertRaisesRegex(ValueError, "model.*limit"):
            validate_rich_document(normalize_rich_page(rich_page("<p>x</p>" * 1500)))

    def test_malformed_embedded_html_and_unsafe_link_are_disclosed_not_guessed(self):
        body = ('<p>Neighbor <a href="https://[bad">Link</a></p>'
                '<div data-extension-key="nested-table" data-parameters="' +
                html.escape(json.dumps({"cxhtml": "<table><tr><td>Unclosed"}), quote=True) +
                '"></div>')
        document = normalize_rich_page(rich_page(body))
        self.assertIn("Neighbor", "".join(n.text for n in walk(document.nodes)))
        self.assertFalse(any(n.kind == "table" for n in walk(document.nodes)))
        self.assertTrue(any("link" in c.reason.lower() for c in document.coverage))

    def test_table_noncell_content_and_unknown_descendants_cannot_disagree_with_dom(self):
        for body in ('<table>Outside<tr><td>Cell</td></tr></table>',
                     '<table><tr><div>Moved</div><td>Cell</td></tr></table>',
                     '<table><tr><td><table><tr><td colspan="0">Bad</td></tr></table>'
                     '</td></tr></table>'):
            document = normalize_rich_page(rich_page("<p>Neighbor</p>" + body))
            from bt_mvp.rich_rendering import render_rich_document
            rendered = "".join(s["html"] for s in render_rich_document(document))
            self.assertNotIn("<table", rendered)
            self.assertTrue(any(c.classification == "unsupported" for c in document.coverage))

    def test_line_endings_and_preformatted_initial_newline_match_browser_text(self):
        from bt_mvp.rich_rendering import render_rich_document
        document = normalize_rich_page(rich_page("<p>A\r\nB\rC\x00D</p><pre>\ncode</pre>"))
        self.assertEqual("A\nB\nCD\ncode", document.sections[0].text)
        self.assertIn("<pre><", render_rich_document(document)[0]["html"])

    def test_projections_share_structure_safe_text_and_coverage(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_rendering import (render_rich_document, rich_model_evidence,
                                          rich_report_content, validate_rich_document)
        document = normalize_rich_page(rich_page())
        validate_rich_document(document)
        rendered = render_rich_document(document)
        self.assertEqual(2, len(rendered))
        for section in rendered:
            self.assertEqual(section["text"], BeautifulSoup(section["html"], "html.parser").get_text())
        soup = BeautifulSoup(rendered[0]["html"], "html.parser")
        self.assertEqual("2", soup.th["colspan"])
        self.assertEqual(3, len(soup.find_all("table")))
        evidence = json.dumps(rich_model_evidence(document))
        self.assertIn('"kind": "td"', evidence)
        self.assertIn("Legacy cell", evidence)
        self.assertIn("unavailable", evidence)
        self.assertNotIn("PRIVATE ALTERNATE", evidence)
        self.assertNotIn("data-parameters", evidence)
        report = rich_report_content(document)
        self.assertIn("colspan=2", report)
        self.assertIn("row", report.lower())
        self.assertNotIn("<table", report)

    def test_quotes_use_codepoints_and_keep_nested_heading_in_table(self):
        from bt_mvp.document import validate_anchor
        from bt_mvp.rendering import render_document
        document = normalize_rich_page(rich_page(
            "<h1>Same</h1><p>😀 repeat repeat</p><table><tr><td><h2>Inner</h2>"
            "Cell</td></tr></table><h1>Same</h1><p>End</p>"))
        self.assertEqual(2, len(document.sections))
        self.assertEqual("Same😀 repeat repeatInnerCell", document.sections[0].text)
        self.assertIn("<table>", render_document(document)[0]["html"])
        section = document.sections[0]
        payload = dict(version=1, section_id=section.id, section_digest=section.digest,
                       quote="repeat", start=6, end=12)
        self.assertEqual("repeat", validate_anchor(document, payload).quote)
        for change in ({"version": 2}, {"section_digest": "bad"}, {"start": 7}):
            with self.assertRaises(ValueError):
                validate_anchor(document, {**payload, **change})

    def test_resources_are_inert_and_empty_or_oversized_evidence_rejected(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_rendering import render_rich_document, validate_rich_document
        document = normalize_rich_page(rich_page(
            '<p onclick="evil()">Text<a href="javascript:evil()">Link</a>'
            '<input type="checkbox" checked></p><script>SECRET</script>'
            '<iframe src="https://evil.invalid"></iframe><form>Control</form>'))
        soup = BeautifulSoup(render_rich_document(document)[0]["html"], "html.parser")
        self.assertIsNone(soup.find(["script", "iframe", "form", "input"]))
        self.assertIsNone(soup.a.get("href"))
        self.assertNotIn("onclick", str(soup))
        self.assertNotIn("SECRET", soup.get_text())
        for body in ("<img src=x>", "<p>" + "x" * 40_001 + "</p>"):
            with self.assertRaises(ValueError):
                validate_rich_document(normalize_rich_page(rich_page(body)))

    def test_recovers_allowlisted_payload_once_and_accounts_for_gaps(self):
        document = normalize_rich_page(rich_page())
        nodes = list(walk(document.nodes))
        text = "".join(n.text for n in nodes)
        self.assertEqual(1, text.count("Recovered"))
        self.assertIn("Legacy cell", text)
        self.assertIn("Nested cell", text)
        self.assertNotIn("DO NOT DUPLICATE", text)
        self.assertNotIn("PRIVATE ALTERNATE", repr(document.nodes))
        self.assertEqual(3, sum(n.kind == "table" for n in nodes))
        self.assertTrue(any("alternate" in c.reason.lower() for c in document.coverage))
        self.assertTrue(any(c.classification == "unavailable" for c in document.coverage))
        self.assertTrue(any(c.classification == "opaque" for c in document.coverage))
        self.assertTrue(any(n.kind == "task" and dict(n.attrs)["checked"] for n in nodes))
        self.assertTrue(any("cxhtml:" in "/".join(n.source_path) for n in nodes))

    def test_ids_are_unique_deterministic_and_snapshot_bound(self):
        page = rich_page()
        document = normalize_rich_page(page)
        ids = [n.id for n in walk(document.nodes)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(document, normalize_rich_page(page))
        for changed in (replace(page, version="8"), replace(page, page_id="999"),
                        replace(page, body_html=page.body_html + " ")):
            other = normalize_rich_page(changed)
            self.assertNotEqual(document.digest, other.digest)
            self.assertNotEqual(document.nodes[0].id, other.nodes[0].id)

    def test_bad_payload_and_table_leave_neighbor_and_located_limitation(self):
        for content in (
            '<div data-extension-key="nested-table" data-parameters="bad"></div>',
            '<table><tr><td colspan="0">Bad</td></tr></table>',
            '<table><tr><td colspan="1001">Bad</td></tr></table>',
            '<table><tr><td rowspan="2">A</td><td>B</td></tr>'
            '<tr><td colspan="2">Overlap</td></tr></table>',
        ):
            with self.subTest(content=content):
                document = normalize_rich_page(rich_page(content + "<p>Neighbor</p>"))
                self.assertIn("Neighbor", "".join(n.text for n in walk(document.nodes)))
                self.assertTrue(any(c.classification == "unsupported" and c.source_path
                                    for c in document.coverage))
                self.assertFalse(any(n.kind == "table" for n in walk(document.nodes)))

    def test_resource_limits_reject_without_truncation(self):
        normalize_rich_page(rich_page("x" * 1_048_576))
        with self.assertRaisesRegex(ValueError, "limit"):
            normalize_rich_page(rich_page("x" * 1_048_577))
        normalize_rich_page(rich_page("<p></p>" * 20_000))
        with self.assertRaisesRegex(ValueError, "limit"):
            normalize_rich_page(rich_page("<p></p>" * 20_001))
        normalize_rich_page(rich_page("<blockquote>" * 64 + "x" + "</blockquote>" * 64))
        with self.assertRaisesRegex(ValueError, "limit"):
            normalize_rich_page(rich_page("<blockquote>" * 65 + "x" + "</blockquote>" * 65))
        body = "<p>inside</p>"
        for _ in range(8):
            body = ('<div data-extension-key="nested-table" data-parameters="' +
                    html.escape(json.dumps({"cxhtml": body}), quote=True) + '"></div>')
        normalize_rich_page(rich_page(body))
        body = ('<div data-extension-key="nested-table" data-parameters="' +
                html.escape(json.dumps({"cxhtml": body}), quote=True) + '"></div>')
        with self.assertRaisesRegex(ValueError, "limit"):
            normalize_rich_page(rich_page(body))
