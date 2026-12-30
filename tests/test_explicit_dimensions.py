import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tools.explicit_dimensions import enrich_batch, seniority, work_dimensions, skills, main


def item(**updates):
    return {"link": "https://jobinja.ir/companies/example/jobs/test123", "verified": "2026-12-30",
            "title": "Synthetic role", "company": "Synthetic employer", "location": "تهران",
            "skills": "Python", **updates}


class ExplicitDimensionsTests(unittest.TestCase):
    def test_explicit_aliases_only_and_dimensions_independent(self):
        report = enrich_batch([item(title="Senior Data Analyst", work="تمام‌وقت، غیـرحضوری"),
                               item(title="کارآموز تحلیل داده", work="کارآموزی | تمام وقت | غیرحضوری"),
                               item(work="پروژه‌ای و ترکیبی")])
        a, b, c = report["rows"]
        self.assertEqual(a["seniority"], {"status": "declared", "value": "senior"})
        # Unrecognized spelling is held; no invented onsite or remote.
        self.assertEqual(a["work_mode"]["value"], None)
        self.assertEqual(a["work_mode"]["status"], "ambiguous")
        self.assertEqual(b["seniority"]["value"], "intern")
        self.assertEqual(b["workload"]["value"], "full_time")
        self.assertEqual(b["work_mode"]["value"], "remote")
        self.assertEqual(b["engagement"]["value"], "internship")
        self.assertEqual(c["engagement"]["value"], "project")
        self.assertEqual(c["work_mode"]["value"], "hybrid")
        self.assertEqual(c["workload"]["status"], "unknown")
        self.assertFalse(report["live_source_verified"])
        self.assertFalse(report["publication_approved"])
        self.assertTrue(report["manual_review_required"])

    def test_negation_prose_and_conflicting_modes_are_not_labels(self):
        for statement in ("بدون دورکاری", "remote excluded", "حضوری در صورت نیاز",
                          "remote or onsite", "تمام وقت و بدون دورکاری", "full-time with remote possible"):
            self.assertTrue(all(v["value"] is None for v in work_dimensions(statement).values()), statement)
        conflict = work_dimensions("حضوری | دورکاری | پاره وقت")
        self.assertEqual(conflict["work_mode"], {"status": "ambiguous", "value": None})
        self.assertEqual(conflict["workload"]["value"], "part_time")
        self.assertEqual(work_dimensions("تمام‌وقت - حضوری")["work_mode"]["value"], "onsite")
        self.assertEqual(work_dimensions("full-time and remote")["workload"]["value"], "full_time")
        self.assertEqual(work_dimensions("اعلام نشده")["work_mode"]["status"], "unknown")
        self.assertEqual(work_dimensions("full-time")["engagement"]["value"], None)
        self.assertEqual(work_dimensions("قراردادی")["engagement"]["value"], None)

    def test_no_inference_from_experience_degree_or_title_role(self):
        for title in ("Junior or Senior Analyst", "not senior", "مشاور ارشد فروش", "مدرک کارشناسی ارشد"):
            self.assertEqual(seniority(title), {"status": "ambiguous", "value": None})
        for title in ("Product Manager", "مهندس عمران", "Analyst", "Software Engineer"):
            self.assertEqual(seniority(title), {"status": "unknown", "value": None})
        self.assertEqual(enrich_batch([item(experience="۱۰ سال")])["rows"][0]["seniority"]["value"], None)
        self.assertEqual(seniority("Analyst (Senior)")["value"], "senior")

    def test_skills_exact_no_echo_no_substrings_or_proficiency_claim(self):
        result = skills(["Python", "پایتون", "SQL", "C++", "نامشخص", "No Excel required", "SQL Server",
                         "آشنایی با Git", "person@example.invalid", "private sentinel"])
        self.assertEqual(result, {"status": "partial", "recognized": ["cpp", "python", "sql"],
                                  "unknown_items": 1, "unmapped_items": 5})
        self.assertEqual(skills(["اعلام نشده"])["status"], "unknown")
        self.assertEqual(skills(["private other"])["status"], "unmapped")
        self.assertEqual(skills(["React"])["status"], "declared")

    def test_invalid_records_are_separate_and_only_enum_output(self):
        result = enrich_batch([item(company="private employer", contact="person@example.invalid",
                                   skills="private skill | Python", title="Senior private title"),
                               item(link="https://example.invalid"), None])
        self.assertEqual(result["rows"][1:], [{"row": 2, "status": "invalid"}, {"row": 3, "status": "invalid"}])
        output = json.dumps(result)
        for secret in ("private employer", "person@example.invalid", "private skill", "private title", "https://", "test123"):
            self.assertNotIn(secret, output)
        for invalid in ({}, [{}] * 11):
            with self.assertRaises(ValueError):
                enrich_batch(invalid)

    def test_cli_malformed_private_json_is_redacted_and_valid_report_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sensitive.json"
            path.write_text('[{"work":"private sentinel","work":"remote"}]', encoding="utf-8")
            output, error = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                with self.assertRaises(SystemExit) as exc:
                    main(["--batch", str(path)])
            self.assertEqual(exc.exception.code, 1)
            self.assertNotIn(str(path), error.getvalue())
            self.assertNotIn("private sentinel", error.getvalue())
            self.assertEqual(output.getvalue(), "")
            path.write_text(json.dumps([item(work="remote")]), encoding="utf-8")
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["--batch", str(path)]), 0)
            self.assertEqual(json.loads(output.getvalue())["rows"][0]["work_mode"]["value"], "remote")
