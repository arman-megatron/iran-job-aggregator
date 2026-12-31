import base64
import io
import json
import os
import sqlite3
import unittest
from contextlib import redirect_stdout, nullcontext
from datetime import datetime, UTC, timedelta
from unittest.mock import patch

from tools import ops_health as ops

NOW = datetime(2026, 12, 29, 10, tzinfo=UTC)
ENV = {"GITHUB_ACTIONS": "true", "GH_TOKEN": "fixture_secret",
       "GITHUB_REPOSITORY": "owner/repo", "TELEGRAM_PRODUCTION_CHAT_ID": "-1001"}


@patch.dict(os.environ, ENV, clear=True)
class TestHealth(unittest.TestCase):
    def test_turso_expiry_hints(self):
        def token(payload):
            body = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
            return "e30." + body + ".fixture_secret"

        soon = int((NOW + timedelta(days=4)).timestamp())
        near = token('{"exp":%d}' % soon)
        for value, metadata, expected in (
                (near, "", "due_soon"),
                (near, "2027-03-01", "due_soon"),
                (near, "2026-12-29", "due"),
                (near, "invalid", "invalid_metadata"),
                (token('{}'), "", "no_exp_claim"),
                (token('{}'), "2027-05-01", "ok"),
                (token('{"exp":true}'), "", "unknown"),
                (token('{"exp":1e500}'), "", "unknown"),
                (token('{"exp":0}'), "", "due"),
                (token('not json'), "", "unknown"),
                ("opaque", "2026-12-28", "due"),
                (near + "a" * 17000, "", "unknown")):
            with self.subTest(expected=expected), patch.dict(os.environ, {
                    "TURSO_AUTH_TOKEN": value, "TURSO_TOKEN_EXPIRES_ON": metadata}):
                metrics = {}
                self.assertEqual(ops.turso_expiry(NOW.date(), metrics), expected)
                self.assertNotIn("fixture_secret", str(metrics))
                if metadata == "2027-03-01":
                    self.assertTrue(metrics["dates_differ"])
                if metadata == "2027-05-01":
                    self.assertEqual(metrics["claim_status"], "no_exp_claim")

    def test_expiry_boundaries(self):
        for value, expected in ((None, "unknown"), ("fixture_secret", "invalid_metadata"),
                                ("2026-02-31", "invalid_metadata"), ("2026-12-29", "due"),
                                ("2027-01-05", "due_soon"), ("2027-01-06", "ok")):
            self.assertEqual(ops.expiry(value, NOW.date()), expected)

    def test_conflicting_future_dates_warn_using_earlier_date(self):
        body = json.dumps({"exp": int((NOW + timedelta(days=14)).timestamp())})
        token = "e30." + base64.urlsafe_b64encode(body.encode()).decode().rstrip("=") + ".private"
        with patch.dict(os.environ, {"TURSO_AUTH_TOKEN": token,
                                     "TURSO_TOKEN_EXPIRES_ON": "2027-01-30"}):
            metrics = {}
            self.assertEqual(ops.turso_expiry(NOW.date(), metrics), "check_dates")
            self.assertTrue(metrics["dates_differ"])
            self.assertEqual(metrics["days_until_deadline"], 14)

    @patch("tools.ops_health.supply", new=lambda today, metrics: "no_current_input")
    @patch("tools.ops_health.schedule", return_value="ok")
    @patch("tools.ops_health.journal", return_value="ok")
    @patch("tools.ops_health.telegram", return_value="ok")
    def test_rotation_drill_offline(self, telegram, journal, schedule):
        def execute(expected):
            log = io.StringIO()
            with redirect_stdout(log):
                self.assertEqual(ops.run(NOW), expected)
            self.assertNotIn("fixture_secret", log.getvalue())
            rows = [json.loads(line) for line in log.getvalue().splitlines() if line.startswith("{")]
            return {row["check"]: row for row in rows}

        os.environ.update(TELEGRAM_TOKEN_REVIEW_ON="2026-12-29",
                          TURSO_TOKEN_REVIEW_ON="2027-01-04",
                          TURSO_AUTH_TOKEN="fixture_secret", TELEGRAM_BOT_TOKEN="fixture_secret")
        initial = execute(0)
        self.assertEqual(initial["telegram_review"]["status"], "review_due")
        self.assertEqual(initial["turso_review"]["status"], "review_soon")
        self.assertEqual(initial["telegram_expiry"]["status"], "unknown")
        self.assertEqual(initial["turso_expiry"]["status"], "unknown")
        os.environ.update(TELEGRAM_TOKEN_EXPIRES_ON="2026-12-30",
                          TURSO_TOKEN_EXPIRES_ON="2026-12-31")
        imminent = execute(1)
        self.assertEqual(imminent["telegram_expiry"]["status"], "due_tomorrow")
        self.assertEqual(imminent["telegram_expiry"]["level"], "error")
        self.assertEqual(imminent["turso_expiry"]["level"], "warning")
        os.environ.update(TELEGRAM_BOT_TOKEN="new_fixture_secret", TURSO_AUTH_TOKEN="new_fixture_secret",
                          TELEGRAM_TOKEN_REVIEW_ON="2027-02-01", TURSO_TOKEN_REVIEW_ON="2027-02-01",
                          TELEGRAM_TOKEN_EXPIRES_ON="", TURSO_TOKEN_EXPIRES_ON="2027-02-01")
        telegram.side_effect = SystemExit("fixture_secret")
        self.assertEqual(execute(1)["telegram"]["status"], "check_failed")
        telegram.side_effect = None
        final = execute(0)
        self.assertEqual(final["telegram_expiry"]["status"], "unknown")
        self.assertEqual(final["turso_expiry"]["status"], "ok")
        self.assertEqual(final["telegram_review"]["status"], "ok")

    @patch("tools.ops_health.verify_connection")
    def test_production_preflight(self, verify):
        self.assertEqual(ops.telegram(), "ok")
        verify.assert_called_once_with(production=True)

    @patch("tools.ops_health.database_connection")
    def test_read_only_journal(self, connection):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE publication_attempts (status, destination_id, started_at, completed_at)")
        connection.return_value = nullcontext(db)
        db.execute("INSERT INTO publication_attempts VALUES ('sent','-2000',null,'2026-12-29 09:59:00')")
        self.assertEqual(ops.journal(NOW, {}), "no_history")
        db.execute("INSERT INTO publication_attempts VALUES ('sent','-1001',null,'2026-12-28 10:00:00')")
        db.execute("PRAGMA query_only=ON")
        metrics = {}
        self.assertEqual(ops.journal(NOW, metrics), "quiet_24h")
        self.assertEqual(metrics["last_publication_utc"], "2026-12-28T10:00:00+00:00")
        self.assertEqual(metrics["publication_age_minutes"], 1440)
        db.execute("PRAGMA query_only=OFF")
        db.execute("INSERT INTO publication_attempts VALUES ('sending','-1001','2026-12-29 09:55:00',null)")
        self.assertEqual(ops.journal(NOW, {}), "in_flight")
        self.assertEqual(ops.journal(NOW + timedelta(minutes=15), {}), "review_required")

    @patch("tools.ops_health.requests.get")
    def test_schedule(self, get):
        get.return_value.status_code = 200
        ok = {"status": "completed", "conclusion": "success", "created_at": "2026-12-29T08:30:00Z"}
        fail = dict(ok, conclusion="failure", created_at="2026-12-29T09:30:00Z")
        get.return_value.json.return_value = {"workflow_runs": [ok, fail]}
        metrics = {}
        self.assertEqual(ops.schedule(NOW, metrics), "last_failed")
        self.assertEqual(metrics["last_successful_scheduled_start_utc"], "2026-12-29T08:30:00+00:00")
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        get.return_value.json.return_value = {"workflow_runs": [ok]}
        self.assertEqual(ops.schedule(NOW, {}), "schedule_delayed")
        self.assertEqual(ops.schedule(NOW + timedelta(hours=12), {}), "stale")
        get.return_value.status_code = 403
        self.assertEqual(ops.schedule(NOW, {}), "api_unavailable")

    @patch("tools.ops_health.requests.get")
    def test_schedule_cadence_boundaries_and_active_run(self, get):
        get.return_value.status_code = 200

        def row(minutes, status="completed", conclusion="success"):
            return {"status": status, "conclusion": conclusion,
                    "created_at": (NOW - timedelta(minutes=minutes)).isoformat()}

        for age, expected in ((29, "ok"), (74, "ok"), (75, "schedule_delayed"),
                              (179, "schedule_delayed"), (180, "stale")):
            with self.subTest(age=age):
                get.return_value.json.return_value = {"workflow_runs": [row(age)]}
                metrics = {}
                self.assertEqual(ops.schedule(NOW, metrics), expected)
                self.assertEqual(metrics["schedule_age_minutes"], age)
                self.assertEqual(metrics["schedule_sample_size"], 1)
        for previous, expected in ((74, "ok"), (75, "success_delayed"),
                                   (180, "stale_success")):
            get.return_value.json.return_value = {"workflow_runs": [
                row(previous), row(2, "in_progress", None)]}
            self.assertEqual(ops.schedule(NOW, {}), expected)
        # Recovered scheduling reports historical gaps without failing a fresh run.
        get.return_value.json.return_value = {"workflow_runs": [
            row(260), row(15), row(45), row(90)]}
        metrics = {}
        self.assertEqual(ops.schedule(NOW, metrics), "ok")
        self.assertEqual(metrics["max_recent_schedule_gap_minutes"], 170)
        self.assertEqual(metrics["recent_delayed_gaps"], 1)
        self.assertEqual(metrics["successful_schedule_age_minutes"], 15)

    @patch("tools.ops_health.supply", new=lambda today, metrics: "no_current_input")
    @patch("tools.ops_health.schedule", return_value="schedule_delayed")
    @patch("tools.ops_health.journal", return_value="ok")
    @patch("tools.ops_health.telegram", return_value="ok")
    def test_delayed_schedule_warns_and_stale_schedule_fails(self, telegram, journal, schedule):
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(ops.run(NOW), 0)
            schedule.return_value = "stale"
            self.assertEqual(ops.run(NOW), 1)
        self.assertIn("::warning title=Aggregator health::cloud_schedule schedule_delayed", log.getvalue())
        self.assertIn("::error title=Aggregator health::cloud_schedule stale", log.getvalue())

    @patch("tools.ops_health.supply", new=lambda today, metrics: "no_current_input")
    @patch("tools.ops_health.schedule", return_value="ok")
    @patch("tools.ops_health.journal", return_value="quiet_24h")
    @patch("tools.ops_health.telegram", return_value="ok")
    def test_quiet_is_warning_and_error_text_is_redacted(self, telegram, journal, schedule):
        def fail():
            print("fixture_secret")
            raise SystemExit("fixture_secret")
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(ops.run(NOW), 0)
            telegram.side_effect = fail
            self.assertEqual(ops.run(NOW), 1)
        self.assertIn("::warning title=Aggregator health::turso_journal quiet_24h", log.getvalue())
        self.assertIn("::error title=Aggregator health::telegram check_failed", log.getvalue())
        self.assertNotIn("fixture_secret", log.getvalue())
        self.assertEqual(schedule.call_count, 2)
