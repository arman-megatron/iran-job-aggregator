import unittest

from tools.extract_evidence import MAX_BYTES, MAX_LINES, MAX_VALUE, compare, extract, _unique_pairs
import json


class ExtractEvidenceTests(unittest.TestCase):
    def test_exact_bilingual_values_and_line_provenance(self):
        item = extract("عنوان شغلی: مهندس داده\nCompany: Example Ltd.\nمحل کار: تهران\n"
                       "نوع همكاري: تمام‌وقت\nحقوق：۲۵ میلیون تومان\nمهارت‌ها: SQL | Python")
        fields = item["fields"]
        self.assertEqual(fields["work"]["value"], "تمام‌وقت")
        self.assertEqual(fields["salary"]["value"], "۲۵ میلیون تومان")
        self.assertEqual(fields["skills"]["value"], "SQL | Python")
        self.assertEqual(fields["salary"]["line"], 5)
        self.assertEqual(len(fields["salary"]["value_sha256"]), 64)
        self.assertFalse(item["production_approved"])
        self.assertTrue(item["review_required"])
        self.assertEqual(item["identity_missing"], [])

    def test_conflicts_and_invalid_labels_fail_closed(self):
        item = extract("Title: Analyst\nعنوان: Analyst\nSalary:\nCompany: Example\n"
                       "Benefits: " + "x" * (MAX_VALUE + 1) + "\nLocation: ")
        self.assertEqual(item["holds"], {"title": "duplicate_label", "salary": "empty_value",
                                        "benefits": "value_too_long", "location": "empty_value"})
        self.assertEqual(set(item["fields"]), {"company"})

    def test_unlabeled_and_contact_do_not_echo(self):
        item = extract("Hiring a manager in Tehran\nPhone: private\nEmail: test@example.invalid\n"
                       "Contact: someone\nLocation: ۰۹۱۲ ۱۲۳ ۴۵۶۷\nSkills: https://example.invalid\n"
                       "Random: confidential\nTitle: Example")
        self.assertEqual(item["counts"], {"unrecognized_lines": 2, "contact_lines_omitted": 3})
        self.assertEqual(item["holds"], {"location": "possible_contact", "skills": "possible_contact"})
        self.assertNotIn("confidential", str(item))
        self.assertNotIn("example.invalid", str(item))
        self.assertEqual(set(item["fields"]), {"title"})

    def test_exact_only_comparison_and_omissions(self):
        item = extract("Title: Data analyst\nCompany: Example\nSalary: 10 USD\n"
                       "Experience: 3 years\nExperience: 2 years")
        result = compare(item, {"title": "Data analyst", "salary": "20 USD", "location": "Tehran",
                                "company": ["Example"], "experience": "3 years", "contact": "private"})
        self.assertEqual(result["statuses"], {"title": "exact_supported", "salary": "unsupported_value",
                                              "location": "missing_source_evidence", "company": "invalid_value",
                                              "experience": "ambiguous_source"})
        self.assertEqual(result["unknown_keys"], 1)
        self.assertFalse(result["production_approved"])
        self.assertEqual(compare(item, {"title": "Data analyst"})["source_fields_not_proposed"],
                         ["company", "salary"])
        self.assertEqual(compare(item, {"title": "data analyst"})["statuses"]["title"], "unsupported_value")

    def test_bounds_and_json_duplicate_keys(self):
        with self.assertRaises(ValueError):
            extract("x" * (MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            extract("\n".join(["x"] * (MAX_LINES + 1)))
        with self.assertRaises(ValueError):
            compare(extract("Title: Example"), [])
        with self.assertRaises(ValueError):
            json.loads('{"title":"A","title":"B"}', object_pairs_hook=_unique_pairs)


if __name__ == "__main__":
    unittest.main()
