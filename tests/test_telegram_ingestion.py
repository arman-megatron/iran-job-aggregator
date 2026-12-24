import os
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock

from collectors.telegram_channel import TelegramCollector, parse_channel_post
from main import ingest_telegram_source
from storage.database import initialize_database, get_pending_jobs, mark_published


def channel_post(chat_id=-100123, message_id=7):
    deadline = (date.today() + timedelta(days=7)).isoformat()
    return {
        "chat": {"id": chat_id},
        "message_id": message_id,
        "text": (
            "Title: Junior Data Analyst\n"
            "Company: Example Company\n"
            "City: Tehran\n"
            f"Deadline: {deadline}\n"
            "Apply: https://example.com/careers/3"
        ),
    }


class TestTelegramIngestion(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "jobs.db"
        initialize_database(self.db)
        self.collector = TelegramCollector("fake-token", -100123)

    def test_parser(self):
        record = parse_channel_post(channel_post())
        self.assertEqual(record[:3], ("telegram", "-100123:7", "Junior Data Analyst"))
        self.assertEqual(record[-1], "https://example.com/careers/3")

    def test_missing_fields(self):
        post = channel_post()
        post["text"] = "Title: Unstructured message"
        with self.assertRaises(ValueError):
            parse_channel_post(post)

    def test_invalid_url(self):
        post = channel_post()
        post["text"] = post["text"].replace("https://example.com/careers/3", "bad-url")
        with self.assertRaises(ValueError):
            parse_channel_post(post)

    @patch("collectors.telegram_channel.telegram_request")
    def test_ingest_and_acknowledge(self, request):
        bad = channel_post(message_id=8)
        bad["text"] = "Not a job"
        request.side_effect = [
            [
                {"update_id": 10, "channel_post": channel_post()},
                {"update_id": 11, "channel_post": bad},
                {"update_id": 12, "channel_post": channel_post(chat_id=-100456)},
            ],
            [],
        ]

        stats = ingest_telegram_source(self.collector, self.db)
        self.assertEqual(stats["inserted"], 1)
        self.assertEqual(len(get_pending_jobs(self.db, "telegram")), 1)
        self.assertEqual(request.call_args_list[1].args[2]["offset"], 13)

    @patch("collectors.telegram_channel.telegram_request")
    def test_replay_deduplicated(self, request):
        updates = [{"update_id": 10, "channel_post": channel_post()}]
        request.side_effect = [updates, [], updates, []]
        self.assertEqual(ingest_telegram_source(self.collector, self.db)["inserted"], 1)
        self.assertEqual(ingest_telegram_source(self.collector, self.db)["duplicate"], 1)

    @patch("collectors.telegram_channel.telegram_request")
    def test_identical_reposts_in_same_batch(self, request):
        request.side_effect = [[
            {"update_id": 10, "channel_post": channel_post(message_id=7)},
            {"update_id": 11, "channel_post": channel_post(message_id=8)},
        ], []]
        stats = ingest_telegram_source(self.collector, self.db)
        self.assertEqual(stats, {"inserted": 1, "duplicate": 1, "expired": 0})
        self.assertEqual(len(get_pending_jobs(self.db, "telegram")), 1)

    @patch("collectors.telegram_channel.telegram_request")
    def test_repost_after_publication(self, request):
        request.side_effect = [
            [{"update_id": 10, "channel_post": channel_post(message_id=7)}], [],
            [{"update_id": 11, "channel_post": channel_post(message_id=8)}], [],
        ]
        ingest_telegram_source(self.collector, self.db)
        mark_published(get_pending_jobs(self.db, "telegram")[0][0], self.db)
        stats = ingest_telegram_source(self.collector, self.db)
        self.assertEqual(stats["duplicate"], 1)
        self.assertEqual(get_pending_jobs(self.db, "telegram"), [])

    @patch("collectors.telegram_channel.telegram_request")
    def test_different_application_urls_remain_distinct(self, request):
        other = channel_post(message_id=8)
        other["text"] = other["text"].replace("/careers/3", "/careers/4")
        request.side_effect = [[
            {"update_id": 10, "channel_post": channel_post()},
            {"update_id": 11, "channel_post": other},
        ], []]
        stats = ingest_telegram_source(self.collector, self.db)
        self.assertEqual(stats["inserted"], 2)
        self.assertEqual(len(get_pending_jobs(self.db, "telegram")), 2)

    @patch("main.ingest_jobs", side_effect=RuntimeError("Database unavailable"))
    def test_failed_storage_does_not_acknowledge(self, _):
        collector = Mock()
        collector.collect.return_value.jobs = [parse_channel_post(channel_post())]
        with self.assertRaises(RuntimeError):
            ingest_telegram_source(collector, self.db)
        collector.acknowledge.assert_not_called()

    @patch("collectors.telegram_channel.telegram_request", return_value=[])
    def test_empty_batch_no_acknowledgment(self, request):
        stats = ingest_telegram_source(self.collector, self.db)
        self.assertEqual(stats["inserted"], 0)
        self.assertEqual(request.call_count, 1)

    def test_reject_same_source_and_destination(self):
        with patch.dict(os.environ, {
            "TELEGRAM_BOT_TOKEN": "fake-token",
            "TELEGRAM_SOURCE_CHAT_ID": "-100123",
            "TELEGRAM_CHAT_ID": "-100123",
        }):
            with self.assertRaises(SystemExit):
                TelegramCollector.from_environment()


if __name__ == "__main__":
    unittest.main()
