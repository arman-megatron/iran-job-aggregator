"""Incident regression cases. No live credentials, messages or writes."""
import io
import json
import os
import sqlite3
import unittest
from contextlib import nullcontext, redirect_stdout
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from tools import ops_health as ops

NOW = datetime(2026, 12, 31, 16, tzinfo=UTC)
ENV = {"TELEGRAM_BOT_TOKEN": "fixture", "TELEGRAM_PRODUCTION_SOURCE_CHAT_ID": "-1003",
       "TELEGRAM_PRODUCTION_CHAT_ID": "-1004", "TELEGRAM_PARTNER_CHAT_IDS": "-1005",
       "GH_TOKEN": "fixture", "GITHUB_REPOSITORY": "owner/repo", "GITHUB_ACTIONS": "true"}


@patch.dict(os.environ, ENV, clear=True)
class SupplyHealth(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE jobs(source,source_id,is_published,expires_at);
            CREATE TABLE publication_attempts(status,destination_id,started_at,completed_at);
            INSERT INTO publication_attempts VALUES ('sent','-1004',NULL,'2026-12-30 19:26:20');
            INSERT INTO jobs VALUES ('telegram','-77:2',0,'2027-01-01'),
                                    ('curated-link','-1003:old',0,'2026-12-30');
        """)
        self.enterContext(patch.object(ops, "database_connection", return_value=nullcontext(self.db)))
        self.preflight = self.enterContext(patch.object(ops, "verify_connection", return_value=0))
        self.batch = self.enterContext(patch.object(ops, "collect_batch", return_value=[]))
        self.response = self.enterContext(patch.object(ops.requests, "get")).return_value
        self.response.status_code = 200

    def execute(self, minutes, expected, conclusion="success", active=False):
        runs = [{"created_at": (NOW - timedelta(minutes=minutes)).isoformat(),
                 "status": "completed", "conclusion": conclusion}]
        if active:
            runs.append({"created_at": NOW.isoformat(), "status": "queued", "conclusion": None})
        self.response.json.return_value = {"workflow_runs": runs}
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(ops.run(NOW), expected, log.getvalue())
        for private in ("fixture", "-1003", "-1004", "-1005", "jobinja:private"):
            self.assertNotIn(private, log.getvalue())
        return {r["check"]: r for r in map(json.loads, filter(
            lambda line: line.startswith("{"), log.getvalue().splitlines()))}

    def test_idle_delay_warns_and_preserves_the_observed_gap(self):
        self.db.execute("PRAGMA query_only=ON")
        for minutes in (180, 186, 204, 278, 325, 719):
            rows = self.execute(minutes, 0)
            self.assertEqual(rows["supply"]["status"], "no_current_input")
            schedule = rows["cloud_schedule"]
            self.assertEqual((schedule["level"], schedule["status"]), ("warning", "stale"))
            self.assertEqual(schedule["schedule_age_minutes"], minutes)
        self.assertEqual(self.execute(720, 1)["cloud_schedule"]["level"], "error")
        self.assertEqual(self.execute(300, 1, "failure")["cloud_schedule"]["status"], "last_failed")
        self.assertEqual(self.execute(300, 1, active=True)["cloud_schedule"]["status"], "stale_success")

    def test_unconsumed_or_unknown_updates_cannot_establish_idle(self):
        for count in (1, -1, None, False, "0"):
            self.preflight.return_value = count
            self.assertEqual(self.execute(200, 1)["cloud_schedule"]["level"], "error")
        self.preflight.side_effect = SystemExit("fixture")
        self.assertEqual(self.execute(325, 1)["telegram"]["status"], "check_failed")

    def test_preflight_failure_stage_survives_redaction(self):
        self.preflight.side_effect = ops.PreflightFailure("PUBLIC_CHAT_API_403", "fixture")
        rows = self.execute(325, 1)
        self.assertEqual(rows["telegram"]["preflight_stage"], "PUBLIC_CHAT_API_403")

    def test_current_batch_before_ingestion_and_after_send(self):
        self.batch.return_value = [("curated-link", "-1003:jobinja:private")]
        self.assertEqual(self.execute(190, 1)["supply"]["unpublished_current"], 1)
        self.db.execute("INSERT INTO jobs VALUES ('curated-link','-1003:jobinja:private',1,'2026-12-31')")
        self.assertEqual(self.execute(190, 0)["supply"]["status"], "batch_exhausted")

    def test_pending_or_unproven_state_never_relaxes_alert(self):
        for source, key in (("telegram", "-1003:1"), ("telegram", "-1005:2"),
                            ("curated-link", "-1003:3"), ("web:example.test", "4")):
            self.db.execute("INSERT INTO jobs VALUES (?,?,0,'2026-12-31')", (source, key))
            self.assertEqual(self.execute(180, 1)["supply"]["pending_rows"], 1)
            self.db.execute("DELETE FROM jobs WHERE source_id=?", (key,))
        self.db.execute("INSERT INTO publication_attempts VALUES ('sending','-1004','2026-12-31 15:30:00',NULL)")
        self.assertEqual(self.execute(200, 1)["turso_journal"]["status"], "review_required")
        self.db.execute("DROP TABLE jobs")
        self.assertEqual(self.execute(10, 1)["supply"]["status"], "check_failed")
