import os
from contextlib import closing
import sqlite3
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import scheduler


STATS = {"inserted": 1, "duplicate": 0, "expired": 0}
EMPTY = {"inserted": 0, "duplicate": 0, "expired": 0}


class TestScheduler(unittest.TestCase):
    def setUp(self):
        self.collector = Mock()
        self.collector.source_chat_ids = frozenset({-100123})
        self.ingest = self.start_patch("ingest_telegram_source", return_value=STATS)
        self.pending = self.start_patch("get_pending_jobs", return_value=[("job",)])
        self.publish = self.start_patch("publish_jobs", return_value=1)
        self.sleep = self.start_patch("time.sleep")

    def start_patch(self, name, **kwargs):
        patcher = patch("scheduler." + name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_preview_does_not_publish(self):
        result = scheduler.run_scheduler(self.collector, "test.db", 15, cycles=1)
        self.assertEqual(result, 0)
        self.ingest.assert_called_once_with(self.collector, "test.db")
        self.pending.assert_called_once_with("test.db", "telegram", self.collector.source_chat_ids)
        self.publish.assert_not_called()
        self.sleep.assert_not_called()

    def test_sequential_publication_and_interval(self):
        self.ingest.side_effect = [STATS, EMPTY]
        self.pending.side_effect = [[("job",)], []]
        self.publish.side_effect = [1, 0]
        result = scheduler.run_scheduler(self.collector, "test.db", 15, True, 2)
        self.assertEqual(result, 0)
        self.assertEqual(self.ingest.call_count, 2)
        self.assertEqual(self.publish.call_count, 2)
        self.sleep.assert_called_once_with(15)

    def test_intake_failure_retries_next_cycle(self):
        self.ingest.side_effect = [SystemExit("connection failed"), STATS]
        with self.assertLogs("scheduler", level="WARNING"):
            result = scheduler.run_scheduler(self.collector, "test.db", 15, True, 2)
        self.assertEqual(result, 1)
        self.assertEqual(self.ingest.call_count, 2)
        self.publish.assert_called_once()
        self.sleep.assert_called_once_with(15)

    def test_database_failure_does_not_publish(self):
        self.pending.side_effect = sqlite3.OperationalError("locked")
        with self.assertLogs("scheduler", level="WARNING"):
            result = scheduler.run_scheduler(self.collector, "test.db", 15, True, 1)
        self.assertEqual(result, 1)
        self.publish.assert_not_called()

    def test_failed_publication_stops_without_retry(self):
        self.publish.side_effect = SystemExit("ambiguous response")
        with self.assertLogs("scheduler", level="ERROR"):
            result = scheduler.run_scheduler(self.collector, "test.db", 15, True, 3)
        self.assertEqual(result, 1)
        self.ingest.assert_called_once()
        self.publish.assert_called_once()
        self.sleep.assert_not_called()

    def test_interrupted_publication_requires_review(self):
        self.publish.side_effect = KeyboardInterrupt
        with self.assertLogs("scheduler", level="ERROR"):
            result = scheduler.run_scheduler(self.collector, "test.db", 15, True, 2)
        self.assertEqual(result, 1)
        self.sleep.assert_not_called()

    def test_interrupt_stops_cleanly(self):
        self.sleep.side_effect = KeyboardInterrupt
        result = scheduler.run_scheduler(self.collector, "test.db", 15)
        self.assertEqual(result, 0)
        self.ingest.assert_called_once()

    def test_invalid_interval(self):
        for value in ("0", "-1", "abc", "1.5"):
            with self.subTest(value=value):
                with self.assertRaises(scheduler.argparse.ArgumentTypeError):
                    scheduler.positive_int(value)

    def test_publish_requires_destination_before_start(self):
        with patch.dict(os.environ, {
            "TELEGRAM_BOT_TOKEN": "fake-token",
            "TELEGRAM_SOURCE_CHAT_ID": "-100123",
            "TELEGRAM_CHAT_ID": "",
        }), patch("sys.argv", ["scheduler.py", "--publish"]):
            with patch("scheduler.configure_logging") as configure:
                with self.assertRaises(SystemExit) as error:
                    scheduler.main()
                self.assertEqual(error.exception.code, 2)
                configure.assert_not_called()


class TestSchedulerIntegration(unittest.TestCase):
    def test_two_cycles_publish_only_once(self):
        expiry = (date.today() + timedelta(days=7)).isoformat()
        update = {
            "update_id": 1,
            "channel_post": {
                "chat": {"id": -100123}, "message_id": 1,
                "text": (
                    "Title: Analyst\nCompany: Example\nCity: Tehran\n"
                    f"Deadline: {expiry}\nApply: https://example.com/careers/1"
                )
            }
        }
        with TemporaryDirectory() as temp:
            db = Path(temp) / "jobs.db"
            scheduler.initialize_database(db)
            collector = scheduler.TelegramCollector("fake-token", -100123)
            with patch.dict(os.environ, {
                "TELEGRAM_BOT_TOKEN": "fake-token", "TELEGRAM_CHAT_ID": "-100456"
            }), patch("collectors.telegram_channel.telegram_request",
                      side_effect=[[update], [], [update], []]), patch(
                "publishers.telegram.telegram_request", side_effect=[
                    {"type": "channel", "title": "Iran Job Aggregator - Test"},
                    {"message_id": 42}
                ]
            ) as request, patch("scheduler.time.sleep"):
                result = scheduler.run_scheduler(collector, db, 15, True, 2)
            self.assertEqual(result, 0)
            self.assertEqual([call.args[1] for call in request.call_args_list],
                             ["getChat", "sendMessage"])
            with closing(sqlite3.connect(db)) as connection:
                rows = connection.execute("SELECT is_published FROM jobs").fetchall()
            self.assertEqual(rows, [(1,)])


if __name__ == "__main__":
    unittest.main()
