from contextlib import closing, redirect_stderr
import io
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from storage.database import initialize_database, ingest_jobs
from storage.publication import claim_publication, complete_publication
from tools.restore_check import check, main


class RestoreCheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.ref = root / "reference.db"
        self.export = root / "export.db"
        self.bundle = root / "bundle"
        self.dest = root / "restored.db"
        initialize_database(self.ref)
        ingest_jobs([("demo", str(i), f"PrivateFixture {i}", "Example",
                      "Tehran", "2099-12-31", None, None) for i in range(2)], self.ref)
        self.assertTrue(claim_publication(1, -101, self.ref))
        complete_publication(1, 123, self.ref)
        self.assertTrue(claim_publication(2, -101, self.ref))
        shutil.copyfile(self.ref, self.export)

    def test_equal_with_open_claim_never_authorizes_release(self):
        result = check(self.ref, self.export, self.bundle, self.dest)
        self.assertTrue(result["reference_matches"])
        self.assertEqual(result["counts"]["uncertain_attempts"], 1)
        self.assertFalse(result["snapshot_freshness_verified"])
        self.assertFalse(result["production_recovery_verified"])
        self.assertFalse(result["release_authorized"])
        self.assertNotIn("PrivateFixture", json.dumps(result))

    def test_new_confirmation_missing_from_export(self):
        complete_publication(2, 124, self.ref)
        with self.assertRaises(ValueError):
            check(self.ref, self.export, self.bundle, self.dest)

    def test_equal_counts_changed_message(self):
        with closing(sqlite3.connect(self.ref)) as db:
            db.execute("UPDATE publication_attempts SET message_id=999 WHERE status='sent'")
            db.commit()
        with self.assertRaises(ValueError):
            check(self.ref, self.export, self.bundle, self.dest)

    def test_same_input_rejected_before_backup_without_path_disclosure(self):
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as exc:
            main(["--reference", str(self.ref), "--export", str(self.ref),
                  "--bundle", str(self.bundle), "--destination", str(self.dest)])
        self.assertEqual(exc.exception.code, 1)
        self.assertNotIn(str(self.ref), err.getvalue())
        self.assertFalse(self.bundle.exists())
