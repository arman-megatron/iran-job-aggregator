import unittest

from tools.cycle_reconciliation import FIELDS
from tools.paced_report import CYCLE, JOURNAL, PENDING, SUMMARY, report


def sample():
    summary = dict.fromkeys(FIELDS, 0)
    summary.update(event=SUMMARY, outcome="sent", editorial_current=3, editorial_inserted=3,
                   editorial_batch_total=3, candidates_before_public_checks=4, eligible=4,
                   eligible_without_confirmed_send=3, sent=1)
    events = [summary, dict(event=PENDING, step=0, pending_in_scope=3)]
    for i in (1, 2):
        events.extend([dict(event=CYCLE, step=i, eligible_before=4-i, sent=1),
                       dict(event=PENDING, step=i, pending_in_scope=3-i)])
    events.append(dict(event=JOURNAL, batch_size=3, matched_confirmations=2,
                       distinct_receipts=2, unresolved=0))
    return dict(run_id=123, status="success", events=events)


class PacedReportTests(unittest.TestCase):
    def test_receipts_and_repeated_events_never_add_to_sends(self):
        run = sample()
        run["events"] *= 2
        result = report(run)
        self.assertEqual(result["reconciled_sent"], 3)
        self.assertEqual(result["distinct_receipts"], 2)
        self.assertEqual(result["last_pending_in_scope"], 1)
        self.assertIsNone(result["live_queue_size"])
        self.assertFalse(result["retry_authorized"])

    def test_missing_evidence(self):
        for i in range(7):
            run = sample()
            run["events"].pop(i)
            self.assertIsNone(report(run)["reconciled_sent"], i)
        self.assertIsNone(report(dict(sample(), events=[]))["observed_sent"])

    def test_unfinished(self):
        for status in ("in_progress", "failed", "cancelled", "unknown"):
            result = report(dict(sample(), status=status))
            self.assertEqual(result["observed_sent"], 3)
            self.assertIsNone(result["reconciled_sent"])

    def test_bad_rows(self):
        for row in (dict(event=CYCLE, step=1, eligible_before=3, sent=0),
                    dict(event=PENDING, step=True, pending_in_scope=2),
                    dict(event=CYCLE, step=3, eligible_before=1, sent=1),
                    dict(event="Published jobs", sent=1)):
            run = sample()
            run["events"].append(row)
            with self.assertRaises(ValueError):
                report(run)

    def test_zero_stops_drain(self):
        run = sample()
        run["events"][2]["sent"] = 0
        with self.assertRaises(ValueError):
            report(run)
        del run["events"][3:6]
        self.assertEqual(report(run)["reconciled_sent"], 1)
