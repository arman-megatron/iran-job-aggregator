import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from collectors.csv_file import collect_csv_jobs
from collectors.demo import collect_demo_jobs
from publishers.telegram import publish_jobs
from storage.database import (
    initialize_database,
    ingest_jobs,
    get_pending_jobs
)


class TestCSVCollector(unittest.TestCase):

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "jobs.csv"

    def collect(self, row):
        header = (
            "source_id,title,company,city,"
            "expires_at,application_url\n"
        )

        self.file.write_text(header + row, encoding="utf-8")

        return collect_csv_jobs(self.file)

    def test_valid_record(self):
        jobs = self.collect(
            "001,Data Analyst,Example,Tehran,"
            "2027-12-31,https://example.com/job"
        )

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0][0], "direct")

    def test_invalid_date(self):
        with self.assertRaises(ValueError):
            self.collect(
                "001,Data Analyst,Example,Tehran,"
                "invalid-date,https://example.com/job"
            )

    def test_invalid_url(self):
        with self.assertRaises(ValueError):
            self.collect(
                "001,Data Analyst,Example,Tehran,"
                "2027-12-31,invalid-url"
            )


class TestTelegramPublisher(unittest.TestCase):

    def test_failed_publication(self):
        with TemporaryDirectory() as temp:
            db = Path(temp) / "jobs.db"

            initialize_database(db)
            ingest_jobs(collect_demo_jobs(), db)

            jobs = get_pending_jobs(db)

            with patch.dict(os.environ, {
                "TELEGRAM_BOT_TOKEN": "fake-token",
                "TELEGRAM_CHAT_ID": "-100123"
            }):
                with patch(
                    "clients.telegram_api.requests.post"
                ) as mock_post:

                    mock_post.return_value.json.side_effect = [
                        {
                            "ok": True,
                            "result": {
                                "type": "channel",
                                "title": "Iran Job Aggregator - Test"
                            }
                        },
                        {
                            "ok": False,
                            "error_code": 403
                        }
                    ]

                    with self.assertRaises(SystemExit):
                        publish_jobs(jobs, db)

            self.assertEqual(len(get_pending_jobs(db)), 1)


if __name__ == "__main__":
    unittest.main()
