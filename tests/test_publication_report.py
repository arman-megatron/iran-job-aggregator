import contextlib
from datetime import date
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from storage.database import initialize_database
from tools.database_backup import create_backup, digest
from tools.publication_report import main, publication_report


class TestPublicationReport(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "private.db"
        initialize_database(self.db)
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.executemany("""
                INSERT INTO jobs (id, source, source_id, title, company, expires_at, is_published)
                VALUES (?, 'fixture', ?, 'Synthetic Vacancy', 'Synthetic Company', '2099-12-31', ?)
            """, [(i, f"fixture-{i}", int(i <= 5)) for i in range(1, 9)])
            # Tehran midnight in winter is UTC 20:30. Day boundaries must use
            # completion, not the time when the claim started.
            db.executemany("""
                INSERT INTO publication_attempts
                (job_id, destination_id, status, started_at, message_id, completed_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, [
                (1, "-10011", "sent", "2026-12-29 20:28:00", 701, "2026-12-29 20:29:59"),
                (2, "-10011", "sent", "2026-12-29 20:29:59", 702, "2026-12-29 20:30:00"),
                (3, "-10022", "sent", "2026-12-30 20:29:00", 703, "2026-12-30 20:29:59"),
                (4, "-10011", "sent", "2026-12-30 20:29:00", 704, "2026-12-30 20:30:00"),
                # ID 5 is a legacy published flag without journal provenance.
                (6, "-10011", "sending", "2026-12-30 08:00:00", None, None),
                (7, "-10022", "sending", "2026-12-29 08:00:00", None, None),
            ])
            db.commit()

    def test_tehran_day_and_scope_and_no_source_changes(self):
        checksum = digest(self.db)
        before = set(self.root.iterdir())
        day = date(2026, 12, 30)
        scoped = publication_report(self.db, day, "-10011")
        self.assertEqual(scoped["confirmed_sent_on_day"], 1)
        self.assertEqual(scoped["confirmed_sent_snapshot"], 3)
        self.assertEqual(scoped["unresolved_started_on_day"], 1)
        self.assertEqual(scoped["unresolved_snapshot"], 1)
        self.assertEqual(scoped["global_unresolved_snapshot"], 2)
        self.assertEqual(scoped["global_legacy_published_without_journal"], 1)
        self.assertEqual(scoped["global_unpublished_without_journal_snapshot"], 1)
        all_destinations = publication_report(self.db, day)
        self.assertEqual(all_destinations["confirmed_sent_on_day"], 2)
        self.assertEqual(all_destinations["unresolved_snapshot"], 2)
        self.assertEqual(publication_report(self.db, date(2026, 12, 31), "-10011")["confirmed_sent_on_day"], 1)
        self.assertEqual(checksum, digest(self.db))
        self.assertEqual(before, set(self.root.iterdir()))

    def test_bundle_cli_and_redacted_fail_closed(self):
        bundle = self.root / "private-bundle"
        create_backup(self.db, bundle)
        output = io.StringIO()
        args = ["publication_report", "--bundle", str(bundle), "--day", "2026-12-30", "--production-only"]
        with patch("sys.argv", args), patch.dict(os.environ, {"TELEGRAM_PRODUCTION_CHAT_ID": "-10011"}), contextlib.redirect_stdout(output):
            main()
        value = json.loads(output.getvalue())
        self.assertEqual(value["confirmed_sent_on_day"], 1)
        self.assertNotIn("-10011", output.getvalue())
        self.assertNotIn(str(bundle), output.getvalue())
        self.assertNotIn("Synthetic", output.getvalue())
        errors = io.StringIO()
        with patch("sys.argv", args), patch.dict(os.environ, {"TELEGRAM_PRODUCTION_CHAT_ID": "private-fixture"}), contextlib.redirect_stderr(errors), self.assertRaises(SystemExit):
            main()
        self.assertNotIn("private-fixture", errors.getvalue())
        self.assertNotIn(str(bundle), errors.getvalue())

    def test_invalid_timestamp_is_visible_and_inconsistent_journal_rejected(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE publication_attempts SET completed_at='unknown' WHERE job_id=2")
            db.commit()
        value = publication_report(self.db, date(2026, 12, 30), "-10011")
        self.assertEqual(value["confirmed_sent_on_day"], 0)
        self.assertEqual(value["confirmed_sent_unknown_day"], 1)
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE jobs SET is_published=0 WHERE id=2")
            db.commit()
        with self.assertRaises(ValueError):
            publication_report(self.db, date(2026, 12, 30))

    def test_sidecar_and_missing_source_rejected_without_creation(self):
        missing = self.root / "missing.db"
        with self.assertRaises(OSError):
            publication_report(missing, date(2026, 12, 30))
        self.assertFalse(missing.exists())
        Path(str(self.db) + "-wal").touch()
        with self.assertRaises(ValueError):
            publication_report(self.db, date(2026, 12, 30))


if __name__ == "__main__":
    unittest.main()
