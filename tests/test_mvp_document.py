import unittest
from dataclasses import asdict

from bt_mvp.document import anchor_state, parse_document, replace_section, validate_anchor


class DocumentTests(unittest.TestCase):
    def test_duplicate_headings_are_distinct(self):
        doc = parse_document("# A\nfirst\n# A\nsecond\n", 1)
        self.assertEqual(["A", "A"], [s.heading for s in doc.sections])
        self.assertNotEqual(doc.sections[0].id, doc.sections[1].id)

    def test_unchanged_moved_section_retains_id(self):
        old = parse_document("# A\nfirst\n# B\nsecond\n", 1)
        new = parse_document("# B\nsecond\n# A\nfirst\n", 2, old)
        self.assertEqual(old.sections[0].id, new.sections[1].id)

    def test_ambiguous_mapping_does_not_rebind(self):
        old = parse_document("# A\nsame\n# A\nsame\n", 1)
        new = parse_document("# A\nsame\n", 2, old)
        self.assertNotIn(new.sections[0].id, [s.id for s in old.sections])

    def test_moved_original_and_changed_path_cannot_share_section_identity(self):
        old = parse_document("# Parent\n\n## Child\nOriginal.\n\n# Other\n\n", 1)
        original = old.sections[1]
        new = parse_document(
            "# Parent\n\n## Child\nChanged.\n\n# Other\n\n## Child\nOriginal.\n\n", 2, old)
        self.assertEqual(len(new.sections), len({s.id for s in new.sections}))
        self.assertEqual(original.id, new.sections[3].id)
        self.assertNotEqual(original.id, new.sections[1].id)
        anchor = validate_anchor(new, {"section_id": original.id,
                                      "section_digest": original.digest})
        self.assertEqual("current", anchor_state(anchor, new))

    def test_preamble_and_fenced_headings(self):
        doc = parse_document("intro\n\n# A\n```\n# Fake\n```\n", 1)
        self.assertEqual(["Preamble", "A"], [s.heading for s in doc.sections])

    def test_section_replacement_preserves_neighbors(self):
        doc = parse_document("# A\nfirst\n# B\nsecond\n", 1)
        result = replace_section(doc, doc.sections[0].id, doc.sections[0].digest, "# A\nnew\n")
        self.assertEqual("# A\nnew\n# B\nsecond\n", result)
        with self.assertRaises(ValueError):
            replace_section(doc, doc.sections[0].id, doc.sections[0].digest, "# A\n# C\n")

    def test_changed_and_deleted_sections_outdate_anchors(self):
        old = parse_document("# A\nold\n# B\nkeep\n", 1)
        anchor = validate_anchor(old, {"section_id": old.sections[0].id})
        changed = parse_document("# A\nnew\n# B\nkeep\n", 2, old)
        self.assertEqual("outdated", anchor_state(anchor, changed))
        deleted = parse_document("# B\nkeep\n", 2, old)
        self.assertEqual("outdated", anchor_state(anchor, deleted))
        self.assertEqual("current", anchor_state(anchor, old))

    def test_unicode_and_duplicate_quote_require_exact_offsets(self):
        doc = parse_document("# A\n\nHi 😀 hi hi\n", 1)
        section = doc.sections[0]
        start = section.text.index("hi", section.text.index("hi") + 1)
        anchor = validate_anchor(doc, {"section_id": section.id, "quote": "hi",
                                      "start": start, "end": start + 2})
        self.assertEqual("hi", anchor.quote)
        bad = asdict(anchor)
        bad["end"] += 1
        with self.assertRaises(ValueError):
            validate_anchor(doc, bad)
