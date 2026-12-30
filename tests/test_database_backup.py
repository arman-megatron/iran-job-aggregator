import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from storage.database import initialize_database, ingest_jobs, get_pending_jobs, mark_published
from storage.publication import (claim_publication, complete_publication,
                                 require_no_uncertain_publication, PublicationReviewRequired)
from tools.database_backup import create_backup, verify_backup, restore_backup, SNAPSHOT, MANIFEST


class TestDatabaseBackup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source.db"
        self.bundle = self.root / "bundle"
        self.restored = self.root / "restored.db"
        initialize_database(self.source)
        self.jobs = [
            ("demo", str(i), f"Synthetic vacancy {i}", "Example Employer",
             "Tehran", "2099-12-31", None, None)
            for i in range(1, 5)
        ]
        self.assertEqual(ingest_jobs(self.jobs, self.source)["inserted"], 4)
        ids = [row[0] for row in get_pending_jobs(self.source)]
        self.assertTrue(claim_publication(ids[0], -1001, self.source))
        complete_publication(ids[0], 123, self.source)
        mark_published(ids[1], self.source)  # Legacy publication without journal.
        self.assertTrue(claim_publication(ids[2], -1001, self.source))

    def test_roundtrip_preserves_history_and_uncertainty(self):
        expected = create_backup(self.source, self.bundle)
        self.assertEqual(expected["counts"], {
            "jobs": 4, "published": 2, "sent_attempts": 1,
            "uncertain_attempts": 1, "published_without_journal": 1,
        })
        self.assertEqual(verify_backup(self.bundle), expected)
        self.assertEqual(restore_backup(self.bundle, self.restored), expected)
        with sqlite3.connect(self.source) as original, sqlite3.connect(self.restored) as restored:
            for table in ("jobs", "publication_attempts"):
                self.assertEqual(original.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall(),
                                 restored.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall())
            self.assertEqual(original.execute("SELECT * FROM sqlite_master ORDER BY name").fetchall(),
                             restored.execute("SELECT * FROM sqlite_master ORDER BY name").fetchall())
        self.assertEqual(ingest_jobs(self.jobs, self.restored)["duplicate"], 4)
        with self.assertRaises(PublicationReviewRequired):
            require_no_uncertain_publication(self.restored)
        self.assertEqual(verify_backup(self.bundle), expected)

    def test_snapshot_includes_uncheckpointed_committed_wal(self):
        with sqlite3.connect(self.source) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("PRAGMA wal_autocheckpoint=0")
            writer.execute("UPDATE jobs SET title='WAL fixture' WHERE id=1")
            writer.commit()
            self.assertTrue(Path(str(self.source) + "-wal").exists())
            create_backup(self.source, self.bundle)
            restore_backup(self.bundle, self.restored)
            with sqlite3.connect(self.restored) as recovered:
                self.assertEqual(recovered.execute("SELECT title FROM jobs WHERE id=1").fetchone(),
                                 ("WAL fixture",))

    def test_no_overwrites(self):
        create_backup(self.source, self.bundle)
        self.restored.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            restore_backup(self.bundle, self.restored)
        self.assertEqual(self.restored.read_bytes(), b"keep")
        with self.assertRaises(FileExistsError):
            create_backup(self.source, self.bundle)
        with self.assertRaises(FileExistsError):
            restore_backup(self.bundle, self.source)
        self.assertEqual(verify_backup(self.bundle)["counts"]["jobs"], 4)

    def test_tampered_snapshot_is_rejected(self):
        create_backup(self.source, self.bundle)
        with (self.bundle / SNAPSHOT).open("ab") as out:
            out.write(b"tamper")
        with self.assertRaises(ValueError):
            restore_backup(self.bundle, self.restored)
        self.assertFalse(self.restored.exists())

    def test_wrong_manifest_is_rejected(self):
        create_backup(self.source, self.bundle)
        path = self.bundle / MANIFEST
        manifest = json.loads(path.read_text())
        manifest["counts"]["jobs"] = 99
        path.write_text(json.dumps(manifest))
        with self.assertRaises(ValueError):
            verify_backup(self.bundle)

    def test_missing_and_inconsistent_source_fail_closed(self):
        missing = self.root / "missing.db"
        with self.assertRaises(FileNotFoundError):
            create_backup(missing, self.root / "missing_bundle")
        self.assertFalse(missing.exists())
        with sqlite3.connect(self.source) as db:
            db.execute("UPDATE jobs SET is_published=0 WHERE id=1")
        with self.assertRaises(ValueError):
            create_backup(self.source, self.bundle)
        self.assertFalse((self.bundle / MANIFEST).exists())

    def test_orphaned_attempt_cannot_be_backed_up(self):
        with sqlite3.connect(self.source) as db:
            db.execute("INSERT INTO publication_attempts (job_id, destination_id, status) "
                       "VALUES (999, '-1001', 'sending')")
        with self.assertRaises(ValueError):
            create_backup(self.source, self.bundle)
        self.assertFalse((self.bundle / MANIFEST).exists())

    def test_sidecar_blocks_restore_without_touching_destination(self):
        create_backup(self.source, self.bundle)
        Path(str(self.restored) + "-wal").touch()
        with self.assertRaises(ValueError):
            restore_backup(self.bundle, self.restored)
        self.assertFalse(self.restored.exists())


if __name__ == "__main__":
    unittest.main()
