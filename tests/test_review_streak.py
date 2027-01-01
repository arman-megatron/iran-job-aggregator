import unittest
from tools.review_streak import evaluate
from tools.source_coverage import template, SOURCES
from tools.source_attempt_audit import attempt_template


def row(hour, technical=True):
    r = template()
    r["sources"]["jobinja"]["status"] = "blocked" if technical else "search_only"
    return dict(at=r["utc_date"] + f"T{hour:02}:00:00Z", review=r, attempts=attempt_template(),
                methods=dict.fromkeys(SOURCES, "reader"), technical_or_undated=technical,
                owner_needed=True)


class TestReviewStreak(unittest.TestCase):
    def test_once_until_reset(self):
        rows = [row(i, i != 3) for i in range(6)]
        self.assertEqual([x["escalate"] for x in evaluate(rows)], [False, True, False, False, False, True])

    def test_owner_gate(self):
        self.assertFalse(evaluate([row(0), dict(row(1), owner_needed=False)])[-1]["escalate"])

    def test_date_hold_and_unknown_method(self):
        r = row(0)
        r["methods"]["jobinja"] = "unknown"
        r["attempts"]["jobinja"] = 1
        r["review"]["sources"]["jobinja"].update(status="no_verified", reviewed=1, rejected={"date_unknown":1})
        self.assertEqual(evaluate([r])[0]["reviewed"], 1)

    def test_reject_inconsistent(self):
        for rows in ([row(1), row(1)], [dict(row(1), methods={})],
                     [dict(row(1, False), technical_or_undated=True)]):
            with self.assertRaises(ValueError):
                evaluate(rows)
