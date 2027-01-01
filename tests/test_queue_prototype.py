"""Isolated simulation. No live publisher or production DB."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from publishers.queue_plan import QueueCandidate
from publishers.release_policy import ReleasePolicy, ReleaseWindow
from tools.queue_prototype import QueueRehearsal


NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
POLICY = ReleasePolicy(True, 10, 15, (ReleaseWindow(0, 1440),))
GAP = timedelta(minutes=15)
FIRST = QueueCandidate("A", NOW, NOW.date(), NOW.date(), True)
SECOND = replace(FIRST, candidate_id="B")


class TestQueueRehearsal(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = folder.name
        self.queue = QueueRehearsal(self.directory)
        self.queue.initialize()
        self.queue.observe([SECOND, FIRST, FIRST])

    def test_independent_workers_different_cycles(self):
        start = Barrier(8)

        def compete(worker):
            queue = QueueRehearsal(self.directory)
            start.wait(timeout=10)
            return queue.claim(str(worker), POLICY, NOW)

        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertCountEqual(pool.map(compete, range(8)), ["A"] + [None] * 7)

    def test_restart_gap_from_confirmation_and_cycle_replay(self):
        self.assertEqual(self.queue.claim("1", POLICY, NOW), "A")
        confirmed = NOW + timedelta(minutes=2)
        self.queue.acknowledge("1", "A", 10, confirmed)
        restart = QueueRehearsal(self.directory)
        self.assertIsNone(restart.claim("2", POLICY, confirmed + GAP - timedelta(seconds=1)))
        self.assertIsNone(restart.claim("1", POLICY, confirmed + GAP))
        self.assertEqual(restart.claim("2", POLICY, confirmed + GAP), "B")
        with self.assertRaises(sqlite3.IntegrityError):
            restart.acknowledge("2", "B", 10, confirmed + GAP)
        restart.acknowledge("2", "B", 11, confirmed + GAP)
        restart.observe([FIRST, SECOND])
        self.assertIsNone(restart.claim("3", POLICY, confirmed + GAP * 2))

    def test_uncertain_ack_and_crash_freeze_all_consumers(self):
        self.queue.claim("1", POLICY, NOW)
        for receipt in (None, True, 0, -1):
            with self.assertRaises(ValueError):
                self.queue.acknowledge("1", "A", receipt, NOW)
        with self.assertRaises(ValueError):
            self.queue.acknowledge("1", "B", 1, NOW)
        with self.assertRaises(ValueError):
            self.queue.acknowledge("1", "A", 1, NOW - GAP)
        restart = QueueRehearsal(self.directory)
        self.assertIsNone(restart.claim("2", POLICY, NOW + GAP * 5))
        restart.acknowledge("1", "A", 10, NOW + GAP * 5)
        with self.assertRaises(ValueError):
            restart.acknowledge("1", "A", 11, NOW + GAP * 5)

    def test_midnight_and_stale_review(self):
        tomorrow = NOW + timedelta(hours=12)
        stale = replace(FIRST, candidate_id="C", expires_on_utc=tomorrow.date())
        self.queue.observe([stale])
        self.assertIsNone(self.queue.claim("1", POLICY, tomorrow))
        self.queue.observe([replace(stale, candidate_id="D", reviewed_on_utc=tomorrow.date(),
                                    queued_at=tomorrow)])
        self.assertEqual(self.queue.claim("2", POLICY, tomorrow), "D")

    def test_policy_stops(self):
        for policy in (replace(POLICY, enabled=False), replace(POLICY, daily_cap=0),
                       replace(POLICY, windows=(ReleaseWindow(0, 1),))):
            self.assertIsNone(self.queue.claim("1", policy, NOW))
        with self.assertRaises(ValueError):
            self.queue.claim("1", replace(POLICY, min_gap_minutes=14), NOW)
        self.assertEqual(self.queue.claim("1", POLICY, NOW), "A")

    def test_conflicts_and_atomic_batch(self):
        with self.assertRaises(ValueError):
            self.queue.observe([replace(FIRST, candidate_id="0"), None])
        self.queue.observe([replace(FIRST, facts_verified=False)])
        self.assertEqual(self.queue.claim("1", POLICY, NOW), "B")

    def test_no_accidental_database_reset(self):
        with self.assertRaises(FileExistsError):
            self.queue.initialize()
        self.queue.path.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            self.queue.claim("1", POLICY, NOW)
        self.assertFalse(self.queue.path.exists())
