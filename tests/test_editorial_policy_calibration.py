"""Regression cases for editorial eligibility; all vacancies are synthetic."""

from datetime import date
import unittest

from collectors.editorial_quality import EditorialRecord, evidence_template, review


TODAY = date(2026, 12, 30)


def record(**fields):
    item = {
        "link": "https://jobinja.ir/companies/example/jobs/123456",
        "verified": TODAY.isoformat(),
        "title": "Synthetic analyst",
        "company": "Synthetic employer",
        "location": "تهران",
        "skills": "SQL",
    }
    item.update(fields)
    return EditorialRecord.from_item(item)


def confirmed(candidate, history=()):
    evidence = evidence_template(candidate, history, TODAY)
    evidence["checks"] = dict.fromkeys(evidence["checks"], "confirmed")
    return evidence


class EditorialPolicyCalibration(unittest.TestCase):
    def assert_ready(self, candidate, history=()):
        result = review(candidate, history, TODAY, confirmed(candidate, history))
        self.assertEqual(result["queue_status"], "ready_for_editor")
        self.assertEqual(result["review_reasons"], [])
        return result

    def test_explicit_unknown_optional_fields_do_not_disqualify(self):
        candidate = record(
            salary="توافقی",
            benefits="اعلام نشده",
            deadline="not disclosed",
            experience="نامشخص",
            duties="unknown",
        )
        self.assertIsNone(candidate.valid_until)
        result = self.assert_ready(candidate)
        self.assertLess(result["transparency"]["score"], 50)
        self.assertTrue(
            {"numeric_pay", "benefits", "deadline", "experience", "duties"}
            <= set(result["transparency"]["missing"])
        )

    def test_known_location_with_omitted_or_unknown_work_is_sufficient(self):
        for fields in ({}, {"work": "نامشخص"}):
            with self.subTest(fields=fields):
                self.assert_ready(record(**fields))

    def test_known_work_with_unknown_or_omitted_location_is_sufficient(self):
        candidate = record(location="اعلام نشده", work="دورکاری")
        self.assert_ready(candidate)
        # Omitting the optional location entirely must also work.
        candidate = EditorialRecord.from_item(
            {
                "link": "https://jobinja.ir/companies/example/jobs/123456",
                "verified": TODAY.isoformat(),
                "title": "Synthetic analyst",
                "company": "Synthetic employer",
                "work": "Remote",
                "experience": "Entry level",
            }
        )
        self.assert_ready(candidate)

    def test_one_known_role_detail_is_sufficient(self):
        for fields in (
            {"skills": "SQL", "duties": "unknown", "experience": "نامشخص"},
            {"skills": "unknown", "duties": "گزارش گیری", "experience": "نامشخص"},
            {"skills": "unknown", "duties": "نامشخص", "experience": "بدون سابقه"},
        ):
            with self.subTest(fields=fields):
                self.assert_ready(record(**fields))

    def test_unknown_essential_context_remains_hold(self):
        candidate = record(
            location="اعلام نشده", work="unknown", skills="نامشخص",
            duties="not specified", experience="نامعلوم",
        )
        result = review(candidate, [], TODAY, confirmed(candidate))
        self.assertEqual(result["queue_status"], "hold")
        self.assertEqual(
            set(result["review_reasons"]),
            {"unknown_work_location", "unknown_role_details"},
        )

    def test_unavailable_evidence_is_hold_not_rejection_or_approval(self):
        candidate = record(salary="unknown", benefits="اعلام نشده")
        for check in (
            "source_access", "employer_identity", "application_route",
            "share_permission", "vacancy_open", "history_review",
        ):
            with self.subTest(check=check):
                evidence = confirmed(candidate)
                evidence["checks"][check] = "unknown"
                result = review(candidate, [], TODAY, evidence)
                self.assertEqual(result["queue_status"], "hold")
                self.assertTrue(result["review_required"])
                self.assertEqual(len(result["review_reasons"]), 1)

    def test_confirmed_failure_is_rejected_even_with_low_optional_completeness(self):
        candidate = record(salary="unknown", deadline="تعیین نشده")
        evidence = confirmed(candidate)
        evidence["checks"]["vacancy_open"] = "rejected"
        result = review(candidate, [], TODAY, evidence)
        self.assertEqual(result["queue_status"], "rejected")
        self.assertEqual(result["review_reasons"], ["vacancy_open_rejected"])

    def test_unresolved_cross_source_match_is_not_a_definite_rejection(self):
        candidate = record()
        historical = record(link="https://t.me/forte_openpositions/123456")
        history = [historical]
        evidence = confirmed(candidate, history)
        result = review(candidate, history, TODAY, evidence)
        self.assertEqual(result["queue_status"], "hold")
        self.assertEqual(result["review_reasons"], ["duplicate_review_required"])
        evidence["matches"][historical.source_key] = "distinct"
        self.assertEqual(
            review(candidate, history, TODAY, evidence)["queue_status"],
            "ready_for_editor",
        )
        # Exact identity can never be cleared by a manual checkbox.
        history = [candidate]
        evidence = confirmed(candidate, history)
        evidence["matches"][candidate.source_key] = "distinct"
        self.assertEqual(
            review(candidate, history, TODAY, evidence)["queue_status"], "rejected"
        )


if __name__ == "__main__":
    unittest.main()
