import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tools.source_coverage import coverage, main


class CoverageTests(unittest.TestCase):
    def test_allowed_links_and_aliases(self):
        counts = coverage([{"link": url} for url in (
            "https://t.me/CE_Job/42", "https://t.me/s/ce_job/42",
            "https://jobinja.ir/companies/demo/jobs/123",
            "https://linkedin.com/posts/demo-activity-123-abc",
            "https://www.linkedin.com/feed/update/urn:li:activity:123/",
        )])
        self.assertEqual(len(counts), 11)
        self.assertEqual(sum(counts.values()), 3)
        self.assertEqual(counts["telegram:ce_job"], 1)
        self.assertEqual(counts["linkedin:post"], 1)
        self.assertEqual(counts["jobinja"], 1)

    def test_rejects_out_of_scope_or_invalid_inputs(self):
        for batch in (None, [{}], [None], [{}] * 11,
                      [{"link": "https://t.me/unlisted/123"}],
                      [{"link": "https://linkedin.com/jobs/view/123"}]):
            with self.assertRaises(ValueError):
                coverage(batch)

    @patch("tools.source_coverage.BATCH")
    def test_absence_does_not_imply_a_check(self, batch):
        batch.read_text.return_value = "[]"
        with redirect_stdout(io.StringIO()) as output:
            main()
        self.assertIn("checks and publication status are unknown", output.getvalue())
        self.assertEqual(output.getvalue().count("absent from batch"), 11)
