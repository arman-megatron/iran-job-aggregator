import unittest

from tools.source_attempt_audit import audit_attempts, attempt_template
from tools.source_coverage import template


class SourceAttemptAuditTests(unittest.TestCase):
    def setUp(self):
        self.review = template()
        self.attempts = attempt_template()

    def test_blocked_openings_consume_budget(self):
        self.review["sources"]["telegram:forte_openpositions"]["status"] = "blocked"
        self.attempts["telegram:forte_openpositions"] = 2
        result = audit_attempts(self.review, self.attempts)
        self.assertEqual(result["attempted_not_reviewed"], 2)
        self.assertEqual(result["total_attempt_budget_remaining"], 10)
        self.assertEqual(result["verified"], 0)
        self.assertFalse(result["publication_authorized"])

    def test_mixed_reviewed_and_unreadable(self):
        self.review["sources"]["jobinja"] = {
            "status": "verified", "reviewed": 2, "verified": 1,
            "rejected": {"ambiguous": 1},
        }
        self.attempts["jobinja"] = 4
        result = audit_attempts(self.review, self.attempts)
        self.assertEqual(result["sources"]["jobinja"]["attempted_not_reviewed"], 2)
        self.assertEqual(result["verified"], 1)
        self.assertFalse(result["eligibility_independently_verified"])

    def test_attempt_cap_even_if_no_reviews(self):
        for name in self.attempts:
            self.review["sources"][name]["status"] = "blocked"
            self.attempts[name] = 4
        with self.assertRaises(ValueError):
            audit_attempts(self.review, self.attempts)

    def test_reject_review_greater_than_attempts(self):
        self.review["sources"]["jobinja"] = {
            "status": "no_verified", "reviewed": 1, "verified": 0,
            "rejected": {"ambiguous": 1},
        }
        with self.assertRaises(ValueError):
            audit_attempts(self.review, self.attempts)

    def test_unchecked_or_search_only_cannot_have_attempts(self):
        for status in ("unchecked", "search_only"):
            self.review["sources"]["linkedin:post"]["status"] = status
            self.attempts["linkedin:post"] = 1
            with self.assertRaises(ValueError):
                audit_attempts(self.review, self.attempts)

    def test_invalid_attempts_rejected(self):
        for bad in (True, -1, 5, "1"):
            self.attempts["jobinja"] = bad
            with self.assertRaises(ValueError):
                audit_attempts(self.review, self.attempts)
        del self.attempts["jobinja"]
        with self.assertRaises(ValueError):
            audit_attempts(self.review, self.attempts)
