import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from collectors.editorial_quality import (EditorialRecord, company_aliases, load_items,
                                          possible_duplicate, review, transparency)
from tools.editorial_review import inspect_batch

TODAY = date(2026, 12, 29)


def item(**kwargs):
    data = dict(link="https://jobinja.ir/companies/acme/jobs/42",
                verified=TODAY.isoformat(), title="تحلیلگر داده",
                company="شرکت‌ الف | Acme", location="تهران", work="حضوری · تمام‌وقت",
                skills="SQL | Excel", duties="گزارش‌گیری", salary="۳۵ میلیون تومان",
                experience="حداقل ۲ سال", deadline="۳۰ دی", benefits="بیمه")
    return dict(data, **kwargs)


class EditorialQuality(unittest.TestCase):
    def record(self, **kwargs):
        return EditorialRecord.from_item(item(**kwargs))

    def test_contract_uses_original_and_normalized_identity(self):
        record = self.record()
        self.assertEqual(record.schema_version, 1)
        self.assertEqual(record.card["company"], "شرکت‌ الف | Acme")
        self.assertEqual(company_aliases("شركت الف | ACME"), company_aliases(record.card["company"]))
        self.assertEqual(record.source_key, "jobinja:42")

    def test_invalid_date_ambiguous_link_and_unknown_identity(self):
        for fields in ({"verified": "20261229"}, {"valid_until": "2026-12-28"},
                       {"link": "https://linkedin.com/jobs/view/42"},
                       {"link": "https://t.me/other_channel/42"},
                       {"company": "نامشخص"}, {"guessed": "x"},
                       {"Company": "x"}, {"salary": "x\ny"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.record(**fields)

    def test_date_status_does_not_treat_freshness_as_advertiser_deadline(self):
        self.assertEqual(self.record().effective_status(TODAY), "current_review")
        self.assertEqual(self.record().effective_status(date(2026, 12, 30)), "stale_verification")
        self.assertEqual(self.record(valid_until=TODAY.isoformat()).effective_status(date(2026, 12, 30)), "expired")
        self.assertEqual(self.record(verified="2026-12-30").effective_status(TODAY), "future_verification")

    def test_candidate_matching_conservative(self):
        a = self.record()
        b = self.record(link="https://t.me/ce_job/42", company="ACME")
        self.assertEqual(possible_duplicate(a, b), "possible_repost")
        self.assertEqual(possible_duplicate(a, self.record(title="Different")), "same_listing")
        self.assertIsNone(possible_duplicate(a, self.record(link=b.url, location="شیراز")))
        self.assertIsNone(possible_duplicate(a, self.record(link=b.url, title="مدیر تحلیل")))
        self.assertIsNone(possible_duplicate(a, self.record(link=b.url, work="دورکاری")))

    def test_score_is_weighted_completeness_with_unknowns(self):
        card = self.record().card
        self.assertEqual(transparency(card), {"score": 100, "missing": []})
        card = dict(card, salary="توافقی", deadline="اعلام نشده", skills=["نامشخص"])
        outcome = transparency(card)
        self.assertEqual(outcome["score"], 65)
        self.assertEqual(outcome["missing"], ["skills", "numeric_pay", "deadline"])
        self.assertEqual(transparency(dict(card, salary="35 USD"))["score"], 85)

    def test_report_flags_link_liveness_as_unknown_and_never_approves(self):
        a = self.record()
        b = self.record(link="https://t.me/ce_job/42", contact="PRIVATE_EMAIL")
        result = review(b, [a], TODAY)
        self.assertEqual(result["application_route_status"], "not_live_checked")
        self.assertIn("duplicate_review_required", result["review_reasons"])
        self.assertNotIn("PRIVATE_EMAIL", json.dumps(result))
        self.assertTrue(result["review_required"])

    def test_inspection_is_offline_and_reports_invalid_json_duplicate_keys(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "batch.json"
            p.write_text(json.dumps([item(), item(link="https://t.me/ce_job/42")]))
            result = inspect_batch(p)
            self.assertEqual(len(result), 2)
            self.assertTrue(all(r["matches"] for r in result))
            p.write_text('[{"title": "a", "title": "b"}]')
            with self.assertRaises(ValueError):
                load_items(p)


class CardHierarchy(unittest.TestCase):
    def test_new_card_action_before_long_details_legacy_layout_unchanged(self):
        from publishers.cards import public_message, render
        record = EditorialRecord.from_item(item())
        card = record.card
        msg = public_message((42, card["title"], card["company"], card["location"],
                              TODAY.isoformat(), "curated-link", None, record.url, card))
        self.assertLess(msg.index("💰"), msg.index("ارسال رزومه"))
        self.assertLess(msg.index("ارسال رزومه"), msg.index("مهارت‌ها"))
        self.assertEqual(msg.count("<a href="), 1)
        self.assertGreater(render(card, record.url, "جابینجا").index("ارسال رزومه"),
                           render(card, record.url, "جابینجا").index("مهارت‌ها"))
