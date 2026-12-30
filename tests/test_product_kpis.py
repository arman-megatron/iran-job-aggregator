import copy
import csv
from datetime import date
import io
import json
from pathlib import Path
import tempfile
from contextlib import redirect_stdout, redirect_stderr
import unittest

from tools.product_kpis import build_report, main
from tools.source_coverage import SOURCES, STATUSES


START = date(2026, 1, 1)


def review(run_id, day):
    return {
        "run_id": run_id,
        "review": {
            "utc_date": day,
            "sources": {
                name: {"status": "unchecked", "reviewed": 0, "verified": 0, "rejected": {}}
                for name in SOURCES
            },
        },
    }


def publication():
    return {
        "report_day": "2026-02-01",
        "timezone": "Asia/Tehran",
        "journal_scope": "selected_destination",
        "confirmed_sent_on_day": 1,
        "confirmed_sent_snapshot": 3,
        "confirmed_sent_unknown_day": 1,
        "unresolved_started_on_day": 1,
        "unresolved_snapshot": 1,
        "unresolved_unknown_day": 0,
        "global_unresolved_snapshot": 2,
        "global_legacy_published_without_journal": 5,
        "global_unpublished_without_journal_snapshot": 10,
        "global_jobs_snapshot": 23,
    }


def value(report, group, metric, source=None, day=None):
    rows = [r for r in report["rows"] if (
        r["group"], r["metric"], r["source"], r["day"]
    ) == (group, metric, source, day)]
    if len(rows) != 1:
        raise AssertionError("Expected exactly one metric row.")
    return rows[0]["value"]


class ProductKPIsTest(unittest.TestCase):
    def test_missing_history_unknown_and_missing_day_distinct_from_zero(self):
        report = build_report([], START)
        self.assertEqual(value(report, "source_week", "review_runs_recorded"), 0)
        self.assertEqual(value(report, "source_week", "observed_calendar_days_percent"), 0)
        self.assertIsNone(value(report, "source_week", "reviewed_candidate_observations"))
        self.assertIsNone(value(report, "publication_day", "confirmed_sent_on_day"))
        report = build_report([review("run", "2026-01-01")], START)
        self.assertEqual(value(report, "source_day", "reviewed_candidate_observations", day="2026-01-01"), 0)
        self.assertIsNone(value(report, "source_day", "reviewed_candidate_observations", day="2026-01-02"))
        self.assertIsNone(value(report, "source_week", "verified_percent_of_reviewed"))
        self.assertEqual(value(report, "source_week", "status_unchecked"), 11)
        self.assertEqual(value(report, "source_week", "direct_review_outcome_percent_of_recorded_slots"), 0)

    def test_validated_observations_and_denominators(self):
        first = review("privateRun1", "2026-01-01")
        second = review("privateRun2", "2026-01-01")
        source1, source2, *rest = SOURCES
        first["review"]["sources"][source1] = {
            "status": "verified", "reviewed": 4, "verified": 1,
            "rejected": {"duplicate": 1, "date_unknown": 1, "no_apply": 1},
        }
        first["review"]["sources"][source2]["status"] = "blocked"
        second["review"]["sources"][source2] = {
            "status": "no_verified", "reviewed": 2, "verified": 0,
            "rejected": {"duplicate": 1, "stale": 1},
        }
        second["review"]["sources"][rest[0]]["status"] = "search_only"
        report = build_report([first, second], START, publication())
        self.assertEqual(value(report, "source_week", "verified_percent_of_reviewed"), 16.67)
        self.assertEqual(value(report, "source_week", "rejected_duplicate_percent_of_reviewed"), 33.33)
        self.assertEqual(value(report, "source_week", "direct_review_outcome_percent_of_recorded_slots"), 9.09)
        self.assertEqual(value(report, "sources", "share_of_reviewed_observations", source1), 66.67)
        self.assertEqual(value(report, "sources", "share_of_verified_observations", source2), 0)
        self.assertEqual(value(report, "source_week", "status_search_only"), 1)
        self.assertEqual(value(report, "source_week", "status_blocked"), 1)
        self.assertEqual(sum(value(report, "source_week", "status_" + s) for s in STATUSES), 22)
        self.assertIsNone(value(report, "source_week", "missing_field_job_percent"))
        self.assertIsNone(value(report, "source_week", "unique_verified_vacancies"))
        self.assertEqual(value(report, "publication_day", "confirmed_sent_on_day", day="2026-02-01"), 1)
        self.assertEqual(report["publication_day"]["scope"], "selected_destination")
        encoded = json.dumps(report)
        self.assertNotIn("privateRun", encoded)
        self.assertNotIn("conversion", encoded)

    def test_no_verified_shares_undefined(self):
        row = review("run", "2026-01-01")
        row["review"]["sources"][SOURCES[0]] = {
            "status": "no_verified", "reviewed": 1, "verified": 0, "rejected": {"stale": 1}
        }
        report = build_report([row], START)
        self.assertEqual(value(report, "source_week", "verified_percent_of_reviewed"), 0)
        self.assertIsNone(value(report, "sources", "share_of_verified_observations", SOURCES[0]))

    def test_publication_schema_and_partition_fail_closed(self):
        invalid = []
        for field, data in (
            ("confirmed_sent_on_day", 4), ("unresolved_snapshot", 3),
            ("global_jobs_snapshot", 3), ("confirmed_sent_snapshot", True),
            ("journal_scope", "all_recorded_destinations"),
            ("extra", "Private URL"), ("report_day", "20260201"),
        ):
            row = publication()
            row[field] = data
            invalid.append(row)
        for row in invalid:
            with self.subTest(row=row), self.assertRaises(ValueError):
                build_report([], START, row)

    def test_duplicate_run_ids_rejected_and_csv_has_null_blank(self):
        row = review("privateRun", "2026-01-01")
        with self.assertRaises(ValueError):
            build_report([row, copy.deepcopy(row)], START)
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "reviews.json"
            path.write_text(json.dumps([row]), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                main(["--start", START.isoformat(), "--reviews", str(path), "--format", "csv"])
            data = list(csv.DictReader(io.StringIO(output.getvalue())))
            metric = next(r for r in data if r["metric"] == "verified_percent_of_reviewed")
            self.assertEqual(metric["value"], "")
            self.assertNotIn("privateRun", output.getvalue())

    def test_cli_rejects_bad_json_without_echo(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "reviews.json"
            path.write_text('{"private-key": 1, "private-key": 2}')
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr), self.assertRaises(SystemExit) as exc:
                main(["--start", START.isoformat(), "--reviews", str(path)])
            self.assertEqual(exc.exception.code, 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertNotIn("private-key", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
