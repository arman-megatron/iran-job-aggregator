import contextlib
from datetime import UTC, datetime
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from storage.database import initialize_database
from tools.database_backup import create_backup, digest
from tools.reconciliation_triage import main, reconciliation_triage


class ReconciliationTriageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "private.sqlite3"
        self.now = datetime(2026, 12, 30, 12, tzinfo=UTC)
        initialize_database(self.path)
        with contextlib.closing(sqlite3.connect(self.path)) as db:
            db.executemany("""
                INSERT INTO jobs (id, source, source_id, title, company, expires_at, is_published)
                VALUES (?, 'fixture', ?, 'Synthetic Vacancy', 'Synthetic Company', '2099-12-31', ?)
            """, [(i, f"fixture-{i}", int(i == 1)) for i in range(1, 7)])
            db.executemany("""
                INSERT INTO publication_attempts (job_id, destination_id, status,
                    started_at, message_id, completed_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, [
                (1, "-10011", "sent", "2026-12-30 08:00:00", 71, "2026-12-30 08:00:02"),
                (2, "-10011", "sending", "2026-12-30 09:00:00", None, None),
                (3, "-10011", "sending", "2026-12-30 09:01:00", None, None),
                (4, "-10022", "sending", "2026-12-30 09:00:00", None, None),
                (5, "-10011", "sending", "2026-12-30 09:02:00", None, None),
            ])
            db.commit()

    def observation(self, job, outcome, message=None, *, destination="-10011",
                    time="2026-12-30T10:00:00Z"):
        return dict(job_id=job, destination_id=destination, observed_at=time,
                    outcome=outcome, message_id=message)

    def evidence(self, *observations):
        return {"snapshot_sha256": digest(self.path), "observations": list(observations)}

    def test_partial_evidence_is_count_only_and_never_approves(self):
        checksum = digest(self.path)
        before = set(self.root.iterdir())
        evidence = self.evidence(
            self.observation(2, "reported_found", 72),
            self.observation(3, "reported_absent"),
            self.observation(4, "inconclusive", destination="-10022"),
        )
        result = reconciliation_triage(self.path, evidence, now=self.now)
        self.assertEqual(result["unresolved_claims"], 4)
        counts = result["triage_counts"]
        self.assertEqual(sum(counts.values()), 4)
        for key in ("reported_found", "reported_absent", "inconclusive", "no_observation"):
            self.assertEqual(counts[key], 1)
        self.assertTrue(result["snapshot_journal_blocks_publication"])
        for key in ("live_state_verified", "recovery_authorized", "retry_authorized", "release_authorized"):
            self.assertFalse(result[key])
        self.assertNotIn("-10011", json.dumps(result))
        self.assertNotIn("Synthetic", json.dumps(result))
        self.assertNotIn(checksum, json.dumps(result))
        self.assertEqual(checksum, digest(self.path))
        self.assertEqual(before, set(self.root.iterdir()))

    def test_conflicting_found_evidence_not_reported_as_found(self):
        result = reconciliation_triage(self.path, self.evidence(
            self.observation(2, "reported_found", 71),
            self.observation(3, "reported_found", 72),
            self.observation(5, "reported_found", 72),
            self.observation(4, "reported_found", 71, destination="-10022"),
        ), now=self.now)
        self.assertEqual(result["triage_counts"]["conflicting_message_evidence"], 3)
        self.assertEqual(result["triage_counts"]["reported_found"], 1)
        self.assertTrue(result["snapshot_journal_blocks_publication"])

    def test_stale_mismatched_and_malformed_evidence_fails_closed(self):
        cases = [
            {"snapshot_sha256": "0"*64, "observations": []},
            self.evidence(self.observation(2, "reported_absent", destination="-10022")),
            self.evidence(self.observation(2, "reported_absent"), self.observation(2, "reported_absent")),
            self.evidence(self.observation(1, "reported_absent")),
            self.evidence(self.observation(2, "reported_found", True)),
            self.evidence(self.observation(2, "reported_absent", 71)),
            self.evidence(self.observation(2, "reported_absent", time="2026-12-30T08:00:00Z")),
            self.evidence(self.observation(2, "reported_absent", time="2026-12-30T13:00:00Z")),
            self.evidence(self.observation(2, "reported_absent", time="2026-12-30T10:00:00")),
        ]
        for evidence in cases:
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                reconciliation_triage(self.path, evidence, now=self.now)

    def test_bad_claim_clock_is_held_even_without_observations(self):
        with contextlib.closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE publication_attempts SET started_at='unknown' WHERE job_id=2")
            db.commit()
        result = reconciliation_triage(self.path, now=self.now)
        self.assertEqual(result["triage_counts"]["unusable_claim_time"], 1)
        self.assertEqual(result["triage_counts"]["no_observation"], 3)
        self.assertTrue(result["snapshot_journal_blocks_publication"])

    def test_even_no_unresolved_claim_does_not_authorize_recovery(self):
        with contextlib.closing(sqlite3.connect(self.path)) as db:
            db.execute("DELETE FROM publication_attempts WHERE status='sending'")
            db.commit()
        result = reconciliation_triage(self.path, now=self.now)
        self.assertEqual(result["unresolved_claims"], 0)
        self.assertFalse(result["snapshot_journal_blocks_publication"])
        self.assertFalse(result["live_state_verified"])
        self.assertFalse(result["recovery_authorized"])

    def test_cli_bundle_and_redacted_failure(self):
        bundle = self.root / "private-bundle"
        create_backup(self.path, bundle)
        output = io.StringIO()
        with patch("sys.argv", ["triage", "--bundle", str(bundle)]), contextlib.redirect_stdout(output):
            main()
        self.assertEqual(json.loads(output.getvalue())["unresolved_claims"], 4)
        self.assertNotIn(str(bundle), output.getvalue())
        private_evidence = self.root / "private-evidence.json"
        private_evidence.write_text('{"private":"secret-content","private":null}', encoding="utf-8")
        error = io.StringIO()
        with patch("sys.argv", ["triage", "--bundle", str(bundle), "--evidence", str(private_evidence)]), contextlib.redirect_stderr(error):
            with self.assertRaises(SystemExit) as exc:
                main()
            self.assertEqual(exc.exception.code, 1)
        self.assertNotIn("secret-content", error.getvalue())
        self.assertNotIn(str(private_evidence), error.getvalue())

    def test_duplicate_confirmed_message_identity_fails_closed(self):
        with contextlib.closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE jobs SET is_published=1 WHERE id=2")
            db.execute("UPDATE publication_attempts SET status='sent', message_id=71, "
                       "completed_at='2026-12-30 09:00:02' WHERE job_id=2")
            db.commit()
        with self.assertRaises(ValueError):
            reconciliation_triage(self.path, now=self.now)

    def test_sidecar_and_inconsistent_journal_fail_closed(self):
        Path(str(self.path) + "-wal").touch()
        with self.assertRaises(ValueError):
            reconciliation_triage(self.path, now=self.now)
        Path(str(self.path) + "-wal").unlink()
        with contextlib.closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE jobs SET is_published=1 WHERE id=2")
            db.commit()
        with self.assertRaises(ValueError):
            reconciliation_triage(self.path, now=self.now)


if __name__ == "__main__":
    unittest.main()
