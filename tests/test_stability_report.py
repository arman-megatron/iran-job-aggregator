from datetime import UTC, datetime, timedelta
import unittest
from tools.source_coverage import template, SOURCES
from tools.stability_report import assess


class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime.now(UTC).date() - timedelta(days=7)
        self.reviews, self.evidence = [], []
        for i in range(7):
            day = (self.start + timedelta(days=i)).isoformat()
            for run in range(2):
                review = template()
                review["utc_date"] = day
                for key in SOURCES[:3]:
                    review["sources"][key] = dict(status="verified", reviewed=4,
                                                   verified=4, rejected={})
                self.reviews.append(dict(run_id=f"{i}-{run}", review=review))
            self.evidence.append(dict(utc_date=day, new_verified_vacancies=20,
                                      delivery_attempts=20, confirmed_deliveries=19,
                                      duplicate_publications=0))

    def test_thresholds_use_independently_reconciled_counts(self):
        result = assess(self.start, self.reviews, self.evidence)
        self.assertEqual(result["mean_new_verified_per_day"], 20)
        self.assertEqual(result["delivery_success_percent"], 95)
        self.assertEqual(result["source_observation_totals"]["verified"], 168)
        self.assertTrue(result["all_count_targets_reported_met"])
        self.assertFalse(result["production_ready_verified"])
        self.assertFalse(result["release_authorized"])

    def test_missing_evidence_is_unknown_not_zero(self):
        report = assess(self.start, self.reviews, self.evidence[:-1])
        self.assertIsNone(report["mean_new_verified_per_day"])
        self.assertIsNone(report["delivery_success_percent"])
        self.assertFalse(report["all_count_targets_reported_met"])
        self.assertEqual(report["reported_targets"]["zero_duplicate_publications"], "unknown")
        self.assertEqual(report["daily"][-1]["verified_observations"], 24)

    def test_zero_attempts_is_undefined(self):
        for row in self.evidence:
            row.update(delivery_attempts=0, confirmed_deliveries=0)
        self.assertIsNone(assess(self.start, self.reviews, self.evidence)["delivery_success_percent"])

    def test_duplicates_and_lower_supply_fail(self):
        self.evidence[0].update(new_verified_vacancies=19, confirmed_deliveries=18,
                                duplicate_publications=1)
        self.assertEqual(set(assess(self.start, self.reviews, self.evidence)["reported_targets"].values()),
                         {"not_met"})

    def test_rejects_impossible_counts_and_duplicate_days(self):
        for field, value in (("new_verified_vacancies", 25), ("confirmed_deliveries", 21),
                             ("duplicate_publications", 20), ("delivery_attempts", True)):
            altered = [dict(r) for r in self.evidence]
            altered[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                assess(self.start, self.reviews, altered)
        with self.assertRaises(ValueError):
            assess(self.start, self.reviews, [self.evidence[0]] * 2)

    def test_partial_current_day_rejected(self):
        with self.assertRaises(ValueError):
            assess(self.start + timedelta(days=1), [], [])
