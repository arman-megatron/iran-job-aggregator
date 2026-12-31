# Advisory publication queue (E01 prototype)

This offline queue planner uses the existing E04/E15 release policy. It does
not reserve, claim, publish, mutate the database, or use Telegram. This is
a deterministic simulation for reviewing product decisions before implementing
a persistent queue. Current production behavior remains unchanged.

## Explicit inputs

Provide the actual decision time (timezone aware), approved release policy,
candidate observations, verified same-UTC-day facts, inclusive UTC expiry,
and journal-derived confirmed send times, confirmed candidate identities and
global unresolved-attempt status. IDs are opaque and case-sensitive, and the
adapter must use a stable, matching identity namespace for candidate and
confirmed IDs. Do not equate an omitted or inaccessible journal with an empty
history. Missing expiry or verification evidence holds a candidate rather
than guessing a value.

```python
from datetime import UTC, date, datetime
from publishers.queue_plan import QueueCandidate, plan_queue
from publishers.release_policy import ReleasePolicy, ReleaseWindow

# Synthetic example only; not a production policy.
policy = ReleasePolicy(True, 3, 15, (ReleaseWindow(9 * 60, 17 * 60),))
now = datetime(2026, 12, 30, 6, 0, tzinfo=UTC)
plan = plan_queue(
    policy,
    now=now,
    candidates=[QueueCandidate(
        "synthetic-01", now, date(2026, 12, 30), date(2026, 12, 30), True
    )],
    confirmed_sends=(),          # synthetic journal snapshot
    confirmed_candidate_ids=(),  # synthetic confirmed identity history
    unresolved_publication=False,
)
assert plan.selected_candidate_id == "synthetic-01"
```

## Decision semantics

Order is earliest UTC queue timestamp first, with exact identity as the stable
tie-breaker. Repeated observations of the same identity and facts collapse into
one row retaining the earliest queue timestamp. Conflicting facts within one
identity are held for review; a later observation does not silently replace an
earlier one. Confirmed identities remain held against replay. Unresolved global
publication claims block all remaining candidates before selection; no automatic
retry or queue advancement is authorized by this report.

| Status | Meaning |
| --- | --- |
| ready | First current, verified, unexpired candidate permitted by the supplied policy; proposed only |
| deferred | Daily cap, window, gap or policy stop prevents release, or one other candidate has already been selected this cycle |
| expired | Known UTC expiry passed |
| hold | Already confirmed, conflicting duplicate, unknown expiry or missing/stale verified review |
| review | Global unresolved publication; requires independent reconciliation |

Expired and held candidates do not prevent later ready candidates. At most
one candidate is selected per cycle, even with ample remaining capacity.
The result includes the available time lower bound for a policy recheck, not
a promise that the selected candidate can be sent at that time. The existing
eligibility checks and transaction-level reservation must be repeated at
actual release time. No quality weighting, category quotas or data-driven
priority claims are used (E05 remains deferred).

## Integration gate

- Finish the real production backup/restore checkpoint (F05/F06), emergency
  stop and independent review requirements (E10/E13).
- Keep E08/E09 diagnostics and uncertain-delivery handling in place before
  retry controls (E07).
- Obtain approved publication window and cap values; validate the real
  journal identity mapping and actual candidate freshness.
- Determine durable queue state changes only after these gates. Test atomic
  concurrency, transaction failure, expiry rechecks, and uncertain delivery
  in an isolated database before any production integration.

One focused synthetic test run:

```powershell
python -m unittest discover -s tests -p test_queue_plan.py -v
```

See also [MVP stability checkpoints](mvp-stability-checkpoint.md) for the later offline integration and outstanding production gates.
