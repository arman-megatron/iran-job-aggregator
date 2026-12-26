import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from collectors.web_directory import (
    DirectorySource, PublicFetcher, collect_directory, collect_web_directory,
    discover_urls, MAX_BYTES,
)
from collectors.web_jobs import current_web_jobs
from storage.database import initialize_database, ingest_jobs, get_pending_jobs


CONFIG = {
    "authorized": True,
    "permission_reference": "synthetic fixture only",
    "directory_url": "https://example.com/careers",
    "detail_path_prefix": "/jobs/",
    "max_jobs": 2,
    "delay_seconds": 3,
}
INDEX = """
<a href="/jobs/1?utm_source=list">First</a>
<a href="/jobs/1#top">Duplicate</a>
<a href="https://other.example/jobs/5">Other domain</a>
<a href="http://example.com/jobs/5">Other origin</a>
<a href="/jobs/">Listing index</a>
<a href="/jobs/%2e%2e/account">Not a detail</a>
<a href="/account">Not a detail</a>
<a href="/jobs/2">Second</a>
<a href="/jobs/3">Beyond limit</a>
"""


def job_page(title="Analyst", deadline=None):
    if deadline is None:
        deadline = (date.today() + timedelta(days=7)).isoformat()
    job = {"@type": "JobPosting", "title": title,
           "hiringOrganization": {"name": "Example"},
           "jobLocation": {"address": {"addressLocality": "Tehran"}},
           "validThrough": deadline}
    return '<script type="application/ld+json">' + json.dumps(job) + '</script>'


class TestDirectoryDiscovery(unittest.TestCase):
    def setUp(self):
        self.source = DirectorySource.from_config(CONFIG)
        self.fetch = Mock()
        self.sleep = Mock()

    def test_explicit_config_and_bounds(self):
        for overrides in (
            {"authorized": False}, {"permission_reference": ""},
            {"detail_path_prefix": "/"}, {"detail_path_prefix": "/jobs/../"},
            {"max_jobs": 21}, {"max_jobs": True}, {"delay_seconds": 0},
            {"directory_url": "http://example.com/careers"},
            {"directory_url": "https://jobvision.ir/jobs"},
            {"directory_url": "https://www.irantalent.com./jobs"},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                DirectorySource.from_config({**CONFIG, **overrides})

    def test_filtered_unique_links_and_limit(self):
        self.assertEqual(discover_urls(INDEX, self.source), [
            "https://example.com/jobs/1", "https://example.com/jobs/2",
        ])

    def test_end_to_end_batch_and_replay(self):
        self.fetch.get.side_effect = [
            "User-agent: *\nAllow: /\nCrawl-delay: 5", INDEX,
            job_page(), job_page("Expired", "2000-01-01"),
        ]
        jobs, skipped, count = collect_directory(self.source, self.fetch, sleep=self.sleep)
        self.assertEqual((len(jobs), skipped, count), (2, 0, 2))
        self.assertEqual([x.args[0] for x in self.fetch.get.call_args_list], [
            "https://example.com/robots.txt", CONFIG["directory_url"],
            "https://example.com/jobs/1", "https://example.com/jobs/2",
        ])
        self.assertEqual([x.args[0] for x in self.sleep.call_args_list], [5, 5, 5])
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "test.db")
            initialize_database(db)
            self.assertEqual(ingest_jobs(jobs, db), {
                "inserted": 1, "duplicate": 0, "expired": 1})
            self.assertEqual(ingest_jobs(jobs, db), {
                "inserted": 0, "duplicate": 1, "expired": 1})
            self.assertEqual(len(current_web_jobs(jobs, db, get_pending_jobs)), 1)

    def test_robots_denied_directory_not_fetched(self):
        self.fetch.get.return_value = "User-agent: *\nDisallow: /careers"
        with self.assertRaisesRegex(RuntimeError, "robots"):
            collect_directory(self.source, self.fetch, sleep=self.sleep)
        self.assertEqual(self.fetch.get.call_count, 1)

    def test_robots_denied_detail_aborts_batch(self):
        self.fetch.get.side_effect = [
            "User-agent: *\nDisallow: /jobs/2", INDEX, job_page(),
        ]
        with self.assertRaisesRegex(RuntimeError, "robots"):
            collect_directory(self.source, self.fetch, sleep=self.sleep)
        self.assertEqual(self.fetch.get.call_count, 3)

    def test_missing_and_ambiguous_metadata_skipped(self):
        self.fetch.get.side_effect = [None, INDEX, "<h1>Job</h1>",
                                     job_page() + job_page("Other")]
        self.assertEqual(collect_directory(self.source, self.fetch, sleep=self.sleep),
                         ([], 2, 2))

    def test_rate_limit_failure_aborts(self):
        self.fetch.get.side_effect = [
            None, INDEX, job_page(), RuntimeError("Source returned HTTP 429."),
        ]
        with self.assertRaisesRegex(RuntimeError, "429"):
            collect_directory(self.source, self.fetch, sleep=self.sleep)
        self.assertEqual(self.fetch.get.call_count, 4)

    @patch("collectors.web_directory.requests.Session")
    def test_disabled_config_performs_no_network(self, session):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({**CONFIG, "authorized": False}))
            with self.assertRaisesRegex(ValueError, "authorized"):
                collect_web_directory(path)
        session.assert_not_called()


class TestPublicFetcher(unittest.TestCase):
    def setUp(self):
        self.session = MagicMock()
        self.response = self.session.get.return_value.__enter__.return_value
        self.response.status_code = 200
        self.response.headers = {}
        self.response.iter_content.return_value = [b"<html>ok</html>"]

    def test_regular_fetch_and_no_redirects(self):
        fetcher = PublicFetcher(self.session)
        self.assertEqual(fetcher.get(CONFIG["directory_url"]), "<html>ok</html>")
        self.assertIs(self.session.get.call_args.kwargs["allow_redirects"], False)
        self.assertIs(self.session.get.call_args.kwargs["stream"], True)

    def test_denials_and_redirects_rejected(self):
        for status in (301, 302, 401, 403, 429, 503):
            self.response.status_code = status
            with self.subTest(status=status), self.assertRaisesRegex(RuntimeError, str(status)):
                PublicFetcher(self.session).get(CONFIG["directory_url"])

    def test_missing_robots_only(self):
        self.response.status_code = 404
        self.assertIsNone(PublicFetcher(self.session).get("https://example.com/robots.txt", robots=True))
        with self.assertRaises(RuntimeError):
            PublicFetcher(self.session).get(CONFIG["directory_url"])

    def test_size_cap(self):
        self.response.iter_content.return_value = [b"x" * (MAX_BYTES + 1)]
        with self.assertRaisesRegex(RuntimeError, "size"):
            PublicFetcher(self.session).get(CONFIG["directory_url"])


if __name__ == "__main__":
    unittest.main()
