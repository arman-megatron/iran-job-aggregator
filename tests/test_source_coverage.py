import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools.source_coverage import coverage, main, review_summary, template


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
            main([])
        self.assertIn("checks and publication status are unknown", output.getvalue())
        self.assertEqual(output.getvalue().count("absent from batch"), 11)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.record = template()
        self.rows = self.record["sources"]

    def test_distinct_statuses_and_balanced_counts(self):
        self.rows["linkedin:post"]["status"] = "search_only"
        self.rows["telegram:ce_job"]["status"] = "blocked"
        self.rows["telegram:biemp"].update(status="no_verified", reviewed=1, rejected={"stale": 1})
        self.rows["jobinja"].update(status="verified", reviewed=4, verified=3, rejected={"duplicate": 1})
        result = review_summary(self.record)
        self.assertEqual(result["statuses"], {"unchecked": 7, "search_only": 1, "blocked": 1,
                                             "no_verified": 1, "verified": 1})
        self.assertEqual((result["reviewed"], result["verified"]), (5, 3))

    def test_bad_rows(self):
        for changes in ({"status": "ok"}, {"status": "verified"}, {"status": "blocked",
                        "reviewed": 1, "rejected": {"stale": 1}}, {"reviewed": True},
                        {"verified": -1}, {"status": "no_verified", "reviewed": 1},
                        {"status": "verified", "verified": 5, "reviewed": 5},
                        {"status": "no_verified", "reviewed": 1, "rejected": {"unknown": 1}},
                        {"status": "no_verified", "reviewed": 1, "verified": 1},
                        {"contact": "private"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.rows["jobinja"] = dict(status="unchecked", reviewed=0, verified=0, rejected={})
                self.rows["jobinja"].update(changes)
                review_summary(self.record)

    def test_scope_and_review_limit(self):
        for day in ("2026-2-3", "9999-12-31", None):
            with self.assertRaises(ValueError):
                review_summary(dict(self.record, utc_date=day))
        with self.assertRaises(ValueError):
            review_summary(dict(self.record, sources={}))
        with self.assertRaises(ValueError):
            review_summary(dict(self.record, sources=dict(self.rows, other={})))
        for row in list(self.rows.values())[:4]:
            row.update(status="verified", reviewed=4, verified=4)
        with self.assertRaises(ValueError):
            review_summary(self.record)

    @patch("tools.source_coverage.BATCH")
    def test_cli_review_is_independent_of_batch_and_redacts_errors(self, batch):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "review.json"
            with redirect_stdout(io.StringIO()) as output:
                main(["--template"])
            path.write_text(output.getvalue(), encoding="utf-8-sig")
            with redirect_stdout(io.StringIO()) as output:
                main(["--review", str(path)])
            self.assertEqual(json.loads(output.getvalue())["statuses"]["unchecked"], 11)
            duplicate = path.read_text(encoding="utf-8-sig").replace(
                '"jobinja": {', '"jobinja": {}, "jobinja": {')
            for raw in ("sensitive", "sensitive" * 2048, duplicate):
                path.write_text(raw, encoding="utf-8")
                with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                    main(["--review", str(path)])
                self.assertNotIn("sensitive", err.getvalue())
        batch.read_text.assert_not_called()
