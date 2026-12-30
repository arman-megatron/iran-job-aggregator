import json
from pathlib import Path
import tempfile
import unittest

from tools.taxonomy_review import compare, load_review, template, validate_labels

LABEL = {"family": "data_analytics", "role": "bi", "seniority": "unknown",
         "industry": "manufacturing", "city": "تهران", "work_mode": "onsite",
         "engagement": "employment", "workload": "full_time"}


class TestTaxonomyReview(unittest.TestCase):
    def test_family_role_hierarchy_and_independent_industry(self):
        self.assertEqual(validate_labels(LABEL), LABEL)
        changed = dict(LABEL, role="sales")
        with self.assertRaises(ValueError):
            validate_labels(changed)
        self.assertEqual(validate_labels(dict(LABEL, role="unknown"))["role"], "unknown")
        with self.assertRaises(ValueError):
            validate_labels(dict(LABEL, family="unknown"))

    def test_city_canonicalization_and_no_unnecessary_data(self):
        self.assertEqual(validate_labels(dict(LABEL, city="  كرمان  "))["city"], "کرمان")
        for city in ("https://example.com", "09123456789", "تهران، خیابان نمونه", ""):
            with self.subTest(city=city), self.assertRaises(ValueError):
                validate_labels(dict(LABEL, city=city))
        with self.assertRaises(ValueError):
            validate_labels(dict(LABEL, contact="fixture"))

    def test_agreement_and_unknown_counts_are_separate(self):
        first = {"J001": LABEL, "J002": LABEL}
        second = {"J001": LABEL, "J002": dict(LABEL, work_mode="unknown")}
        result = compare(first, second)
        self.assertEqual(result["dimensions"]["work_mode"]["agreement_percent"], 50)
        self.assertEqual(result["dimensions"]["work_mode"]["unknown_b"], 1)
        self.assertEqual(result["dimensions"]["seniority"]["unknown_a"], 2)
        self.assertEqual(result["disagreements"], [{"sample_id": "J002", "fields": ["work_mode"]}])
        self.assertTrue(result["adjudication_required"])
        self.assertFalse(result["sample_target_met"])
        self.assertFalse(result["production_approved"])

    def test_sample_target_never_implies_approval(self):
        sample = {f"J{i:03d}": LABEL for i in range(1, 51)}
        result = compare(sample, sample)
        self.assertTrue(result["sample_target_met"])
        self.assertFalse(result["production_approved"])
        with self.assertRaises(ValueError):
            compare(sample, {"J001": LABEL})

    def test_blank_template_rejected_until_reviewed(self):
        data = template(2)
        self.assertIsNone(data["samples"]["J001"]["family"])
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "review.json"
            file.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_review(file)
            data["samples"] = {"J001": LABEL}
            file.write_text(json.dumps(data))
            self.assertEqual(load_review(file), {"J001": LABEL})
            file.write_text('{"version":1,"version":1,"samples":{}}')
            with self.assertRaises(ValueError):
                load_review(file)
