import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from collectors.editorial_quality import (EditorialRecord, company_aliases, load_items,
                                          possible_duplicate, review, transparency, evidence_template,
                                          validate_evidence)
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

    def confirmed(self, record, history=()):
        evidence = evidence_template(record, history, TODAY)
        evidence["checks"] = dict.fromkeys(evidence["checks"], "confirmed")
        return evidence

    def test_numeric_pay_requires_adjacent_amount_and_currency(self):
        card = self.record().card
        for salary in ("حقوق توافقی، ۳ سال سابقه؛ پرداخت تومان", "۳ سال و تومان", "unknown", None):
            with self.subTest(salary=salary):
                self.assertIn("numeric_pay", transparency(dict(card, salary=salary))["missing"])
        for salary in ("۳۵ تا ۴۰ میلیون تومان", "USD 1,000", "$2500", "۳۵٬۰۰۰٬۰۰۰ تومان"):
            with self.subTest(salary=salary):
                self.assertNotIn("numeric_pay", transparency(dict(card, salary=salary))["missing"])

    def test_matching_city_containment_and_work_components(self):
        a = self.record()
        b = self.record(link="https://t.me/ce_job/42", company="ACME",
                        location="غرب تهران", work="حضوری")
        self.assertEqual(possible_duplicate(a, b), "possible_repost")
        self.assertIsNone(possible_duplicate(a, self.record(link=b.url, work="حضوری · پاره‌وقت")))

    def test_unknown_evidence_is_never_ready(self):
        a = self.record()
        evidence = evidence_template(a, [], TODAY)
        result = review(a, [], TODAY, evidence)
        self.assertEqual(result["queue_status"], "hold")
        self.assertEqual(result["application_route_status"], "not_live_checked")

    def test_current_manual_attestation_is_not_publish_approval(self):
        a = self.record()
        evidence = self.confirmed(a)
        result = review(a, [], TODAY, evidence)
        self.assertEqual(result["queue_status"], "ready_for_editor")
        self.assertEqual(result["evidence_status"], "manual_attestation_current")
        self.assertEqual(result["application_route_status"], "manually_confirmed")
        self.assertNotIn("publish", result)
        evidence["checks"]["application_route"] = "rejected"
        self.assertEqual(review(a, [], TODAY, evidence)["queue_status"], "rejected")

    def test_attestation_invalidated_by_record_or_history_or_day_changes(self):
        a = self.record()
        evidence = self.confirmed(a)
        for record, history, today in [
            (self.record(salary="۴۰ میلیون تومان"), [], TODAY),
            (a, [self.record(link="https://t.me/ce_job/98", title="Different")], TODAY),
            (a, [], date(2026, 12, 30)),
        ]:
            with self.subTest(today=today, record=record.source_key):
                result = review(record, history, today, evidence)
                self.assertEqual(result["queue_status"], "hold")
                self.assertEqual(result["evidence_status"], "stale_or_mismatched_attestation")

    def test_duplicate_resolutions_never_override_same_listing(self):
        a = self.record()
        history = [self.record(link="https://t.me/ce_job/42")]
        evidence = self.confirmed(a, history)
        self.assertEqual(review(a, history, TODAY, evidence)["queue_status"], "hold")
        evidence["matches"][history[0].source_key] = "distinct"
        self.assertEqual(review(a, history, TODAY, evidence)["queue_status"], "ready_for_editor")
        evidence["matches"][history[0].source_key] = "duplicate"
        self.assertEqual(review(a, history, TODAY, evidence)["queue_status"], "rejected")
        exact = [self.record()]
        evidence = self.confirmed(a, exact)
        evidence["matches"][a.source_key] = "distinct"
        self.assertEqual(review(a, exact, TODAY, evidence)["queue_status"], "rejected")

    def test_sidecar_validation_and_legacy_history(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "batch.json"
            e = Path(tmp) / "evidence.json"
            p.write_text(json.dumps([item(link="https://t.me/ce_job/1417")]))
            entries = inspect_batch(p, today=TODAY, prepare_evidence=True)
            self.assertIn("telegram:ce_job:1417", entries[0]["matches"])
            entries[0]["checks"] = dict.fromkeys(entries[0]["checks"], "confirmed")
            e.write_text(json.dumps(entries))
            result = inspect_batch(p, evidence_path=e, today=TODAY)
            self.assertEqual(result[0]["queue_status"], "rejected")
            entries[0]["checks"]["source_access"] = ["confirmed"]
            with self.assertRaises(ValueError):
                validate_evidence(entries[0])

    def test_git_history_uses_local_bounded_commands(self):
        from tools.editorial_review import git_history
        sha = "a" * 40
        with patch("tools.editorial_review._git", side_effect=[
            sha + "\n", sha + "\n" + "b" * 40 + "\n",
            "100644 blob ab editorial/batch.json\n",
            json.dumps([item()]),
        ]) as git:
            records, truncated = git_history("main", 1)
        self.assertTrue(truncated)
        self.assertEqual(records[0].source_key, "jobinja:42")
        self.assertEqual(git.call_args_list[1].args[2], "--max-count=2")
        with self.assertRaises(ValueError):
            git_history("--all")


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
