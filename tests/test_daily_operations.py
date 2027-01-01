from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from storage.database import initialize_database
from tools.backup_cycle import cycle
from tools.daily_metrics import journal_window, source_day
from tools.source_attempt_audit import attempt_template
from tools.source_coverage import template

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)


class DailyOperations(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.ref = self.root / "source.db"
        self.export = self.root / "copy.db"
        initialize_database(self.ref)
        shutil.copyfile(self.ref, self.export)

    def capture(self, at=NOW):
        return cycle(self.ref, self.export, self.root, captured_at=at,
                     max_age_minutes=60, now=NOW)

    def test_retained_cycle(self):
        report = self.capture()
        self.assertTrue(report["reference_matches"])
        self.assertFalse(report["release_authorized"])
        self.assertFalse(report["production_recovery_verified"])
        with self.assertRaises(FileExistsError):
            self.capture()
        self.assertEqual(len(list(self.root.glob("*/completed.json"))), 1)

    def test_freshness_and_private_location(self):
        for at in (NOW + timedelta(seconds=1), NOW - timedelta(minutes=61),
                   NOW.replace(tzinfo=None)):
            with self.assertRaises(ValueError):
                self.capture(at)
        (self.root / ".git").mkdir()
        with self.assertRaises(ValueError):
            self.capture()

    def test_divergence_leaves_no_completion_marker(self):
        with sqlite3.connect(self.ref) as db:
            db.execute("CREATE TABLE changed(x)")
        db.close()
        with self.assertRaises(ValueError):
            self.capture()
        self.assertFalse(list(self.root.glob("*/completed.json")))

    def test_utc_cohorts_and_destination(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
          CREATE TABLE publication_attempts(destination_id, status, message_id, started_at, completed_at);
          INSERT INTO publication_attempts VALUES
          ('private','sent',1001,'2026-12-29 23:59:59','2026-12-30 00:01:00'),
          ('private','sent',1001,'2026-12-29 11:00:00','2026-12-29 11:00:01'),
          ('private','sending',NULL,'2026-12-30 00:00:00',NULL),
          ('private','sent',0,'2026-12-30 00:00:00','2026-12-30 01:00:00'),
          ('private','sent',12,NULL,NULL),
          ('other','sending',NULL,'2026-12-30 00:00:00',NULL);
          PRAGMA query_only=ON;
        """)
        data = journal_window(db, NOW.date(), "private")
        self.assertEqual(data["unassigned"], 1)
        self.assertEqual(len(data["days"]), 8)
        yesterday = data["days"]["2026-12-29"]
        self.assertEqual((yesterday["confirmed"], yesterday["distinct_receipts"]), (2, 1))
        today = data["days"]["2026-12-30"]
        self.assertEqual((today["unresolved"], today["invalid"]), (1, 1))
        self.assertFalse(today["closed_utc_day"])
        self.assertNotIn("private", json.dumps(data))

    def test_funnel_and_duplicate_run(self):
        review = template()
        review["utc_date"] = NOW.date().isoformat()
        review["sources"]["jobinja"].update(status="verified", verified=1, reviewed=1)
        attempts = attempt_template()
        attempts["jobinja"] = 2
        entry = dict(id=1, review=review, attempts=attempts, selected={"jobinja": 1})
        result = source_day([entry], NOW.date())
        self.assertEqual(result["sources"]["jobinja"]["accepted_per_attempt"], 0.5)
        self.assertIsNone(result["sources"]["linkedin:post"]["accepted_per_attempt"])
        self.assertIsNone(source_day([], NOW.date())["sources"])
        with self.assertRaises(ValueError):
            source_day([entry, entry], NOW.date())
        with self.assertRaises(ValueError):
            source_day([dict(entry, selected={"jobinja": 2})], NOW.date())
