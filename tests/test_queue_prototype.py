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

    def test_persistent_stop_retains_uncertain_claim_and_receipt(self):
        self.queue.claim("1", POLICY, NOW)
        self.queue.set_paused(True)
        restart = QueueRehearsal(self.directory)
        self.assertTrue(restart.safety_snapshot()["paused"])
        self.assertEqual(restart.safety_snapshot()["reasons"], {"unclassified": 1})
        restart.quarantine("1", "A", "uncertain", NOW + GAP)
        with self.assertRaises(ValueError):
            restart.acknowledge("1", "A", 10, NOW)
        restart.acknowledge("1", "A", 10, NOW + GAP)
        self.assertIsNone(self.queue.claim("2", POLICY, NOW + 2*GAP))
        self.queue.set_paused(False)
        self.assertEqual(restart.claim("2", POLICY, NOW + 2*GAP), "B")

    def test_quarantine_survives_restart_and_resume_without_retry(self):
        self.queue.claim("1", POLICY, NOW)
        self.queue.quarantine("1", "A", "rate_limit", NOW)
        restart = QueueRehearsal(self.directory)
        restart.set_paused(False)
        self.assertEqual(restart.safety_snapshot()["reasons"], {"rate_limit": 1})
        self.assertFalse(restart.safety_snapshot()["retry_authorized"])
        self.assertIsNone(restart.claim("2", POLICY, NOW + 5*GAP))
        with self.assertRaises(ValueError):
            restart.quarantine("1", "A", "rejected", NOW)

    def test_control_and_quarantine_reject_invalid_actions(self):
        with self.assertRaises(ValueError):
            self.queue.set_paused(0)
        self.queue.claim("1", POLICY, NOW)
        for args in [("1", "B", "uncertain", NOW), ("1", "A", "free text", NOW),
                     ("2", "A", "rejected", NOW), ("1", "A", "rejected", NOW-GAP)]:
            with self.assertRaises(ValueError):
                self.queue.quarantine(*args)

    def test_tehran_midnight_resets_cap_without_bypassing_gap(self):
        start = NOW.replace(hour=20, minute=20)
        policy = replace(POLICY, daily_cap=1)
        self.assertEqual(self.queue.claim("1", policy, start), "A")
        self.queue.acknowledge("1", "A", 1, start)
        self.assertIsNone(self.queue.claim("2", policy, start + timedelta(minutes=10)))
        self.assertEqual(self.queue.claim("3", policy, start + GAP), "B")

    def test_cap_and_tehran_window_are_independent(self):
        policy = replace(POLICY, daily_cap=1, windows=(ReleaseWindow(930, 990),))
        self.assertEqual(self.queue.claim("a", policy, NOW), "A")
        self.queue.acknowledge("a", "A", 1, NOW)
        self.assertIsNone(self.queue.claim("b", policy, NOW + GAP))
        self.assertIsNone(self.queue.claim("c", replace(policy, daily_cap=2), NOW + 4*GAP))
