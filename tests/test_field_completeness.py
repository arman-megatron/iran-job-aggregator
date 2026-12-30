import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tools.field_completeness import (
    FIELDS, MAX_BYTES, completeness_report, load_private_batch, main,
)


def item(**updates):
    return {
        "link": "https://jobinja.ir/companies/example/jobs/test123",
        "verified": "2026-12-30",
        "title": "Synthetic role",
        "company": "Synthetic employer",
        "location": "تهران",
        "skills": "Python",
        **updates,
    }


class FieldCompletenessTests(unittest.TestCase):
    def test_partition_and_denominator_exclude_invalid_records(self):
        report = completeness_report([
            item(salary="توافقی", deadline="اعلام نشده"),
            item(salary="۱۰ میلیون تومان", work="تمام وقت", skills="نامشخص"),
            item(link="https://example.invalid"),
        ])
        self.assertEqual(report["population"], {
            "input_records": 3,
            "structurally_valid_records": 2,
            "structurally_invalid_records": 1,
        })
        fields = {row["field"]: row for row in report["fields"]}
        self.assertEqual(fields["salary"]["declared_fraction"], 0.5)
        self.assertEqual(fields["salary"]["unknown_placeholder"], 1)
        self.assertEqual(fields["deadline"]["omitted"], 1)
        self.assertEqual(fields["skills"]["unknown_placeholder"], 1)
        for row in report["fields"]:
            self.assertEqual(row["declared"] + row["unknown"], row["denominator"])
            self.assertEqual(row["unknown"], row["omitted"] + row["unknown_placeholder"])

    def test_zero_valid_records_has_null_fraction(self):
        for items in ([], [None, {"title": "Synthetic private text"}]):
            report = completeness_report(items)
            self.assertEqual({row["field"] for row in report["fields"]}, set(FIELDS))
            self.assertTrue(all(row["declared_fraction"] is None for row in report["fields"]))
            self.assertTrue(all(row["denominator"] == 0 for row in report["fields"]))

    def test_disclosure_not_truth_or_distinctness(self):
        full = item(work="پروژه ای", salary="مبلغ مشخص",
                    experience="بدون سابقه", skills="نامشخص | Python",
                    duties="توسعه", benefits="ندارد", deadline="فردا")
        report = completeness_report([full, full])
        self.assertEqual(report["records_all_target_fields_declared"], 2)
        self.assertFalse(report["distinct_vacancies_inferred"])
        self.assertFalse(report["live_source_verified"])
        self.assertFalse(report["publication_approved"])
        # Not a weighted transparency or numeric salary score.
        self.assertEqual(next(row for row in report["fields"] if row["field"] == "salary")["declared"], 2)

    def test_redaction_including_invalid_fields(self):
        raw = json.dumps(completeness_report([
            item(contact="person@example.invalid", subject="private phrase"),
            item(company="privacy sentinel", phone="invalid sentinel"),
            item(unexpected_private_key="raw sentinel"),
        ]))
        for sentinel in ("person@example.invalid", "private phrase", "privacy sentinel",
                         "invalid sentinel", "unexpected_private_key", "raw sentinel",
                         "https://", "Synthetic", "test123"):
            self.assertNotIn(sentinel, raw)

    def test_size_and_json_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "batch.json"
            for raw in (b'[{"title":"one","title":"two"}]', b'[NaN]',
                        b" " * (MAX_BYTES + 1)):
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    load_private_batch(path)
            with self.assertRaises(ValueError):
                completeness_report([{}] * 11)

    def test_cli_malformed_redacted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "batch-secret.json"
            path.write_text('{"private sentinel":', encoding="utf-8")
            output = io.StringIO()
            error = io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                with self.assertRaises(SystemExit) as result:
                    main(["--batch", str(path)])
            self.assertEqual(result.exception.code, 1)
            self.assertEqual(output.getvalue(), "")
            self.assertNotIn("private sentinel", error.getvalue())
            self.assertNotIn(str(path), error.getvalue())


if __name__ == "__main__":
    unittest.main()
