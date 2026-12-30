import json
from pathlib import Path
import tempfile
import unittest

from tools.preview_cards import batch_entries, build_page, demo_entries, preview_message


class TestCardPreview(unittest.TestCase):
    def test_preview_keeps_only_inert_links(self):
        body, routes = preview_message(
            '<b>متن &lt;آزمایشی&gt;</b><a href="https://example.invalid/a?x=1&amp;y=2">اقدام</a>'
        )
        self.assertIn("<b>متن &lt;آزمایشی&gt;</b>", body)
        self.assertIn('<span class="message-link">اقدام</span>', body)
        self.assertNotIn("href=", body)
        self.assertEqual(routes, ["https://example.invalid/a?x=1&y=2"])

    def test_demo_has_rtl_no_live_links_and_explicit_synthetic_status(self):
        page = build_page(demo_entries())
        self.assertIn('lang="fa" dir="rtl"', page)
        self.assertIn("نمونه ساختگی", page)
        self.assertIn("default-src 'none'", page)
        self.assertIn("example.invalid", page)
        self.assertNotIn("href=", page)
        self.assertEqual(page.count("<article "), 2)

    def test_stale_batch_is_previewed_and_duplicates_fail(self):
        item = {
            "verified": "2000-01-01",
            "link": "https://jobinja.ir/companies/demo-preview/jobs/DEMO001",
            "title": "نمونه ساختگی",
            "company": "شرکت نمونه",
            "location": "تهران",
            "skills": "Python",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "batch.json"
            path.write_text(json.dumps([item]), encoding="utf-8")
            self.assertIn("تاریخ بررسی قدیمی است", build_page(batch_entries(path)))
            path.write_text(json.dumps([item, item]), encoding="utf-8")
            with self.assertRaises(ValueError):
                batch_entries(path)

    def test_unexpected_renderer_markup_is_rejected(self):
        with self.assertRaises(ValueError):
            preview_message('<script src="https://example.invalid"></script>')
