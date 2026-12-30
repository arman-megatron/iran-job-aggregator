from datetime import UTC, datetime
import unittest

from collectors.editorial_quality import EditorialRecord, evidence_template, review
from tools.source_coverage import template
from tools.source_handoff import handoff


class SourceHandoffTest(unittest.TestCase):
    def setUp(self):
        self.today = datetime.now(UTC).date()
        self.coverage = template()
        self.coverage["sources"]["jobinja"] = {
            "status": "verified", "reviewed": 1, "verified": 1, "rejected": {}}
        self.item = {
            "link": "https://jobinja.ir/companies/example/jobs/test42/example",
            "verified": self.today.isoformat(), "title": "Synthetic role",
            "company": "Synthetic company", "work": "Full-time", "experience": "Entry level",
        }
        record = EditorialRecord.from_item(self.item)
        evidence = evidence_template(record, today=self.today)
        evidence["checks"] = dict.fromkeys(evidence["checks"], "confirmed")
        self.queue = review(record, today=self.today, evidence=evidence)

    def test_selection_and_unknown_live_counts(self):
        result = handoff(self.coverage, [self.item], [self.queue], today=self.today)
        self.assertEqual(result["sources"]["jobinja"]["selected"], 1)
        self.assertEqual(result["selected"], 1)
        self.assertIsNone(result["confirmed_publications"])
        self.assertIsNone(result["remaining_live_queue"])
        self.assertFalse(result["publication_approved"])
        self.assertNotIn("Synthetic", str(result))
        self.assertNotIn("test42", str(result))

    def test_empty_batch_is_not_zero_publication(self):
        result = handoff(template(), [], [], today=self.today)
        self.assertEqual(result["selected"], 0)
        self.assertIsNone(result["confirmed_publications"])

    def test_source_count_and_tamper_checks(self):
        with self.assertRaises(ValueError):
            handoff(template(), [self.item], [self.queue], today=self.today)
        modified = dict(self.item, title="Changed role")
        with self.assertRaises(ValueError):
            handoff(self.coverage, [modified], [self.queue], today=self.today)
        with self.assertRaises(ValueError):
            handoff(self.coverage, [self.item], [dict(self.queue, queue_status="hold")], today=self.today)
        with self.assertRaises(ValueError):
            handoff(self.coverage, [self.item] * 2, [self.queue] * 2, today=self.today)


if __name__ == "__main__":
    unittest.main()
