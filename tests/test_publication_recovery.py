import os
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from publishers.telegram import publish_jobs
from storage.database import initialize_database, ingest_jobs, get_pending_jobs
from storage.publication import (
    claim_publication, complete_publication, unresolved_attempts,
    release_confirmed_not_sent, PublicationReviewRequired,
)


class TestPublicationRecovery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "jobs.db"
        initialize_database(self.db)
        expiry = (date.today() + timedelta(days=7)).isoformat()
        ingest_jobs([
            ("demo", "1", "Analyst", "Example", "Tehran", expiry, None),
            ("demo", "2", "Engineer", "Example", "Tehran", expiry, None),
        ], self.db)
        self.jobs = get_pending_jobs(self.db)

    def test_committed_claim_blocks_all_future_sends_until_review(self):
        self.assertTrue(claim_publication(self.jobs[0][0], "-1001", self.db))
        with self.assertRaises(PublicationReviewRequired):
            claim_publication(self.jobs[1][0], "-1001", self.db)
        initialize_database(self.db)
        self.assertEqual(len(unresolved_attempts(self.db)), 1)
        complete_publication(self.jobs[0][0], 42, self.db)
        self.assertEqual(unresolved_attempts(self.db), [])
        self.assertTrue(claim_publication(self.jobs[1][0], "-1001", self.db))

    @patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "fake", "TELEGRAM_CHAT_ID": "-1001"})
    @patch("publishers.telegram.telegram_request")
    def test_ambiguous_send_stops_replay_before_network(self, api):
        api.side_effect = [
            {"type": "channel", "title": "Iran Job Aggregator - Test"},
            SystemExit("ambiguous response"),
        ]
        with self.assertRaises(SystemExit):
            publish_jobs(self.jobs, self.db)
        self.assertEqual(len(unresolved_attempts(self.db)), 1)
        api.reset_mock()
        with self.assertRaises(PublicationReviewRequired):
            publish_jobs(get_pending_jobs(self.db), self.db)
        api.assert_not_called()
        release_confirmed_not_sent(self.jobs[0][0], self.db)
        self.assertTrue(claim_publication(self.jobs[0][0], "-1001", self.db))

    def test_public_gap_is_destination_specific_and_durable(self):
        first, second = [job[0] for job in self.jobs]
        self.assertTrue(claim_publication(first, "-1001", self.db, min_gap_minutes=15))
        complete_publication(first, 42, self.db)
        self.assertFalse(claim_publication(second, "-1001", self.db, min_gap_minutes=15))
        self.assertEqual(unresolved_attempts(self.db), [])
        # Simulate passage of time, including separate scheduler invocations.
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE publication_attempts SET completed_at=datetime('now','-16 minutes')")
        self.assertTrue(claim_publication(second, "-1001", self.db, min_gap_minutes=15))

    def test_gap_does_not_block_a_distinct_destination(self):
        first, second = [job[0] for job in self.jobs]
        claim_publication(first, "-1001", self.db, min_gap_minutes=15)
        complete_publication(first, 42, self.db)
        self.assertTrue(claim_publication(second, "-1002", self.db, min_gap_minutes=15))

    def test_uncertain_attempt_takes_precedence_over_gap(self):
        first, second = [job[0] for job in self.jobs]
        claim_publication(first, "-1001", self.db, min_gap_minutes=15)
        with self.assertRaises(PublicationReviewRequired):
            claim_publication(second, "-1001", self.db, min_gap_minutes=15)

    def test_invalid_message_id_leaves_attempt_unresolved(self):
        job_id = self.jobs[0][0]
        claim_publication(job_id, "-1001", self.db)
        with self.assertRaises(PublicationReviewRequired):
            complete_publication(job_id, None, self.db)
        self.assertEqual(len(unresolved_attempts(self.db)), 1)

    def test_complete_records_message_and_marks_published_atomically(self):
        job_id = self.jobs[0][0]
        claim_publication(job_id, "-1001", self.db)
        complete_publication(job_id, 42, self.db)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute(
                "SELECT status, message_id FROM publication_attempts WHERE job_id = ?", (job_id,)
            ).fetchone(), ("sent", 42))
            self.assertEqual(db.execute(
                "SELECT is_published FROM jobs WHERE id = ?", (job_id,)
            ).fetchone(), (1,))
        self.assertFalse(claim_publication(job_id, "-1001", self.db))
        with self.assertRaises(sqlite3.OperationalError):
            release_confirmed_not_sent(job_id, self.db)


if __name__ == "__main__":
    unittest.main()
