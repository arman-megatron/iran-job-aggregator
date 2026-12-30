from datetime import datetime, timezone, timedelta
import unittest

from tools.source_coverage import template
from tools.source_weekly import summarize


class TestSourceWeekly(unittest.TestCase):
    def setUp(self):
        self.start = datetime.now(timezone.utc).date() - timedelta(days=6)

    def review(self, run_id, day, status="verified"):
        r = template()
        r["utc_date"] = day.isoformat()
        r["sources"]["jobinja"] = (
            {"status": "verified", "reviewed": 2, "verified": 1,
             "rejected": {"duplicate": 1}}
            if status == "verified" else
            {"status": status, "reviewed": 0, "verified": 0, "rejected": {}}
        )
        return {"run_id": run_id, "review": r}

    def test_partial_week_and_distinct_source_states(self):
        a = self.review("r1", self.start)
        b = self.review("r2", self.start, "blocked")
        c = self.review("r3", self.start + timedelta(days=2), "search_only")
        result = summarize([a, b, c], self.start)
        self.assertEqual(result["observed_days"], 2)
        self.assertEqual(len(result["missing_days"]), 5)
        missing = result["daily"][result["missing_days"][0]]
        self.assertIsNone(missing["reviewed"])
        self.assertIsNone(missing["verified_observations"])
        self.assertEqual(missing["runs"], 0)
        self.assertFalse(result["all_days_observed"])
        self.assertEqual(result["verified_observations"], 1)
        self.assertIsNone(result["unique_vacancies"])
        self.assertIsNone(result["published"])
        j = result["sources"]["jobinja"]
        self.assertEqual(j["statuses"]["blocked"], 1)
        self.assertEqual(j["statuses"]["search_only"], 1)
        self.assertEqual(j["rejected"]["duplicate"], 1)
        self.assertEqual(j["verification_percent_of_reviewed"], 50)
        self.assertIsNone(result["sources"]["linkedin:post"]["verification_percent_of_reviewed"])

    def test_repeat_runs_and_out_of_window_are_rejected(self):
        a = self.review("r1", self.start)
        with self.assertRaises(ValueError):
            summarize([a, a], self.start)
        with self.assertRaises(ValueError):
            summarize([self.review("r2", self.start - timedelta(days=1))], self.start)

    def test_empty_history_means_unknown(self):
        result = summarize([], self.start)
        self.assertEqual(result["observed_days"], 0)
        self.assertIsNone(result["reviewed"])
        self.assertIsNone(result["verified_observations"])
        self.assertTrue(result["end_is_current_utc_day"])

    def test_complete_zero_result_week_is_not_missing(self):
        records = [self.review(f"r{i}", self.start + timedelta(days=i), "no_verified")
                   for i in range(7)]
        result = summarize(records, self.start)
        self.assertTrue(result["all_days_observed"])
        self.assertEqual(result["verified_observations"], 0)
        self.assertEqual(result["missing_days"], [])
        self.assertEqual(result["sources"]["jobinja"]["statuses"]["no_verified"], 7)
