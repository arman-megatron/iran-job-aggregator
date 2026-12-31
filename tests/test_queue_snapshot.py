from contextlib import closing
from datetime import UTC, datetime
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from storage.database import initialize_database
from tools.database_backup import digest
from tools.queue_snapshot import load_policy, simulate


NOW = datetime(2026, 12, 30, 8, tzinfo=UTC)


class QueueSnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "snapshot.db"
        initialize_database(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            for i in range(1, 5):
                card = {"title": f"Role {i}", "company": "Fixture Corp",
                        "location": "Tehran", "experience": "2 years"}
                db.execute("""INSERT INTO jobs
                    (id, source, source_id, title, company, city, expires_at, origin_url, card_json)
                    VALUES (?, 'curated-link', ?, ?, ?, 'Tehran', '2026-12-30', ?, ?)""",
                           (i, f"-1001:jobinja:zz{i}", card["title"], card["company"],
                            f"https://jobinja.ir/companies/fixture/jobs/zz{i}/role", json.dumps(card)))
            db.commit()
        self.policy_doc = dict(enabled=True, daily_cap=3, min_gap_minutes=15, windows=[[0, 1440]])

    def evidence(self, ids=(1, 2)):
        return {"snapshot_sha256": digest(self.path),
                "candidates": [dict(job_id=i, queued_at=f"2026-12-30T07:0{i}:00Z",
                                    reviewed_on_utc="2026-12-30", facts_verified=True) for i in ids]}

    def report(self, ids=(1, 2)):
        return simulate(self.path, self.evidence(ids), load_policy(self.policy_doc),
                        now=NOW, destination_id="-123", intake_id="-1001")

    def test_ready_once_and_unchecked_pending_distinct(self):
        original = digest(self.path)
        r = self.report()
        self.assertEqual(r["advisory_selected_count"], 1)
        self.assertEqual(r["unreviewed_snapshot_curated_unpublished"], 2)
        self.assertEqual(r["reason_counts"], {"ready": 1, "cycle_limit": 1})
        self.assertEqual(digest(self.path), original)
        self.assertIsNone(r["live_queue_size"])
        self.assertFalse(r["release_authorized"])

    def test_global_uncertainty_blocks_even_other_destination(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("INSERT INTO publication_attempts (job_id,destination_id,status,started_at) "
                       "VALUES(3,'-456','sending','2026-12-30 07:50:00')")
            db.commit()
        self.assertEqual(self.report()["reason_counts"], {"review_required": 2})

    def test_actual_journal_pacing_and_cap(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE jobs SET is_published=1 WHERE id=3")
            db.execute("INSERT INTO publication_attempts VALUES"
                       "(3,'-123','sent','2026-12-30 07:54:00',10,'2026-12-30 07:55:00')")
            db.commit()
        self.assertEqual(self.report()["reason_counts"], {"minimum_gap": 2})
        self.policy_doc["daily_cap"] = 1
        self.assertEqual(self.report()["reason_counts"], {"daily_cap": 2})

    def test_legacy_send_blocks_unknown_history(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE jobs SET is_published=1 WHERE id=3")
            db.commit()
        self.assertEqual(self.report()["reason_counts"], {"review_required": 2})

    def test_stale_evidence_holds_and_nonmatching_digest_fails(self):
        evidence = self.evidence()
        evidence["candidates"][0]["reviewed_on_utc"] = "2026-12-29"
        policy = load_policy(self.policy_doc)
        r = simulate(self.path, evidence, policy, now=NOW, destination_id="-123", intake_id="-1001")
        self.assertEqual(r["reason_counts"], {"ready": 1, "current_verified_review_required": 1})
        evidence["snapshot_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            simulate(self.path, evidence, policy, now=NOW, destination_id="-123", intake_id="-1001")

    def test_missing_id_repeated_id_and_short_gap_rejected(self):
        with self.assertRaises(ValueError):
            self.report((1, 1))
        with self.assertRaises(ValueError):
            self.report((9,))
        self.policy_doc["min_gap_minutes"] = 14
        with self.assertRaises(ValueError):
            load_policy(self.policy_doc)

    def test_published_cross_match_excluded(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE jobs SET is_published=1, origin_url=(SELECT origin_url FROM jobs WHERE id=1) WHERE id=3")
            db.execute("INSERT INTO publication_attempts VALUES"
                       "(3,'-123','sent','2026-12-30 07:00:00',10,'2026-12-30 07:01:00')")
            db.commit()
        self.assertEqual(self.report()["reason_counts"], {"ready": 1, "cross_source_published_match": 1})

    def test_other_intake_is_out_of_scope(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE jobs SET source_id='-999:jobinja:zz1' WHERE id=1")
            db.commit()
        with self.assertRaises(ValueError):
            self.report()
        self.assertEqual(self.report((2,))["snapshot_curated_unpublished"], 3)
