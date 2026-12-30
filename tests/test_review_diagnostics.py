from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from collectors.editorial_quality import EditorialRecord, evidence_template, review
from tools.editorial_review import inspect_batch
from tools.review_diagnostics import diagnose, summarize


TODAY = date(2026, 12, 30)


def record(**fields):
    item = {
        "link": "https://jobinja.ir/companies/acme/jobs/9999", "verified": TODAY.isoformat(),
        "title": "Analyst", "company": "Acme", "location": "Tehran",
        "skills": "SQL", "contact": "example@example.org"
    }
    item.update(fields)
    return EditorialRecord.from_item(item)


def evidence(candidate, history=()):
    template = evidence_template(candidate, history, TODAY)
    template["checks"] = dict.fromkeys(template["checks"], "confirmed")
    return template


class ReviewDiagnostics(unittest.TestCase):
    def test_missing_optional_fields_never_become_a_reason(self):
        candidate = record()
        report = summarize([review(candidate, [], TODAY, evidence(candidate))])
        self.assertEqual(report["queue_status_counts"], {
            "hold": 0, "rejected": 0, "ready_for_editor": 1,
        })
        self.assertEqual(report["hard_reason_counts"], {})
        self.assertEqual(report["unresolved_reason_counts"], {})
        self.assertEqual(report["transparency_missing_counts"]["numeric_pay"], 1)
        self.assertEqual(report["transparency_missing_counts"]["benefits"], 1)
        self.assertEqual(report["transparency_missing_counts"]["deadline"], 1)
        self.assertFalse(report["publication_approval"])
        self.assertFalse(report["discovery_coverage_proven"])

    def test_missing_checks_are_holds_and_overlap(self):
        candidate = record(location="نامشخص", work="unknown", skills="نامشخص")
        report = summarize([review(candidate, [], TODAY)])
        self.assertEqual(report["queue_status_counts"]["hold"], 1)
        self.assertEqual(report["hard_reason_counts"], {})
        counts = report["unresolved_reason_counts"]
        self.assertEqual(counts["unknown_work_location"], 1)
        self.assertEqual(counts["unknown_role_details"], 1)
        self.assertEqual(counts["source_access_requires_confirmation"], 1)
        self.assertEqual(counts["live_application_route_requires_confirmation"], 1)
        self.assertGreater(sum(counts.values()), report["evaluated_candidates"])

    def test_hard_rejected_share_permission_never_inferred_ready(self):
        candidate = record()
        attestation = evidence(candidate)
        attestation["checks"]["share_permission"] = "rejected"
        attestation["checks"]["employer_identity"] = "unknown"
        report = summarize([review(candidate, [], TODAY, attestation)])
        self.assertEqual(report["queue_status_counts"]["rejected"], 1)
        self.assertEqual(report["hard_reason_counts"], {"share_permission_rejected": 1})
        self.assertEqual(report["unresolved_reason_counts"], {"employer_identity_requires_confirmation": 1})
        self.assertEqual(report["reason_counts_by_queue_status"]["hold"], {})

    def test_exact_duplicate_and_possible_repost_are_distinct(self):
        candidate = record()
        history = [record(link="https://t.me/ce_job/9999")]
        report = summarize([review(candidate, history, TODAY, evidence(candidate, history)),
                            review(candidate, [candidate], TODAY)])
        self.assertEqual(report["queue_status_counts"]["hold"], 1)
        self.assertEqual(report["queue_status_counts"]["rejected"], 1)
        self.assertEqual(report["hard_reason_counts"]["exact_duplicate"], 1)
        self.assertEqual(report["unresolved_reason_counts"]["duplicate_review_required"], 1)

    def test_stale_verification_is_hold_expiry_is_reject(self):
        old = record(verified="2026-12-29")
        expired = record(verified="2026-12-29", valid_until="2026-12-29")
        report = summarize([review(old, [], TODAY), review(expired, [], TODAY)])
        self.assertEqual(report["queue_status_counts"]["hold"], 1)
        self.assertEqual(report["queue_status_counts"]["rejected"], 1)
        self.assertEqual(report["hard_reason_counts"]["expired"], 1)
        self.assertEqual(report["unresolved_reason_counts"]["stale_verification"], 1)

    def test_diagnose_matches_inspector_and_does_not_leak_private_details(self):
        item = {"link":"https://jobinja.ir/companies/acme/jobs/9999",
                "verified": TODAY.isoformat(), "title": "PRIVATE_TITLE",
                "company": "PRIVATE_COMPANY", "location": "Tehran",
                "skills": "SQL", "contact": "private@example.org"}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "private-batch.json"
            path.write_text(json.dumps([item]), encoding="utf-8")
            report = diagnose(path, today=TODAY)
            self.assertEqual(report, summarize(inspect_batch(path, today=TODAY)))
            payload = json.dumps(report)
            for private in (item["title"], item["company"], item["link"], item["contact"]):
                self.assertNotIn(private, payload)
            path.write_text('[{"title":"broken"}]', encoding="utf-8")
            with self.assertRaises(ValueError):
                diagnose(path, today=TODAY)

    def test_unknown_reason_fails_closed(self):
        candidate = record()
        outcome = review(candidate, [], TODAY)
        outcome["review_reasons"].append("future_reason_or_private_data")
        with self.assertRaises(ValueError):
            summarize([outcome])

    def test_empty_batch_is_not_source_coverage(self):
        report = summarize([])
        self.assertEqual(report["evaluated_candidates"], 0)
        self.assertFalse(report["discovery_coverage_proven"])
        self.assertFalse(report["complete_history_proven"])


if __name__ == "__main__":
    unittest.main()
