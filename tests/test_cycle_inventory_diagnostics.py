"""Count-only publication inventory diagnostics; no live integration."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cloud_cycle
from collectors.editorial import collect_batch


def item(number, verified, **extra):
    return {"link": f"https://t.me/ce_job/{number}", "verified": verified,
            "title": "Analyst", "company": "Acme", "skills": "Excel",
            "work": "Remote", **extra}


class TestCycleInventoryDiagnostics(unittest.TestCase):
    def test_batch_views_distinguish_verification_from_explicit_expiry(self):
        day = date(2026, 1, 3)
        records = [item(101, "2026-01-03"), item(102, "2026-01-02"),
                   item(103, "2026-01-01", valid_until="2026-01-02")]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "batch.json"
            path.write_text(json.dumps(records), encoding="utf-8")
            counts = {}
            rows = collect_batch(-1, path, day, diagnostics=counts)
            self.assertEqual(len(rows), 1)
            self.assertEqual(counts, {"editorial_batch_total": 3,
                                      "editorial_stale_review": 1,
                                      "editorial_deadline_expired": 1})
            self.assertEqual(len(rows) + counts["editorial_stale_review"] +
                             counts["editorial_deadline_expired"], counts["editorial_batch_total"])
            path.write_text(json.dumps([records[0], records[0]]), encoding="utf-8")
            untouched = {"sentinel": 1}
            with self.assertRaises(ValueError):
                collect_batch(-1, path, day, diagnostics=untouched)
            self.assertEqual(untouched, {"sentinel": 1})
            path.write_text(json.dumps([item(104, "2026-01-04")]), encoding="utf-8")
            with self.assertRaises(ValueError):
                collect_batch(-1, path, day, diagnostics=untouched)
            self.assertEqual(untouched, {"sentinel": 1})

    @patch("cloud_cycle.publish_jobs", return_value=0)
    @patch("cloud_cycle.format_job", side_effect=lambda row, _: "x" * (4001 if row[0] == 3 else 2))
    @patch("cloud_cycle.eligible_for_publication", side_effect=lambda row: row[0] != 2)
    @patch("collectors.editorial.collect_batch", side_effect=lambda _, diagnostics: (
        diagnostics.update(editorial_batch_total=2, editorial_stale_review=1,
                           editorial_deadline_expired=1) or []))
    @patch("cloud_cycle.get_pending_jobs", side_effect=[[], [(1,), (2,), (3,)]])
    @patch("cloud_cycle.ingest_telegram_source", return_value={"inserted": 0, "duplicate": 0, "expired": 0})
    @patch("cloud_cycle.require_no_uncertain_publication")
    @patch("cloud_cycle.initialize_database")
    def test_policy_length_and_zero_send_counts(self, init, guard, intake,
                                                  pending, batch, eligible,
                                                  render, publish):
        output = io.StringIO()
        with redirect_stdout(output):
            result = cloud_cycle.run_cycle(Mock(source_chat_id=-1, source_chat_ids={-1}),
                                           [], "test.db", True, production=True)
        self.assertEqual(result, 0)
        data, = [json.loads(line) for line in output.getvalue().splitlines() if line.startswith("{")]
        self.assertEqual(data["editorial_current"], 0)
        self.assertEqual(data["editorial_stale_review"], 1)
        self.assertEqual(data["editorial_deadline_expired"], 1)
        self.assertEqual(data["candidates_before_public_checks"], 3)
        self.assertEqual(data["public_policy_excluded"], 1)
        self.assertEqual(data["message_length_excluded"], 1)
        self.assertEqual(data["eligibility_excluded"], 2)
        self.assertEqual(data["eligible_without_confirmed_send"], 1)
        self.assertEqual(data["outcome"], "deferred_or_resolved")
        render.assert_any_call((1,), True)
        self.assertNotIn(((2,), True), [call.args for call in render.call_args_list])
        publish.assert_called_once_with([(1,)], "test.db", production=True)
