from contextlib import closing
from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest
from storage.database import initialize_database, ingest_jobs
from storage.publication import claim_publication
from tools.database_backup import digest
from tools.recovery_drill import drill, compare_export


class RecoveryDrillTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source, self.restored = self.root / "export.db", self.root / "restored.db"
        self.bundle = self.root / "bundle"
        initialize_database(self.source)
        ingest_jobs([("demo", "fixture", "Fixture", "Example Employer",
                      "Tehran", date.today().isoformat(), None, None)], self.source)
        claim_publication(1, -123, self.source)

    def test_roundtrip_preserves_exact_rows_and_uncertainty(self):
        original = digest(self.source)
        evidence = drill(self.source, self.bundle, self.restored)
        self.assertEqual(digest(self.source), original)
        self.assertTrue(evidence["jobs_and_journal_rows_equal"])
        self.assertEqual(evidence["counts"]["uncertain_attempts"], 1)
        self.assertFalse(evidence["production_recovery_verified"])

    def test_same_counts_different_data_fails(self):
        drill(self.source, self.bundle, self.restored)
        with closing(sqlite3.connect(self.restored)) as db:
            db.execute("UPDATE jobs SET title='changed'")
            db.commit()
        with self.assertRaisesRegex(ValueError, "row mismatch"):
            compare_export(self.source, self.restored)

    def test_schema_difference_fails(self):
        drill(self.source, self.bundle, self.restored)
        with closing(sqlite3.connect(self.restored)) as db:
            db.execute("CREATE INDEX other_index ON jobs(title)")
            db.commit()
        with self.assertRaisesRegex(ValueError, "schema mismatch"):
            compare_export(self.source, self.restored)

    def test_no_overwrite_and_same_file_rejected(self):
        with self.assertRaises(ValueError):
            compare_export(self.source, self.source)
        self.restored.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            drill(self.source, self.bundle, self.restored)
        self.assertEqual(self.restored.read_bytes(), b"keep")

    def test_unsealed_source_rejected(self):
        Path(str(self.source) + "-wal").touch()
        with self.assertRaises(ValueError):
            drill(self.source, self.bundle, self.restored)
        self.assertFalse(self.bundle.exists())
