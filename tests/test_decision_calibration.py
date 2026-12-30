import copy
import unittest

from tools.decision_calibration import calibrate, template


def sheet(*labels):
    result = template(len(labels))
    for row, label in zip(result["cases"], labels):
        row["decision"] = label
    return result


class DecisionCalibrationTests(unittest.TestCase):
    def test_explicit_truth_and_binary_denominators(self):
        p = sheet("ready_for_editor", "rejected", "hold", "ready_for_editor",
                  "hold", "ready_for_editor", "ready_for_editor")
        a = sheet("ready_for_editor", "ready_for_editor", "ready_for_editor",
                  "rejected", "rejected", "hold", "hold")
        b = sheet("ready_for_editor", "ready_for_editor", "hold",
                  "rejected", "rejected", "hold", "hold")
        t = sheet("ready_for_editor", "ready_for_editor", "ready_for_editor",
                  "rejected", "rejected", "hold", None)
        report = calibrate(p, a, b, t)
        self.assertEqual(report["explicitly_adjudicated_cases"], 6)
        self.assertEqual(report["binary_eligibility_cases"], 5)
        self.assertEqual(report["binary_excluded_cases"], 2)
        self.assertEqual(report["false_negative_not_ready"], 2)
        self.assertEqual(report["false_negative_rejected"], 1)
        self.assertEqual(report["false_negative_held"], 1)
        self.assertEqual(report["false_positive_ready"], 1)
        self.assertEqual(report["true_positive_ready"], 1)
        self.assertEqual(report["true_negative_not_ready"], 1)
        self.assertEqual(report["false_negative_rate"]["denominator"], 3)
        self.assertEqual(report["false_positive_rate"]["denominator"], 2)
        self.assertEqual(report["policy_ready_on_adjudicated_hold"], 1)
        self.assertEqual(report["policy_ready_on_unadjudicated"], 1)
        self.assertEqual(report["reviewer_disagreement_cases"], 1)
        self.assertEqual(report["three_way_exact_agreement"]["numerator"], 1)
        self.assertFalse(report["publication_approval"])
        self.assertNotIn("J001", str(report))

    def test_agreement_does_not_make_truth(self):
        report = calibrate(sheet("rejected"), sheet("ready_for_editor"),
                           sheet("ready_for_editor"), sheet(None))
        self.assertEqual(report["reviewer_agreement"]["rate"], 1)
        self.assertEqual(report["unadjudicated_cases"], 1)
        self.assertEqual(report["false_negative_not_ready"], 0)
        self.assertIsNone(report["false_negative_rate"]["rate"])

    def test_hold_is_not_binary_negative(self):
        report = calibrate(sheet("ready_for_editor"), sheet("hold"),
                           sheet("hold"), sheet("hold"))
        self.assertEqual(report["adjudicated_hold_cases"], 1)
        self.assertEqual(report["binary_eligibility_cases"], 0)
        self.assertEqual(report["false_positive_ready"], 0)
        self.assertIsNone(report["false_positive_rate"]["rate"])

    def test_adjudication_requires_two_labels(self):
        with self.assertRaises(ValueError):
            calibrate(sheet("hold"), sheet(None), sheet("hold"), sheet("hold"))

    def test_reviewer_pair_can_be_incomplete_but_excluded(self):
        report = calibrate(sheet("hold"), sheet(None),
                           sheet("hold"), sheet(None))
        self.assertEqual(report["both_reviewers_labeled"], 0)
        self.assertIsNone(report["reviewer_agreement"]["rate"])
        self.assertEqual(report["binary_excluded_cases"], 1)

    def test_policy_requires_actual_label(self):
        with self.assertRaises(ValueError):
            calibrate(sheet(None), sheet("rejected"), sheet("hold"), sheet(None))

    def test_case_alignment_and_duplicates(self):
        a = sheet("hold")
        other = copy.deepcopy(a)
        other["cases"][0]["case_id"] = "J002"
        with self.assertRaises(ValueError):
            calibrate(a, a, a, other)
        duplicated = sheet("hold", "rejected")
        duplicated["cases"][1]["case_id"] = "J001"
        with self.assertRaises(ValueError):
            calibrate(duplicated, duplicated, duplicated, duplicated)

    def test_reject_extra_information_and_invalid_labels(self):
        bad = sheet("hold")
        bad["cases"][0]["notes"] = "private source detail"
        good = sheet("hold")
        with self.assertRaises(ValueError):
            calibrate(bad, good, good, good)
        invalid = sheet("approve")
        with self.assertRaises(ValueError):
            calibrate(invalid, good, good, good)

    def test_template_bounds(self):
        for count in (0, 101, True, "50"):
            with self.assertRaises(ValueError):
                template(count)
        self.assertEqual(len(template(50)["cases"]), 50)

    def test_large_sample_does_not_authorize_policy_change(self):
        p = sheet(*(["ready_for_editor"] * 50))
        report = calibrate(p, p, p, p)
        self.assertTrue(report["binary_sample_target_met"])
        self.assertFalse(report["threshold_changes_authorized"])
        self.assertFalse(report["reviewer_independence_proven"])
