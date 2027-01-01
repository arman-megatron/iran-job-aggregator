import json
import unittest

from collectors.editorial_quality import EditorialRecord, review, transparency
from tools.calibration_pool import pool


def card(key="42", **changes):
    return dict(link=f"https://jobinja.ir/companies/acme/jobs/{key}",
                title="تحلیلگر", company="PrivateExample", location="تهران",
                skills="اعلام نشده", verified="2026-12-29") | changes


class TestPool(unittest.TestCase):
    def test_labelling_unknown_does_not_make_it_known(self):
        for phrase in ("شرح وظایف اعلام نشده", "وظایف مشخص اعلام نشده است"):
            record = EditorialRecord.from_item(card(duties=phrase))
            self.assertIn("duties", transparency(record.card)["missing"])
            self.assertIn("unknown_role_details", review(record, today=record.verified)["review_reasons"])
        self.assertNotIn("benefits", transparency({"benefits": "بیمه، مبلغ پاداش اعلام نشده"})["missing"])

    def test_exact_key_once_redacted(self):
        result = pool([[card()], [card()]])
        self.assertEqual(result["sample_positions"], {"J001": [1, 1]})
        self.assertEqual(result["shortfall"], 49)
        self.assertNotIn("PrivateExample", json.dumps(result))

    def test_possible_repost_holds_both(self):
        result = pool([[card(), card("43")]])
        self.assertEqual(result["held_records"], 2)
        self.assertIsNone(result["median_score"])
        self.assertEqual(result["possible_repost_pairs"], [[[1, 1], [1, 2]]])

    def test_conflicts_and_bounds(self):
        for data in ([[card(), card(title="other")]], [[card()]*11],
                     [[card(), card(verified="2026-12-30")]], []):
            with self.assertRaises(ValueError):
                pool(data)

    def test_fifty_is_not_approval(self):
        rows = [card(str(i+100), title=f"Role {i}") for i in range(50)]
        result = pool([rows[i:i+10] for i in range(0, 50, 10)])
        self.assertEqual(result["shortfall"], 0)
        self.assertFalse(result["calibration_complete"])
        self.assertFalse(result["publication_authorized"])
