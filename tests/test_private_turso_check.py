import importlib.util
import io
import json
from contextlib import closing, redirect_stderr
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

from storage.database import initialize_database
from tools import private_turso_check as check


class PrivateDrill(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "example.db"
        initialize_database(self.db)
        with closing(sqlite3.connect(self.db)) as db:
            db.executemany("INSERT INTO jobs(source, source_id, title, company, expires_at) VALUES (?,?,?,?,'2099-12-31')",
                           [("test", str(i), "private-title", "test") for i in range(101)])
            db.commit()

    def test_second_page_mismatch(self):
        restored = self.root / "other.db"
        shutil.copyfile(self.db, restored)
        with closing(sqlite3.connect(self.db)) as remote:
            check.compare_live(remote, restored)
            remote.execute("UPDATE jobs SET title='changed' WHERE id=101")
            with self.assertRaises(ValueError):
                check.compare_live(remote, restored)

    def test_offline_export_and_comparison(self):
        def fake(*args):
            if args[1] == "show":
                return "libsql://fixture.turso.io"
            if args[1] == "export":
                shutil.copyfile(self.db, args[-1])
                return ""
            self.assertEqual(args, ("db", "tokens", "create", "fixture", "--read-only",
                                    "--expiration", "15m"))
            return "dummy"
        driver = Mock()
        driver.connect.side_effect = lambda **kwargs: sqlite3.connect(self.db)
        with patch.dict(sys.modules, {"libsql": driver}), patch.object(check, "cli", fake):
            result = check.run("fixture", self.root)
        self.assertTrue(result["live_comparison_equal"])
        self.assertFalse(result["release_authorized"])
        self.assertNotIn("private", json.dumps(result))

    def test_failure_is_redacted(self):
        out = io.StringIO()
        with patch.object(sys, "argv", ["test", "--vault", "x", "--database", "fixture"]), \
                patch.object(check, "run", side_effect=ValueError("private")), \
                redirect_stderr(out), self.assertRaises(SystemExit):
            check.main()
        self.assertNotIn("private", out.getvalue())

    @unittest.skipUnless(importlib.util.find_spec("libsql"), "optional driver")
    def test_driver_on_local_copy(self):
        import libsql
        copy = self.root / "other.db"
        shutil.copyfile(self.db, copy)
        with closing(libsql.connect(database=str(copy))) as remote:
            check.compare_live(remote, self.db)

    def wal_export(self):
        target = self.root / "export.db"
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA wal_autocheckpoint=0")
            db.execute("UPDATE jobs SET title='committed in WAL' WHERE id=101")
            db.commit()
            for suffix in ("", "-wal"):
                shutil.copyfile(str(self.db) + suffix, str(target) + suffix)
        return target, Path(str(target) + "-wal")

    def test_wal_only_update_survives_without_touching_inputs(self):
        export, wal = self.wal_export()
        before = (export.read_bytes(), wal.read_bytes())
        out = self.root / "isolated.db"
        check.restore_export(export, self.root / "bundle", out)
        with closing(sqlite3.connect(out)) as db:
            self.assertEqual(db.execute("SELECT title FROM jobs WHERE id=101").fetchone(),
                             ("committed in WAL",))
        self.assertEqual((export.read_bytes(), wal.read_bytes()), before)

    def test_reject_incomplete_wal(self):
        export, wal = self.wal_export()
        wal.write_bytes(wal.read_bytes()[:-1])
        with self.assertRaises((ValueError, sqlite3.Error)):
            check.restore_export(export, self.root / "bundle", self.root / "isolated.db")
        self.assertFalse((self.root / "bundle").exists())

    def test_refuse_log_format(self):
        Path(str(self.db) + "-log").touch()
        with self.assertRaises(ValueError):
            check.restore_export(self.db, self.root / "bundle", self.root / "isolated.db")

    def test_explicit_daily_token_stays_read_only(self):
        with patch.object(check, "cli", return_value="dummy") as cli:
            check.comparison_token("fixture", "1d")
            cli.assert_called_once_with("db", "tokens", "create", "fixture",
                                        "--read-only", "--expiration", "1d")

    def test_no_automatic_extension_or_unbounded_expiry(self):
        with patch.object(check, "cli", side_effect=ValueError("expiration")) as cli:
            with self.assertRaises(ValueError):
                check.comparison_token("fixture", "15m")
            for lifetime in ("never", "7d", "", None):
                with self.assertRaises(ValueError):
                    check.comparison_token("fixture", lifetime)
            self.assertEqual(cli.call_count, 1)
