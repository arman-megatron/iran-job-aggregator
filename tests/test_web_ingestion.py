import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from collectors.web_jobs import (
    canonical_listing_url, collect_web_json, collect_web_url,
    current_web_jobs, normalize_records,
)
from publishers.telegram import format_job
from storage.database import get_pending_jobs, ingest_jobs, initialize_database, mark_published


class TestWebIngestion(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = str(Path(self.temp.name) / "jobs.db")
        initialize_database(self.db)
        self.record = {
            "title": "Analyst", "company": "Example", "city": "Tehran",
            "deadline": (date.today() + timedelta(days=7)).isoformat() + "T23:59:00Z",
            "source_url": "https://example.com/jobs/1?id=42&utm_source=demo",
        }

    def test_canonical_url_preserves_meaningful_query(self):
        self.assertEqual(canonical_listing_url(
            "https://EXAMPLE.com/jobs/1?id=42&utm_source=demo#top"),
            "https://example.com/jobs/1?id=42")

    def test_excluded_domains(self):
        for url in ("https://jobvision.ir/jobs/1", "https://www.irantalent.com./jobs/1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                canonical_listing_url(url)

    def test_invalid_records_are_skipped(self):
        jobs, skipped = normalize_records([
            {**self.record, "deadline": None},
            {**self.record, "deadline": "2027-02-31"},
            {**self.record, "company": ""},
            {**self.record, "source_url": "javascript:alert(1)"},
            {**self.record, "source_url": "https://user:pass@example.com"},
            self.record,
        ])
        self.assertEqual((len(jobs), skipped), (1, 5))
        self.assertEqual(jobs[0][5], self.record["deadline"][:10])

    def test_import_deduplicates_and_preserves_listing(self):
        path = Path(self.temp.name) / "jobs.json"
        path.write_text(json.dumps([
            self.record,
            {**self.record, "source_url": "https://example.com/jobs/1?id=42&utm_medium=share"},
            {**self.record, "source_url": "https://example.com/jobs/2",
             "deadline": "2000-01-01"},
        ]), encoding="utf-8-sig")
        jobs, skipped = collect_web_json(path)
        self.assertEqual(skipped, 0)
        self.assertEqual(ingest_jobs(jobs, self.db),
                         {"inserted": 1, "duplicate": 1, "expired": 1})
        pending = current_web_jobs(jobs, self.db, get_pending_jobs)
        self.assertEqual(len(pending), 1)
        self.assertIn("Source: example.com", format_job(pending[0]))
        self.assertIn("Original listing: https://example.com/jobs/1?id=42",
                      format_job(pending[0]))
        self.assertNotIn("Apply:", format_job(pending[0]))
        mark_published(pending[0][0], self.db)
        ingest_jobs(jobs, self.db)
        self.assertEqual(current_web_jobs(jobs, self.db, get_pending_jobs), [])

    def test_unrelated_or_changed_pending_jobs_not_selected(self):
        jobs, _ = normalize_records([self.record])
        ingest_jobs(jobs, self.db)
        newer, _ = normalize_records([{**self.record, "title": "Changed"}])
        self.assertEqual(current_web_jobs(newer, self.db, get_pending_jobs), [])
        expired, _ = normalize_records([{**self.record, "deadline": "2000-01-01"}])
        self.assertEqual(current_web_jobs(expired, self.db, get_pending_jobs), [])
        other, _ = normalize_records([{**self.record, "source_url": "https://example.com/jobs/2"}])
        ingest_jobs(other, self.db)
        self.assertEqual(len(current_web_jobs(other, self.db, get_pending_jobs)), 1)

    @patch("collectors.web_jobs.inspect_page")
    def test_single_authorized_page(self, inspect):
        inspect.return_value = [self.record]
        jobs, skipped = collect_web_url(self.record["source_url"])
        self.assertEqual((len(jobs), skipped), (1, 0))
        inspect.assert_called_once_with(self.record["source_url"], headed=False)

    @patch("collectors.web_jobs.inspect_page")
    def test_excluded_url_never_opened(self, inspect):
        with self.assertRaises(ValueError):
            collect_web_url("https://jobvision.ir/jobs/1")
        inspect.assert_not_called()

    @patch("collectors.web_jobs.inspect_page")
    def test_redirect_and_ambiguous_page_rejected(self, inspect):
        inspect.return_value = [{**self.record, "source_url": "https://other.example/job"}]
        with self.assertRaises(ValueError):
            collect_web_url(self.record["source_url"])
        inspect.return_value = [self.record, {**self.record, "title": "Other"}]
        with self.assertRaises(ValueError):
            collect_web_url(self.record["source_url"])

    def test_cli_requires_explicit_authorization(self):
        result = subprocess.run(
            [sys.executable, "main.py", "--web-json", "missing.json", "--db", self.db],
            capture_output=True, text=True,
            cwd=Path(__file__).resolve().parents[1],
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requires --authorized-web", result.stderr)


if __name__ == "__main__":
    unittest.main()
