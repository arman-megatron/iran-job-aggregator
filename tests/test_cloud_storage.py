import importlib.util
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from storage.connection import CLOUD_DB, cloud_credentials, database_connection
from storage.database import initialize_database, ingest_jobs, get_pending_jobs, mark_published
from storage.publication import claim_publication, complete_publication, unresolved_attempts
from tools.cloud_storage_smoke import seed, verify, record, stored_status


ENV = {
    "TURSO_DATABASE_URL": "libsql://synthetic-example.aws-eu-central-1.turso.io",
    "TURSO_AUTH_TOKEN": "synthetic-token",
}


class TestCloudStorage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db_path = str(Path(tmp.name) / "test.db")

    @patch.dict(os.environ, {}, clear=True)
    def test_explicit_cloud_never_falls_back_to_local(self):
        with self.assertRaisesRegex(sqlite3.OperationalError, "missing"):
            initialize_database(CLOUD_DB)
        # Local mode remains available even without cloud credentials.
        initialize_database(self.db_path)
        self.assertTrue(Path(self.db_path).exists())

    @patch.dict(os.environ, ENV, clear=True)
    def test_credentials_reject_other_hosts_and_embedded_secrets(self):
        self.assertEqual(cloud_credentials(), tuple(ENV.values()))
        for url in ("libsql://outside.example", "file:///tmp/other.db",
                    "https://user:pass@trusted.turso.io",
                    "libsql://trusted.turso.io?token=abc"):
            with self.subTest(url=url), patch.dict(os.environ, {"TURSO_DATABASE_URL": url}):
                with self.assertRaisesRegex(sqlite3.OperationalError, "Invalid"):
                    cloud_credentials()

    @patch.dict(os.environ, ENV, clear=True)
    def test_remote_connection_uses_credentials_without_fallback(self):
        driver = Mock()
        driver.connect.side_effect = lambda **kwargs: sqlite3.connect(self.db_path)
        with patch.dict(sys.modules, {"libsql": driver}):
            seed("123")
            self.assertEqual(stored_status(record("123"), CLOUD_DB)[1], 1)
            verify("123")
            self.assertIsNone(stored_status(record("123"), CLOUD_DB))
        driver.connect.assert_called_with(
            database=ENV["TURSO_DATABASE_URL"], auth_token=ENV["TURSO_AUTH_TOKEN"])

    @patch.dict(os.environ, ENV, clear=True)
    def test_remote_exception_is_sanitized_and_rolled_back(self):
        driver = Mock()
        conn = driver.connect.return_value
        conn.execute.side_effect = RuntimeError("sensitive-token-value")
        with patch.dict(sys.modules, {"libsql": driver}):
            with self.assertRaisesRegex(sqlite3.OperationalError, "^Turso database operation failed\\.$"):
                initialize_database(CLOUD_DB)
        conn.rollback.assert_called_once()
        conn.close.assert_called_once()

    def test_smoke_isolated_from_unrelated_jobs(self):
        initialize_database(self.db_path)
        unrelated = record("456")
        ingest_jobs([unrelated], self.db_path)
        seed("123", self.db_path)
        verify("123", self.db_path)
        self.assertIsNone(stored_status(record("123"), self.db_path))
        self.assertEqual(len(get_pending_jobs(self.db_path, unrelated[0])), 1)

    @unittest.skipUnless(importlib.util.find_spec("libsql"), "optional libsql driver not installed")
    @patch.dict(os.environ, ENV, clear=True)
    def test_actual_libsql_driver_local_compatibility(self):
        import libsql
        original_connect = libsql.connect
        with patch.object(libsql, "connect", side_effect=lambda **kwargs: original_connect(self.db_path)):
            seed("123")
            verify("123")
            self.assertIsNone(stored_status(record("123"), CLOUD_DB))
            ingest_jobs([record("456")], CLOUD_DB)
            job = get_pending_jobs(CLOUD_DB, record("456")[0])[0]
            self.assertTrue(claim_publication(job[0], "-123", CLOUD_DB))
            self.assertEqual(len(unresolved_attempts(CLOUD_DB)), 1)
            complete_publication(job[0], 42, CLOUD_DB)
            self.assertEqual(unresolved_attempts(CLOUD_DB), [])
            self.assertEqual(get_pending_jobs(CLOUD_DB, record("456")[0]), [])


if __name__ == "__main__":
    unittest.main()
