import unittest

from bt_mvp.document import parse_document
from bt_mvp.rendering import diff_text, render_document


class RenderingTests(unittest.TestCase):
    def test_renderer_blocks_raw_html_and_remote_images(self):
        doc = parse_document('# A\n\n<script>alert(1)</script>\n\n![secret](https://bad.example/x)\n', 1)
        html = render_document(doc)[0]["html"]
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img", html)
        self.assertIn("secret", html)

    def test_diff_contains_changes_as_data_not_html(self):
        diff = diff_text("old\n", "<script>new</script>\n")
        self.assertEqual("delete", diff[0]["op"])
        self.assertEqual("insert", diff[1]["op"])
        self.assertEqual("<script>new</script>\n", diff[1]["text"])
