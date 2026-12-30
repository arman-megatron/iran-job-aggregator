import unittest
from datetime import UTC, date, datetime, timedelta

from publishers.release_policy import (
    ReleasePolicy, ReleaseReason, ReleaseWindow, plan_release, tehran_day_bounds,
)


class ReleasePolicyTests(unittest.TestCase):
    def setUp(self):
        # 00:01 Tehran on the following local day; UTC expiry is inclusive.
        self.now = datetime(2026, 12, 30, 20, 31, tzinfo=UTC)
        self.policy = ReleasePolicy(True, 2, 15, (ReleaseWindow(0, 1440),))

    def plan(self, *, policy=None, sends=(), unresolved=False, expiry=None, now=None):
        return plan_release(
            policy if policy is not None else self.policy,
            now=now if now is not None else self.now,
            expires_on_utc=expiry if expiry is not None else date(2026, 12, 30),
            confirmed_sends=sends,
            unresolved_publication=unresolved,
        )

    def test_tehran_day_resets_but_utc_expiry_does_not(self):
        start, end = tehran_day_bounds(self.now)
        self.assertEqual(start, datetime(2026, 12, 30, 20, 30, tzinfo=UTC))
        self.assertEqual(end, datetime(2026, 12, 31, 20, 30, tzinfo=UTC))
        result = self.plan(sends=(start - timedelta(hours=2),))
        self.assertEqual(result.tehran_day, date(2026, 12, 31))
        self.assertEqual(result.confirmed_today, 0)
        self.assertTrue(result.eligible)
        # 00:01 UTC on the following date, editorial verification has expired.
        self.assertEqual(self.plan(now=datetime(2026, 12, 31, 0, 1, tzinfo=UTC)).reason,
                         ReleaseReason.EXPIRED)

    def test_daily_cap_counts_the_local_boundary(self):
        start, end = tehran_day_bounds(self.now)
        result = self.plan(sends=(start - timedelta(seconds=1), start, self.now))
        self.assertEqual(result.confirmed_today, 2)
        self.assertEqual(result.reason, ReleaseReason.DAILY_CAP)
        self.assertEqual(result.recheck_not_before_utc, end)
        zero = self.plan(policy=ReleasePolicy(True, 0, 0, (ReleaseWindow(0, 1440),)))
        self.assertEqual(zero.reason, ReleaseReason.DAILY_CAP)
        self.assertIsNone(zero.recheck_not_before_utc)

    def test_exact_pacing_boundary_and_older_day_send(self):
        sent = self.now - timedelta(minutes=15)
        self.assertTrue(self.plan(sends=(sent,)).eligible)
        recent = sent + timedelta(seconds=1)
        result = self.plan(sends=(recent,))
        self.assertEqual(result.confirmed_today, 0)
        self.assertEqual(result.reason, ReleaseReason.MINIMUM_GAP)
        self.assertEqual(result.recheck_not_before_utc, recent + timedelta(minutes=15))

    def test_window_boundaries_and_empty_window(self):
        window = ReleaseWindow(9 * 60, 17 * 60)
        overnight = ReleaseWindow(23 * 60, 2 * 60)
        self.assertFalse(window.contains(539))
        self.assertTrue(window.contains(540))
        self.assertFalse(window.contains(1020))
        self.assertTrue(overnight.contains(1380))
        self.assertTrue(overnight.contains(0))
        self.assertFalse(overnight.contains(120))
        # Integration: 05:30 UTC = 09:00 Tehran, opens exactly at that minute.
        policy = ReleasePolicy(True, 2, 15, (window,))
        opened = datetime(2026, 12, 30, 5, 30, tzinfo=UTC)
        self.assertEqual(self.plan(policy=policy, now=opened - timedelta(seconds=1)).reason,
                         ReleaseReason.OUTSIDE_WINDOW)
        self.assertTrue(self.plan(policy=policy, now=opened).eligible)
        closed = ReleasePolicy(True, 2, 15, ())
        self.assertEqual(self.plan(policy=closed).reason, ReleaseReason.OUTSIDE_WINDOW)

    def test_safety_precedence(self):
        disabled = ReleasePolicy(False, 2, 15, (ReleaseWindow(0, 1440),))
        self.assertEqual(self.plan(policy=disabled, unresolved=True).reason,
                         ReleaseReason.REVIEW_REQUIRED)
        self.assertEqual(self.plan(policy=disabled).reason, ReleaseReason.DISABLED)

    def test_missing_or_invalid_inputs_fail_closed(self):
        with self.assertRaises(ValueError):
            ReleaseWindow(0, 0)
        with self.assertRaises(ValueError):
            ReleasePolicy(True, True, 15, ())
        with self.assertRaises(ValueError):
            self.plan(now=datetime(2026, 12, 30, 20, 31))
        with self.assertRaises(ValueError):
            self.plan(sends=(self.now + timedelta(seconds=1),))
        with self.assertRaises(ValueError):
            self.plan(unresolved=None)
