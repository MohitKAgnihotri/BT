from dataclasses import asdict, replace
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
    def test_storage_status_badges_preserve_labels_and_safe_presentation(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_rendering import render_rich_document
        document = normalize_rich_page(rich_page(
            '<p><ac:structured-macro ac:name="status" ac:schema-version="1">'
            '<ac:parameter ac:name="title">Accepted</ac:parameter>'
            '<ac:parameter ac:name="colour">Green</ac:parameter>'
            '<ac:parameter ac:name="subtle">true</ac:parameter></ac:structured-macro>'
            '<ac:structured-macro ac:name="status">'
            '<ac:parameter ac:name="title">Draft</ac:parameter>'
            '</ac:structured-macro></p>'))
        self.assertEqual("AcceptedDraft", document.sections[0].text)
        soup = BeautifulSoup(render_rich_document(document)[0]["html"], "html.parser")
        self.assertEqual("Accepted", soup.select_one(".rich-status-green.rich-status-subtle").text)
        self.assertEqual("Draft", soup.select_one(".rich-status-neutral").text)
        self.assertFalse(any(c.classification == "unsupported" for c in document.coverage))

    def test_storage_status_badges_disclose_unknown_and_reject_ambiguous_parameters(self):
        title = '<ac:parameter ac:name="title">Published label</ac:parameter>'
        for contents in (title * 2, title.replace("Published label", "<b>Nested</b>"),
                         '<ac:rich-text-body><p>Not a status body</p></ac:rich-text-body>'):
            with self.subTest(contents=contents):
                document = normalize_rich_page(rich_page(
                    '<p>Neighbor</p><ac:structured-macro ac:name="status">' +
                    contents + '</ac:structured-macro>'))
                self.assertFalse(any(n.kind == "status" for n in walk(document.nodes)))
                self.assertTrue(any(c.classification == "unsupported" for c in document.coverage))
        document = normalize_rich_page(rich_page(
            '<ac:structured-macro ac:name="status">' + title +
            '<ac:parameter ac:name="colour">url(evil)</ac:parameter>'
            '<ac:parameter ac:name="unknown">Not displayed</ac:parameter>'
            '</ac:structured-macro>'))
        self.assertEqual("Published label", document.sections[0].text)
        self.assertTrue(any(c.classification == "unsupported" for c in document.coverage))
        self.assertNotIn("url(evil)", str([n.attrs for n in walk(document.nodes)]))

    def test_editor_placeholders_are_not_published_page_evidence(self):
        from bt_mvp.rich_rendering import render_rich_document, rich_model_evidence
        document = normalize_rich_page(rich_page(
            '<p>Before <span data-type="placeholder">Type instructions here</span> after.</p>'
            '<ac:placeholder>Another editor prompt</ac:placeholder>'
            '<p><span data-type="unrecognized">Visible</span></p>'))
        self.assertEqual("Before  after.Visible", document.sections[0].text)
        rendered = render_rich_document(document)[0]["html"]
        evidence = json.dumps(rich_model_evidence(document))
        for prompt in ("Type instructions here", "Another editor prompt"):
            self.assertNotIn(prompt, rendered)
            self.assertNotIn(prompt, evidence)
            self.assertIn(prompt, document.source.body_html)
        self.assertEqual(2, sum("Editor-only placeholder" in c.reason
                                for c in document.coverage))

    def test_editor_prompts_alone_cannot_start_a_review(self):
        from bt_mvp.rich_rendering import validate_rich_document
        document = normalize_rich_page(rich_page(
            '<p><span data-type="placeholder">Write requirements here</span></p>'))
        with self.assertRaisesRegex(ValueError, "no represented evidence"):
            validate_rich_document(document)

    def test_static_page_properties_preserve_body_table_without_macro_execution(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_rendering import render_rich_document
        document = normalize_rich_page(rich_page(
            '<ac:structured-macro ac:name="details" ac:schema-version="1" ac:macro-id="native-id">'
            '<ac:rich-text-body><table><tbody><tr><th>Property</th><td>Value</td></tr>'
            '<tr><th>Empty</th><td><ac:placeholder>Enter value</ac:placeholder></td></tr>'
            '</tbody></table></ac:rich-text-body></ac:structured-macro>'))
        soup = BeautifulSoup(render_rich_document(document)[0]["html"], "html.parser")
        self.assertEqual("PropertyValueEmpty", soup.get_text())
        self.assertEqual(document.sections[0].text, soup.get_text())
        self.assertEqual(1, len(soup.select(".rich-page-properties table")))
        self.assertEqual(2, len(soup.select("tr")))
        self.assertFalse(any(c.classification in {"opaque", "unsupported"}
                             for c in document.coverage))

    def test_page_properties_parameters_and_ambiguous_bodies_are_not_guessed(self):
        body = '<ac:rich-text-body><p>Body</p></ac:rich-text-body>'
        parameterized = normalize_rich_page(rich_page(
            '<ac:structured-macro ac:name="details"><ac:parameter ac:name="id">Private ID</ac:parameter>'
            + body + '</ac:structured-macro>'))
        self.assertEqual("Body", parameterized.sections[0].text)
        self.assertTrue(any("parameters" in c.reason and c.classification == "unsupported"
                            for c in parameterized.coverage))
        for name, contents in (("details", body * 2), ("jira", body)):
            with self.subTest(name=name):
                document = normalize_rich_page(rich_page(
                    '<p>Neighbor</p><ac:structured-macro ac:name="' + name + '">' +
                    contents + '</ac:structured-macro>'))
                self.assertNotIn("Body", document.sections[0].text)
                self.assertTrue(any(c.classification in {"opaque", "unsupported"}
                                    for c in document.coverage))

    def test_v2_shared_coverage_reasons_preserve_complete_evidence(self):
        from bt_mvp.rich_rendering import rich_model_evidence
        document = normalize_rich_page(rich_page(
            '<p style="color:red">Text</p><p data-unknown="x">Other</p>'
            '<div data-macro-name="jira">Cached</div><img data-id="file1" alt="Diagram">'))
        evidence = json.loads(json.dumps(rich_model_evidence(document)))
        self.assertEqual("reason-ref-v1", evidence.get("coverage_encoding"))
        expanded = []
        for item in evidence["coverage"]:
            decoded = dict(item)
            decoded["reason"] = evidence["coverage_reason_table"][decoded.pop("reason_ref")]
            expanded.append(decoded)
        self.assertEqual(json.loads(json.dumps([asdict(c) for c in document.coverage])), expanded)
        self.assertEqual(json.loads(json.dumps([asdict(n) for n in document.nodes])),
                         evidence["nodes"])
        self.assertEqual(document.digest, evidence["digest"])

    def test_v2_metadata_compaction_fits_without_raising_model_limit(self):
        from bt_mvp.rich_rendering import rich_model_evidence, validate_rich_document
        document = normalize_rich_page(rich_page("<p>x</p>" * 1100))
        try:
            validate_rich_document(document)
            evidence = rich_model_evidence(document)
        except ValueError as error:
            self.fail("Repeated metadata should fit without losing evidence: " + str(error))
        self.assertEqual(2200, len(evidence["coverage"]))
        self.assertEqual("x" * 1100, document.sections[0].text)
        self.assertLessEqual(len(json.dumps(evidence, ensure_ascii=False,
                                            separators=(",", ":")).encode()), 524288)

    def test_large_logical_table_spans_are_bounded_before_projection_expansion(self):
        body = "<table><tr>" + '<td colspan="1000">Cell</td>' * 5 + "</tr></table>"
        document = normalize_rich_page(rich_page("<p>Neighbor</p>" + body))
        self.assertFalse(any(n.kind == "table" for n in walk(document.nodes)))
        self.assertTrue(any("table" in c.reason.lower() and c.classification == "unsupported"
                            for c in document.coverage))
        supported = normalize_rich_page(rich_page(
            "<table><tr>" + '<td colspan="1000">Cell</td>' * 4 + "</tr></table>"))
        self.assertTrue(any(n.kind == "table" for n in walk(supported.nodes)))

    def test_stripped_source_classes_are_disclosed_as_presentation_limits(self):
        document = normalize_rich_page(rich_page('<p class="hidden fancy-font">Text</p>'))
        self.assertEqual("Text", document.sections[0].text)
        self.assertTrue(any("presentation" in c.reason.lower() and
                            c.classification == "unsupported" for c in document.coverage))

    def test_image_alt_metadata_can_be_reviewed_without_other_text(self):
        from bt_mvp.rich_rendering import validate_rich_document
        document = normalize_rich_page(rich_page('<img data-id="file1" alt="Architecture diagram">'))
        validate_rich_document(document)
        self.assertIn("Architecture diagram", document.sections[0].text)

    def test_v2_task_is_exposed_as_readonly_state_not_an_editable_control(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_rendering import render_rich_document
        document = normalize_rich_page(rich_page(
            '<ul data-type="task-list"><li data-type="task-item">'
            '<input type="checkbox" checked>Done</li></ul>'))
        soup = BeautifulSoup(render_rich_document(document)[0]["html"], "html.parser")
        task = soup.find(attrs={"role": "checkbox"})
        self.assertIsNotNone(task)
        self.assertEqual("true", task["aria-checked"])
        self.assertEqual("true", task["aria-disabled"])
        self.assertIsNone(soup.find("input"))

    def test_storage_task_lists_preserve_state_and_body_without_identifier_text(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_rendering import render_rich_document
        document = normalize_rich_page(rich_page(
            '<ac:task-list><ac:task ac:local-id="native-id">'
            '<ac:task-id>123</ac:task-id><ac:task-uuid>private-id</ac:task-uuid>'
            '<ac:task-status>complete</ac:task-status>'
            '<ac:task-body><strong>Done</strong></ac:task-body></ac:task>'
            '<ac:task><ac:task-status>incomplete</ac:task-status></ac:task></ac:task-list>'))
        soup = BeautifulSoup(render_rich_document(document)[0]["html"], "html.parser")
        self.assertEqual(["true", "false"],
                         [n["aria-checked"] for n in soup.select('[role="checkbox"]')])
        self.assertEqual("[checked]Done[unchecked]", soup.get_text())
        self.assertEqual(document.sections[0].text, soup.get_text())
        self.assertEqual(2, len(soup.select("ul > li")))
        self.assertIsNotNone(soup.find("strong"))
        self.assertFalse(any(c.classification == "unsupported" for c in document.coverage))

    def test_unknown_storage_task_state_is_not_guessed(self):
        document = normalize_rich_page(rich_page(
            '<p>Neighbor</p><ac:task-list><ac:task><ac:task-status>unknown</ac:task-status>'
            '<ac:task-body>Keep body</ac:task-body></ac:task></ac:task-list>'))
        self.assertFalse(any(n.kind == "task" for n in walk(document.nodes)))
        self.assertIn("Keep body", document.sections[0].text)
        self.assertTrue(any("task" in c.reason.lower() and c.classification == "unsupported"
                            for c in document.coverage))

    def test_native_image_alignment_uses_owned_presentation_only(self):
        from bt_mvp.rich_rendering import render_rich_document
        for layout in ("center", "align-start", "align-end"):
            document = normalize_rich_page(rich_page(
                '<figure data-type="media-single" data-layout="' + layout + '">'
                '<div data-type="media" data-id="file1" data-alt="Diagram"></div></figure>'))
            self.assertIn("rich-image-" + layout, render_rich_document(document)[0]["html"])
            self.assertFalse(any("layout" in c.reason for c in document.coverage))

    def test_storage_table_width_and_highlight_are_safe_presentation(self):
        from bt_mvp.rich_rendering import render_rich_document
        document = normalize_rich_page(rich_page(
            '<table data-table-width="320.5"><tr><td data-highlight-colour="#DEEBFF">'
            'Cell</td></tr></table>'))
        rendered = render_rich_document(document)[0]["html"]
        self.assertIn("width:320.5px", rendered)
        self.assertIn("background-color:#deebff", rendered)
        self.assertFalse(any(c.classification == "unsupported" for c in document.coverage))

    def test_static_macro_bodies_are_shared_once(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_rendering import render_rich_document, rich_model_evidence
        body = (
            '<div data-type="panel-info"><p>Body text</p></div>'
            '<div data-macro-name="warning"><p>Careful</p></div>'
            '<details><summary>More</summary><p>Expanded body</p></details>'
            '<pre><code class="language-python malicious">\nprint(1)</code></pre>'
            '<span data-type="status" data-color="green" data-status-style="bold">Done</span>')
        document = normalize_rich_page(rich_page(body))
        nodes = list(walk(document.nodes))
        self.assertEqual(1, document.sections[0].text.count("Body text"))
        self.assertIn("Careful", document.sections[0].text)
        self.assertFalse(any(c.classification == "opaque" for c in document.coverage))
        self.assertIn(("view.macro", "info"), nodes[0].attrs)
        self.assertTrue(any(("view.language", "python") in n.attrs for n in nodes))
        rendered = render_rich_document(document)[0]
        self.assertEqual("rich-v2", rendered.get("format"))
        self.assertEqual(document.sections[0].text,
                         BeautifulSoup(rendered["html"], "html.parser").get_text())
        self.assertIn("rich-panel-info", rendered["html"])
        self.assertIn("view.macro", json.dumps(rich_model_evidence(document)))
        self.assertNotIn("malicious", rendered["html"])

    def test_dynamic_macro_remains_disclosed(self):
        document = normalize_rich_page(rich_page(
            '<div data-macro-name="jira"><p>Cached issue</p></div>'))
        self.assertTrue(any(c.classification == "opaque" and c.source_path == ("0",)
                            for c in document.coverage))

    def test_static_expand_and_code_parameters_inside_payload(self):
        from bt_mvp.rich_rendering import render_rich_document
        inner = ('<div data-macro-name="expand" data-parameters="' +
                 html.escape(json.dumps({"title": "Open me"}), quote=True) +
                 '"><p>Body</p></div><div data-macro-name="code" data-parameters="' +
                 html.escape(json.dumps({"language": "python"}), quote=True) +
                 '">x = 1\n</div>')
        body = ('<div data-extension-key="legacy-content" data-parameters="' +
                html.escape(json.dumps({"cxhtml": inner}), quote=True) + '"></div>')
        document = normalize_rich_page(rich_page(body))
        rendered = render_rich_document(document)[0]["html"]
        self.assertIn("<summary>Open me</summary>", rendered)
        self.assertIn("rich-language-python", rendered)
        self.assertEqual("Open meBodyx = 1\n", document.sections[0].text)

    def test_table_column_widths_are_rendered_for_individual_columns(self):
        from bt_mvp.rich_rendering import render_rich_document
        from bs4 import BeautifulSoup
        document = normalize_rich_page(rich_page(
            '<table><tr><td colspan="2" data-colwidth="120.5,240">Merged</td></tr></table>'))
        soup = BeautifulSoup(render_rich_document(document)[0]["html"], "html.parser")
        self.assertEqual(["width:120.5px", "width:240px"],
                         [c.get("style") for c in soup.find_all("col")])
        self.assertEqual("Merged", soup.get_text())

    def test_native_column_groups_preserve_nested_table_text_and_widths(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_rendering import render_rich_document
        payload = (
            '<table><colgroup>\n<col style="width: 120.5px;" span="2">'
            '<col width="25%"></colgroup><tbody><tr>'
            '<td colspan="2">Merged</td><td>Last</td></tr></tbody></table>')
        body = ('<div data-extension-key="nested-table" data-parameters="' +
                html.escape(json.dumps({"cxhtml": payload}), quote=True) + '"></div>')
        document = normalize_rich_page(rich_page(body))
        soup = BeautifulSoup(render_rich_document(document)[0]["html"], "html.parser")
        self.assertEqual(["width:120.5px", "width:120.5px", "width:25%"],
                         [c.get("style") for c in soup.find_all("col")])
        self.assertEqual("\nMergedLast", soup.get_text())
        self.assertEqual(document.sections[0].text, soup.get_text())
        self.assertEqual(1, len(soup.find_all("colgroup")))
        self.assertFalse(any(c.classification == "unsupported" for c in document.coverage))

    def test_source_column_groups_and_cell_hints_share_conflict_detection(self):
        from bs4 import BeautifulSoup
        from bt_mvp.rich_rendering import render_rich_document
        for width, expected in (("120", "width:120px"), ("121", None)):
            with self.subTest(width=width):
                document = normalize_rich_page(rich_page(
                    '<table><colgroup><col width="120"></colgroup><tr>'
                    '<td data-colwidth="' + width + '">Cell</td></tr></table>'))
                soup = BeautifulSoup(render_rich_document(document)[0]["html"], "html.parser")
                self.assertEqual(1, len(soup.find_all("colgroup")))
                self.assertEqual(expected, soup.find("col").get("style"))
                self.assertEqual(width != "120", any(
                    "Conflicting presentation column hints" in c.reason
                    for c in document.coverage))

    def test_native_column_group_geometry_is_bounded_and_ordered(self):
        for body in (
            '<table><tr><td>Cell</td></tr><colgroup><col></colgroup></table>',
            '<table><colgroup>' + '<col span="1000">' * 5 +
            '</colgroup><tr><td>Cell</td></tr></table>',
            '<table><colgroup><col span="0"></colgroup><tr><td>Cell</td></tr></table>',
            '<table><colgroup><p>Not a column</p></colgroup><tr><td>Cell</td></tr></table>',
        ):
            with self.subTest(body=body[:70]):
                document = normalize_rich_page(rich_page("<p>Neighbor</p>" + body))
                self.assertFalse(any(n.kind == "table" for n in walk(document.nodes)))
                self.assertTrue(any("table geometry" in c.reason for c in document.coverage))

    def test_single_column_native_layout_requires_full_explicit_allocation(self):
        from bt_mvp.rich_rendering import render_rich_document
        for width, accepted in (("100", True), ("75", False)):
            with self.subTest(width=width):
                document = normalize_rich_page(rich_page(
                    '<section data-type="layout-section"><div data-type="column" '
                    'data-width="' + width + '"><p>Body</p></div></section>'))
                self.assertEqual("Body", document.sections[0].text)
                self.assertEqual(accepted, "grid-template-columns:minmax(0,100fr)" in
                                 render_rich_document(document)[0]["html"])
                self.assertEqual(not accepted, any(
                    "layout allocation" in c.reason for c in document.coverage))

    def test_layout_presets_and_explicit_fractional_columns(self):
        from bt_mvp.rich_rendering import render_rich_document
        for layout, widths in (("layout-two-equal", ("1", "1")),
                               ("layout-two-left-sidebar", ("1", "2")),
                               ("layout-two-right-sidebar", ("2", "1")),
                               ("layout-three-equal", ("1", "1", "1")),
                               ("layout-three-with-sidebars", ("1", "2", "1"))):
            body = '<div data-type="' + layout + '" data-column-rule-style="solid">'
            body += '<div data-type="column"><p>Cell</p></div>' * len(widths) + "</div>"
            document = normalize_rich_page(rich_page(body))
            self.assertEqual(widths, dict(document.nodes[0].attrs).get("view.columns"))
            self.assertIn("grid-template-columns:", render_rich_document(document)[0]["html"])
        document = normalize_rich_page(rich_page(
            '<div data-type="layout-section"><div data-type="column" data-width="33.25">A</div>'
            '<div data-type="column" data-width="66.75">B</div></div>'))
        self.assertEqual(("33.25", "66.75"), dict(document.nodes[0].attrs).get("view.columns"))

    def test_ambiguous_layout_keeps_text_without_guessed_columns(self):
        for columns in (
            '<div data-type="column" data-width="40">A</div><div data-type="column">B</div>',
            '<div data-type="column" data-width="60">A</div>'
            '<div data-type="column" data-width="60">B</div>',
            '<div data-type="column">A</div>',
        ):
            document = normalize_rich_page(rich_page(
                '<div data-type="layout-two-equal">' + columns + "</div>"))
            self.assertNotIn("view.columns", dict(document.nodes[0].attrs))
            self.assertTrue(any("layout" in c.reason.lower() and
                                c.classification == "unsupported" for c in document.coverage))

    def test_v2_presentation_is_digest_bound_inside_cxhtml(self):
        documents = []
        for color in ("red", "blue"):
            payload = '<p style="color:' + color + ';width:120.50px">Same</p>'
            body = ('<div data-extension-key="nested-table" data-parameters="' +
                    html.escape(json.dumps({"cxhtml": payload}), quote=True) + '"></div>')
            document = normalize_rich_page(rich_page(body))
            paragraph = next(n for n in walk(document.nodes) if n.kind == "p")
            self.assertEqual("120.5", dict(paragraph.attrs).get("view.width_px"))
            self.assertEqual("#ff0000" if color == "red" else "#0000ff",
                             dict(paragraph.attrs).get("view.color"))
            documents.append(document)
        red, blue = documents
        self.assertEqual(red.sections[0].text, blue.sections[0].text)
        self.assertNotEqual(red.digest, blue.digest)
        from bt_mvp.rich_rendering import validate_rich_document
        changed = replace(red.nodes[0].children[0],
                          attrs=(("view.color", "#0000ff"),))
        with self.assertRaisesRegex(ValueError, "mismatch"):
            validate_rich_document(replace(
                red, nodes=(replace(red.nodes[0], children=(changed,)),)))

    def test_v1_stored_projection_remains_identical(self):
        from bt_mvp.rich_document import rich_document_from_store, rich_document_to_store
        from bt_mvp.rich_rendering import render_rich_document, rich_model_evidence
        fixture = json.loads((Path(__file__).parent / "fixtures/rich-v1-store.json").read_text())
        document = rich_document_from_store(fixture["private"])
        for key, actual in (("private", rich_document_to_store(document)),
                            ("public", rich_model_evidence(document)),
                            ("rendered", render_rich_document(document))):
            self.assertEqual(fixture[key], json.loads(json.dumps(actual)))

    def test_v2_presentation_values_are_canonical_and_inert(self):
        from bt_mvp.rich_rendering import render_rich_document
        document = normalize_rich_page(rich_page(
            '<p style="color:#ABC;background-color:blue;text-align:center;width:50.25%">Text</p>'
            '<p style="color:var(--secret);position:fixed;display:none;width:calc(1px)">Visible</p>'
            '<table data-width="320.50" data-layout="wide"><tr>'
            '<td colspan="2" data-colwidth="120.5,200" data-background="#DEEBFF" '
            'data-valign="middle">Cell</td></tr></table>'))
        nodes = list(walk(document.nodes))
        self.assertEqual({"view.color": "#aabbcc", "view.background": "#0000ff",
                          "view.align": "center", "view.width_percent": "50.25"},
                         dict(nodes[0].attrs))
        cell = next(n for n in nodes if n.kind == "td")
        self.assertEqual(("120.5", "200"), dict(cell.attrs).get("view.column_widths"))
        self.assertEqual("middle", dict(cell.attrs).get("view.valign"))
        rendered = "".join(s["html"] for s in render_rich_document(document))
        self.assertIn('color:#aabbcc', rendered)
        for unsafe in ("var(", "position:", "display:", "calc(", "view."):
            self.assertNotIn(unsafe, rendered)
        self.assertTrue(any(c.classification == "unsupported" and c.source_path
                            and "presentation" in c.reason.lower() for c in document.coverage))

    def test_v2_rejects_conflicting_or_unbounded_presentation(self):
        cases = ('style="width:0px"', 'style="width:4096.1px"',
                 'style="width:101%"', 'style="width:1e2px"',
                 'width="120" style="width:121px"',
                 'style="color:red;color:blue"',
                 'data-width="NaN"')
        for attributes in cases:
            with self.subTest(attributes=attributes):
                document = normalize_rich_page(rich_page("<p " + attributes + ">Text</p>"))
                self.assertFalse(any(k.startswith("view.") for k, _ in document.nodes[0].attrs))
                self.assertTrue(any("presentation" in c.reason.lower() for c in document.coverage))

    def test_normalizer_versions_fail_closed_and_v2_round_trips(self):
        from bt_mvp.rich_document import rich_document_from_store, rich_document_to_store
        document = normalize_rich_page(rich_page('<p style="color:red">Text</p>'))
        self.assertEqual("rich-v2", document.normalizer_version)
        self.assertEqual(document, rich_document_from_store(
            json.loads(json.dumps(rich_document_to_store(document)))))
        with self.assertRaisesRegex(ValueError, "decoder"):
            normalize_rich_page(rich_page(), normalizer_version="rich-v99")

    def test_conflicting_table_column_hints_are_not_silently_applied(self):
        document = normalize_rich_page(rich_page(
            '<table><tr><td rowspan="2" data-colwidth="100">A</td>'
            '<td data-colwidth="200">B</td></tr><tr><td data-colwidth="201">C</td>'
            '</tr></table>'))
        self.assertTrue(any("column" in c.reason.lower() and c.classification == "unsupported"
                            for c in document.coverage))
        self.assertFalse(any("view.column_widths" in dict(n.attrs) for n in walk(document.nodes)))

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
