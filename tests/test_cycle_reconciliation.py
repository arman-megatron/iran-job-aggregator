"""Offline regression tests for count-only cycle and cadence reconciliation."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.cycle_reconciliation import FIELDS, main, reconcile


def summary(**values):
    return dict.fromkeys(FIELDS, 0) | {"event": "production_cycle_summary", "outcome": "no_eligible"} | values


def run(run_id="1", *, event="schedule", created="2026-12-30T09:07:00Z", status="success", cycle=None):
    return {"run_id": run_id, "event": event, "created_utc": created, "status": status, "summary": cycle}


def document(*runs):
    return {"observed_utc": "2026-12-30T10:15:00Z", "runs": list(runs)}


class CycleReconciliationTests(unittest.TestCase):
    def test_push_cannot_reset_missing_scheduled_success_and_unsent_is_not_queue(self):
        result = reconcile(document(
            run("1", created="2026-12-30T06:07:00Z", cycle=summary()),
            run("2", event="push", created="2026-12-30T10:09:22Z", cycle=summary(
                editorial_batch_total=3, editorial_current=3, editorial_inserted=3, curated_pending=3,
                candidates_before_public_checks=3, eligible=3, sent=1,
                eligible_without_confirmed_send=2, outcome="sent",
            )),
        ))
        self.assertEqual(result["schedule"]["trigger_recency"], "observed_schedule_stale")
        self.assertEqual(result["schedule"]["latest_observed_successful_trigger_age_minutes"], 248)
        self.assertEqual(result["cycle_class_counts"]["no_pending_candidates_observed"], 1)
        self.assertEqual(result["cycle_class_counts"]["sent_with_unconfirmed_observations"], 1)
        totals = result["successful_sending_mode_counter_observation_totals"]
        self.assertEqual((totals["editorial_inserted"], totals["eligible"], totals["sent"],
                          totals["eligible_without_confirmed_send"]), (3, 3, 1, 2))
        self.assertIsNone(result["live_queue_size"])
        self.assertFalse(result["retry_authorized"])
        self.assertFalse(result["publication_cadence_proven"])
        self.assertFalse(result["history_complete"])
        self.assertNotIn("run_id", json.dumps(result))

    def test_no_summary_never_means_zero_supply_and_failed_sends_are_separate(self):
        result = reconcile(document(
            run("1", status="failed", cycle=summary(
                web_sources_configured=1, web_sources_failed=1, eligible=1,
                candidates_before_public_checks=1, sent=1, outcome="sent"
            )),
            run("2", status="failed"),
            run("3", status="success"),
            run("4", status="in_progress"),
        ))
        self.assertEqual(result["non_success_summary_reported_send_total"], 1)
        self.assertEqual(result["successful_sending_mode_summaries"], 0)
        self.assertIsNone(result["successful_sending_mode_counter_observation_totals"])
        self.assertEqual(result["missing_summary_observations"], 3)
        counts = result["cycle_class_counts"]
        self.assertEqual((counts["non_success_with_summary"], counts["non_success_missing_summary"],
                          counts["successful_missing_summary"], counts["no_pending_candidates_observed"]),
                         (1, 2, 1, 0))

    def test_preview_excluded_capped_and_stale_intake_are_separate(self):
        result = reconcile(document(
            run("1", cycle=summary(editorial_batch_total=2, editorial_stale_review=2,
                                   candidates_before_public_checks=3, public_policy_excluded=2,
                                   message_length_excluded=1, eligibility_excluded=3)),
            run("2", cycle=summary(candidates_before_public_checks=22, eligible=22,
                                   eligible_without_confirmed_send=22, outcome="preview")),
            run("3", cycle=summary(candidates_before_public_checks=22, eligible=22,
                                   eligible_without_confirmed_send=22, candidate_limit_excluded=2,
                                   outcome="deferred_or_resolved")),
        ))
        counts = result["cycle_class_counts"]
        self.assertEqual((counts["all_candidates_excluded"], counts["preview"],
                          counts["eligible_no_confirmed_send"]), (1, 1, 1))
        totals = result["successful_sending_mode_counter_observation_totals"]
        self.assertEqual((totals["editorial_stale_review"], totals["public_policy_excluded"],
                          totals["message_length_excluded"], totals["candidate_limit_excluded"],
                          totals["eligible"]), (2, 2, 1, 2, 22))

    def test_recent_failed_trigger_does_not_hide_stale_success_and_gap(self):
        result = reconcile(document(
            run("2", created="2026-12-30T10:07:00Z", status="failed"),
            run("1", created="2026-12-30T08:07:00+02:00", cycle=summary()),
        ))
        schedule = result["schedule"]
        self.assertEqual(schedule["trigger_recency"], "recent_schedule_observation")
        self.assertEqual(schedule["success_recency"], "observed_successful_schedule_stale")
        self.assertEqual(schedule["largest_observed_trigger_gap_minutes"], 240)
        self.assertEqual(schedule["observed_gaps_at_least_75_minutes"], 1)

    def test_empty_observation_not_proof_of_no_runs(self):
        report = reconcile(document())
        self.assertEqual(report["schedule"]["trigger_recency"], "no_schedule_observed")
        self.assertIsNone(report["schedule"]["largest_observed_trigger_gap_minutes"])
        self.assertEqual(report["successful_sending_mode_summaries"], 0)
        self.assertIsNone(report["live_queue_size"])

    def test_reject_invalid_summary_counts(self):
        for invalid in (
            summary(editorial_batch_total=1),
            summary(editorial_batch_total=1, editorial_current=1),
            summary(eligible=True),
            summary(candidates_before_public_checks=1),
            summary(public_policy_excluded=1),
            summary(web_sources_configured=0, web_sources_failed=1),
            summary(web_sources_configured=1, web_sources_failed=1),
            summary(candidates_before_public_checks=1, eligible=1, sent=1, outcome="no_eligible"),
            summary(candidates_before_public_checks=22, eligible=22,
                    eligible_without_confirmed_send=22, outcome="deferred_or_resolved"),
            summary(candidates_before_public_checks=1, eligible=1, sent=1, outcome="preview"),
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    reconcile(document(run(cycle=invalid)))

    def test_reject_duplicate_future_and_naive_observations(self):
        for invalid in (
            document(run(), run()),
            document(run(created="2026-12-30T10:16:00Z")),
            document(run(created="2026-12-30T08:07:00")),
        ):
            with self.assertRaises(ValueError):
                reconcile(invalid)

    def test_cli_rejects_duplicate_keys_and_does_not_leak_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "secret.json"
            path.write_text('{"runs":[],"runs":["secret"]}', encoding="utf-8")
            stderr = io.StringIO()
            stdout = io.StringIO()
            with patch("sys.argv", ["cycle_reconciliation", str(path)]), \
                    contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(stdout):
                self.assertEqual(main(), 2)
            self.assertNotIn("secret", stderr.getvalue())
            self.assertEqual(stdout.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
