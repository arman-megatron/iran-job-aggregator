from datetime import UTC, date, datetime, timedelta
import unittest

from publishers.queue_plan import QueueCandidate, QueueStatus, plan_queue
from publishers.release_policy import ReleasePolicy, ReleaseWindow


TODAY = date(2026, 12, 30)
NOW = datetime(2026, 12, 30, 8, 0, tzinfo=UTC)
POLICY = ReleasePolicy(True, 3, 15, (ReleaseWindow(0, 1440),))


def candidate(key, minutes, expiry=TODAY, reviewed=TODAY, verified=True):
    return QueueCandidate(key, NOW - timedelta(minutes=minutes), expiry, reviewed, verified)


class QueuePlanTests(unittest.TestCase):
    def plan(self, candidates, **kwargs):
        args = {
            "now": NOW,
            "confirmed_sends": (),
            "confirmed_candidate_ids": (),
            "unresolved_publication": False,
        }
        args.update(kwargs)
        return plan_queue(POLICY, candidates=candidates, **args)

    def test_fifo_ties_exact_duplicate_and_cycle_limit(self):
        rows = [candidate("b", 9), candidate("a", 9),
                candidate("new", 1), candidate("a", 2)]
        plan = self.plan(rows)
        self.assertEqual(plan, self.plan(reversed(rows)))
        self.assertEqual(plan.selected_candidate_id, "a")
        self.assertEqual([d.candidate_id for d in plan.decisions], ["a", "b", "new"])
        self.assertEqual([d.status for d in plan.decisions],
                         [QueueStatus.READY, QueueStatus.DEFERRED, QueueStatus.DEFERRED])
        self.assertEqual(plan.decisions[0].observations, 2)
        self.assertEqual(plan.decisions[1].reason, "cycle_limit")

    def test_invalid_facts_do_not_block_later_ready_candidate(self):
        rows = [candidate("expired", 9, expiry=TODAY - timedelta(days=1)),
                candidate("unknown-expiry", 8, expiry=None),
                candidate("stale", 7, reviewed=TODAY - timedelta(days=1)),
                candidate("unverified", 6, verified=False),
                candidate("conflict", 5),
                candidate("conflict", 4, expiry=TODAY + timedelta(days=1)),
                candidate("sent", 3), candidate("good", 2)]
        plan = self.plan(rows, confirmed_candidate_ids=("sent",))
        self.assertEqual(plan.selected_candidate_id, "good")
        self.assertEqual([d.reason for d in plan.decisions],
                         ["expired", "unknown_expiry", "current_verified_review_required",
                          "current_verified_review_required", "conflicting_duplicate",
                          "already_confirmed", "ready"])

    def test_global_uncertainty_never_selects_replay(self):
        plan = self.plan([candidate("sent", 5), candidate("pending", 1)],
                         confirmed_candidate_ids=("sent",), unresolved_publication=True)
        self.assertIsNone(plan.selected_candidate_id)
        self.assertEqual([d.status for d in plan.decisions],
                         [QueueStatus.HOLD, QueueStatus.REVIEW])

    def test_policy_deferrals_and_empty_queue(self):
        # Three confirmations today hit the cap.
        cap = self.plan([candidate("a", 4)],
                        confirmed_sends=[NOW - timedelta(minutes=n) for n in (30, 60, 90)])
        self.assertEqual(cap.decisions[0].reason, "daily_cap")
        self.assertEqual(cap.confirmed_today, 3)
        self.assertIsNotNone(cap.decisions[0].recheck_not_before_utc)
        pace = self.plan([candidate("a", 4)], confirmed_sends=[NOW - timedelta(minutes=5)])
        self.assertEqual(pace.decisions[0].reason, "minimum_gap")
        empty = self.plan([])
        self.assertIsNone(empty.selected_candidate_id)
        self.assertEqual(empty.decisions, ())

    def test_invalid_inputs_are_not_accepted(self):
        with self.assertRaises(ValueError):
            self.plan([], confirmed_sends=[NOW + timedelta(seconds=1)])
        with self.assertRaises(ValueError):
            self.plan([candidate("future", -1)])
        with self.assertRaises(ValueError):
            self.plan([], confirmed_candidate_ids="a")


if __name__ == "__main__":
    unittest.main()
