import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from storage.database import initialize_database, ingest_jobs, get_pending_jobs
from storage.publication import claim_publication, complete_publication
from tools.database_backup import create_backup, restore_backup, SNAPSHOT, digest
from tools.recovery_reconcile import main, reconcile


class TestRecoveryReconcile(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "export.db"
        self.bundle = self.root / "bundle"
        self.restored = self.root / "restored.db"
        initialize_database(self.source)
        jobs = [("demo", str(i), f"Synthetic {i}", "Fixture Company", "Tehran",
                 "2099-12-31", None, None) for i in range(3)]
        ingest_jobs(jobs, self.source)
        first, second, _ = [row[0] for row in get_pending_jobs(self.source)]
        self.assertTrue(claim_publication(first, -1001, self.source))
        complete_publication(first, 111, self.source)
        self.assertTrue(claim_publication(second, -1001, self.source))
        create_backup(self.source, self.bundle)
        restore_backup(self.bundle, self.restored)

    def test_receipt_counts_and_never_approves_production(self):
        before = {p: digest(p) for p in (self.source, self.restored, self.bundle / SNAPSHOT)}
        result = reconcile(self.source, self.bundle, self.restored)
        self.assertEqual(result["local_reconciliation"], "verified")
        self.assertEqual(result["identical_table_rows"], {"jobs": 3, "publication_attempts": 2})
        self.assertEqual(result["counts"]["uncertain_attempts"], 1)
        self.assertEqual(result["source_freshness"], "not_verified")
        self.assertEqual(result["production_recovery"], "not_verified")
        self.assertFalse(result["production_change_authorized"])
        self.assertNotIn("Fixture Company", json.dumps(result))
        self.assertNotIn(str(self.root), json.dumps(result))
        self.assertEqual(before, {p: digest(p) for p in before})

    def test_same_counts_different_rows_fail(self):
        with contextlib.closing(sqlite3.connect(self.source)) as db:
            db.execute("UPDATE publication_attempts SET message_id=222 WHERE status='sent'")
            db.commit()
        with self.assertRaisesRegex(ValueError, "data differ"):
            reconcile(self.source, self.bundle, self.restored)

    def test_schema_change_fails(self):
        with contextlib.closing(sqlite3.connect(self.source)) as db:
            db.execute("CREATE INDEX different_idx ON jobs(title)")
            db.commit()
        with self.assertRaisesRegex(ValueError, "schema differ"):
            reconcile(self.source, self.bundle, self.restored)

    def test_modified_restore_fails(self):
        with contextlib.closing(sqlite3.connect(self.restored)) as db:
            db.execute("UPDATE jobs SET title='Altered'")
            db.commit()
        with self.assertRaisesRegex(ValueError, "does not match"):
            reconcile(self.source, self.bundle, self.restored)

    def test_same_file_and_sidecar_refused(self):
        with self.assertRaisesRegex(ValueError, "three distinct files"):
            reconcile(self.bundle / SNAPSHOT, self.bundle, self.restored)
        Path(str(self.source) + "-wal").touch()
        with self.assertRaisesRegex(ValueError, "standalone"):
            reconcile(self.source, self.bundle, self.restored)

    def test_cli_writes_new_receipt_only_and_sanitizes_failure(self):
        receipt = self.root / "private.json"
        args = ["--source", str(self.source), "--bundle", str(self.bundle),
                "--restored", str(self.restored), "--receipt", str(receipt)]
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(main(args), 0)
        before = receipt.read_bytes()
        self.assertFalse(json.loads(before)["production_change_authorized"])
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as exc:
            main(args)
        self.assertEqual(exc.exception.code, 1)
        self.assertEqual(before, receipt.read_bytes())
        self.assertNotIn(str(self.root), stdout.getvalue() + stderr.getvalue())

    def test_cli_no_receipt_for_mismatch(self):
        receipt = self.root / "mismatch.json"
        with contextlib.closing(sqlite3.connect(self.source)) as db:
            db.execute("UPDATE jobs SET title='Different'")
            db.commit()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["--source", str(self.source), "--bundle", str(self.bundle),
                  "--restored", str(self.restored), "--receipt", str(receipt)])
        self.assertFalse(receipt.exists())


if __name__ == "__main__":
    unittest.main()
