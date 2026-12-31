# Release policy planner (E04 / E15)

## Status

This is an isolated, offline design component. It does not import Telegram,
the scheduler, environment secrets or any database connection. It does not
change the existing 15-minute atomic pacing guard, 30-minute best-effort
schedule, one-post-per-cycle limit, or the public channel.

The product owner has not chosen a daily cap or publication hours. The planner
requires both explicitly, alongside an enabled flag and a minimum gap. An empty
window list or a cap of zero prevents release. A gap of zero disables the
planner's additional pacing constraint, but cannot override existing production
safety. Do not select operational defaults from the example below.

## Policy and time semantics

- Publication windows recur daily in `Asia/Tehran`. They are half-open
  intervals, inclusive at the start and exclusive at the end. Use minutes since
  midnight, 0 to 1440. A window with its end before its start crosses midnight.
  Use `ReleaseWindow(0, 1440)` explicitly for all day.
- A Tehran day counts successful, confirmed sends to the target destination
  from local midnight until the next midnight. `tehran_day_bounds` exposes
  those boundaries as UTC timestamps for an eventual journal query.
- Publication gap is measured between UTC instants, including a confirmed
  send before today's Tehran midnight.
- The candidate expiry remains an inclusive UTC date, matching the current
  cloud editorial contract. A new local day does not renew the editorial
  verification date. An expired candidate must be reviewed again.
- Every timestamp must be timezone aware. SQLite journal timestamps are
  currently written in UTC without a timezone suffix; an eventual adapter
  must explicitly interpret them as UTC and reject malformed values or
  impossible future timestamps. No fixed Tehran offset fallback is used.
  Python needs the IANA timezone database available. On a Windows installation
  without IANA data, install the `tzdata` package in the development
  environment before running the targeted test.

## Pure decision example (illustrative values only)

```python
from datetime import UTC, date, datetime
from publishers.release_policy import ReleasePolicy, ReleaseWindow, plan_release

policy = ReleasePolicy(
    enabled=True,
    daily_cap=3,                          # example, not production
    min_gap_minutes=15,
    windows=(ReleaseWindow(9 * 60, 17 * 60),),
)
decision = plan_release(
    policy,
    now=datetime(2026, 12, 30, 6, 0, tzinfo=UTC),
    expires_on_utc=date(2026, 12, 30),
    confirmed_sends=(),                    # synthetic journal snapshot only
    unresolved_publication=False,         # actual global guard must be queried
)
print(decision.reason, decision.eligible)
```

| Decision | Meaning |
| --- | --- |
| review_required | Unresolved journal claim. Independently reconcile before resuming; never resend automatically. |
| disabled | Explicit policy stop. No automatic time-based recovery. |
| expired | Candidate UTC expiry passed. Requires fresh editorial evidence. |
| daily_cap | Confirmed sends reached the configured Tehran-day cap. |
| outside_window | The Tehran local time is outside all approved windows. |
| minimum_gap | Last confirmed send is too recent. |
| ready | This policy screen allows a candidate to proceed to the existing eligibility and publication claim checks. |

The result includes the Tehran calendar day, count of confirmed sends for it,
and a UTC lower bound for the next recheck after a daily cap or minimum gap
when one exists. A recheck time is neither a booked send nor proof the job
will remain eligible. The planner does not estimate a guaranteed execution
time or automatically choose the next candidate.

## Integration gates

1. Confirm real Turso backup and separate restore evidence (F05/F06), resolve
   outstanding publication claims, and finish the emergency stop and review
   design before changing durable queue state (E10/E13 → E01).
2. Agree on product values for the daily cap and permitted Tehran windows.
   No publication-frequency guarantee should be inferred from them.
3. Build a read-only adapter for simulation from an authoritative journal.
   Supply every confirmed target-destination send in the current Tehran day
   and the latest earlier confirmation if one exists. Include unresolved
   attempts from all destinations because the existing guard is global.
   Missing or incomplete journal evidence cannot be treated as an empty
   send history. Keep IDs and sensitive row contents out of logs.
4. Enforce the approved policy with the actual eligibility and claim
   transaction, not only an early Python calculation. Re-evaluate the clock,
   expiry, cap, window, pace and unresolved state under the same reservation
   boundary before sending. Keep independent destination verification and
   the existing global halt for uncertain delivery. Do not bypass the limit
   using manual dispatch or an alternate worker.
5. Verify concurrent cap claims across UTC and Tehran midnight, push and
   schedule overlap, emergency stop and resumptions, stale queue entries,
   and uncertain delivery in an isolated database. Do not send test messages
   to production. Only then integrate the policy and queue with the publisher.

Targeted test checkpoint:

```powershell
python -m unittest discover -s tests -p test_release_policy.py -v
```

The tests cover explicit input validation, uncertainty, disabled release,
daily cap, both calendar boundaries, exact pace and local-time windows. They
are synthetic policy tests and prove no live scheduler, channel or concurrency
behavior. Full integration and concurrency tests remain necessary with the
future production wiring.

See also [MVP stability checkpoints](mvp-stability-checkpoint.md) for the later offline integration and outstanding production gates.
