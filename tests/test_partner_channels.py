import os
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from collectors.telegram_channel import TelegramCollector, parse_channel_post
from main import ingest_telegram_source
from publishers.telegram import format_job
from storage.database import initialize_database, get_pending_jobs

INTAKE = -100123
PARTNER = -100456
OTHER = -100789


def post(chat_id, message_id=1, **extra):
    return {
        "chat": {"id": chat_id, "username": "ExamplePartner"},
        "message_id": message_id,
        "text": (
            "Title: Analyst\nCompany: Example\nCity: Tehran\n"
            f"Deadline: {(date.today() + timedelta(days=7)).isoformat()}\n"
            f"Apply: https://example.com/careers/{chat_id}"
        ),
        **extra,
    }


class TestPartnerChannels(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "jobs.db"
        initialize_database(self.db)
        self.collector = TelegramCollector("fake", INTAKE, [PARTNER])

    @patch("collectors.telegram_channel.telegram_request")
    def test_allowed_channels_and_attribution(self, request):
        request.side_effect = [[
            {"update_id": index, "channel_post": post(chat_id)}
            for index, chat_id in enumerate((INTAKE, PARTNER, OTHER), 1)
        ], []]
        stats = ingest_telegram_source(self.collector, self.db)
        self.assertEqual(stats["inserted"], 2)
        jobs = get_pending_jobs(self.db, "telegram", self.collector.source_chat_ids)
        self.assertEqual(len(jobs), 2)
        self.assertNotIn("Original post:", format_job(jobs[0]))
        self.assertIn("Original post: https://t.me/ExamplePartner/1", format_job(jobs[1]))
        self.assertEqual(request.call_args_list[1].args[2]["offset"], 4)
        # Disabling the partner also prevents publication of previously queued jobs.
        remaining = get_pending_jobs(self.db, "telegram", {INTAKE})
        self.assertEqual(remaining, [jobs[0]])

    @patch("collectors.telegram_channel.telegram_request")
    def test_reject_protected_forwarded_and_private_partner_posts(self, request):
        private = post(PARTNER, 4)
        private["chat"].pop("username")
        request.side_effect = [[
            {"update_id": 1, "channel_post": post(PARTNER, 1, has_protected_content=True)},
            {"update_id": 2, "channel_post": post(PARTNER, 2, forward_origin={"type": "channel"})},
            {"update_id": 3, "channel_post": private},
        ], []]
        self.assertEqual(ingest_telegram_source(self.collector, self.db)["inserted"], 0)

    def test_persian_labels_and_digits(self):
        message = post(INTAKE)
        deadline = (date.today() + timedelta(days=7)).isoformat()
        persian_deadline = deadline.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        message["text"] = (
            "عنوان شغلی: تحلیلگر داده\nشرکت: نمونه\nشهر: تهران\n"
            f"مهلت: {persian_deadline}\nلینک درخواست: https://example.com/jobs/1"
        )
        job = parse_channel_post(message)
        self.assertEqual(job[2], "تحلیلگر داده")
        self.assertEqual(job[5], deadline)

    def test_partner_configuration(self):
        with patch.dict(os.environ, {
            "TELEGRAM_BOT_TOKEN": "fake",
            "TELEGRAM_SOURCE_CHAT_ID": str(INTAKE),
            "TELEGRAM_PARTNER_CHAT_IDS": f"{PARTNER}, {OTHER}",
            "TELEGRAM_CHAT_ID": "-100999",
        }):
            collector = TelegramCollector.from_environment()
            self.assertEqual(collector.source_chat_ids, {INTAKE, PARTNER, OTHER})
            os.environ["TELEGRAM_CHAT_ID"] = str(PARTNER)
            with self.assertRaises(SystemExit):
                TelegramCollector.from_environment()
            os.environ["TELEGRAM_CHAT_ID"] = "-100999"
            os.environ["TELEGRAM_PARTNER_CHAT_IDS"] = "invalid"
            with self.assertRaises(SystemExit):
                TelegramCollector.from_environment()

    def test_schema_migration_preserves_existing_job(self):
        old = self.db.with_name("old.db")
        expiry = (date.today() + timedelta(days=7)).isoformat()
        with closing(sqlite3.connect(old)) as db:
            db.execute("""
                CREATE TABLE jobs (
                    id INTEGER PRIMARY KEY, source TEXT NOT NULL, source_id TEXT NOT NULL,
                    title TEXT NOT NULL, company TEXT NOT NULL, city TEXT,
                    expires_at TEXT NOT NULL, application_url TEXT,
                    is_published INTEGER NOT NULL DEFAULT 0, UNIQUE(source, source_id)
                )
            """)
            db.execute("INSERT INTO jobs (source, source_id, title, company, city, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
                       ("telegram", f"{INTAKE}:1", "Analyst", "Example", "Tehran", expiry))
            db.commit()
        initialize_database(old)
        jobs = get_pending_jobs(old, "telegram", {INTAKE})
        self.assertEqual(len(jobs), 1)
        self.assertIsNone(jobs[0][-1])


if __name__ == "__main__":
    unittest.main()
