# Publication incidents and emergency stop (E08 / E09 / E10)

## Status and boundaries

The Telegram client reports a redacted diagnostic on request failure, invalid
JSON or response structure, a rejected Bot API call, and explicit rate limiting.
The current publisher performs one request per attempted action. There is no
automatic retry, sleep, resend, claim release, new queue table or workflow
trigger. A persistent dead-letter queue (E08) and retry policy require a
separate design and verified production recovery checkpoint. Unresolved claims
already act as a durable blocking review state; they are not a retry queue.

No production data, credentials, destination configuration or scheduling
settings were altered in this development checkpoint. The following is an
operator procedure, not an instruction to pause a healthy live service.

## Interpreting a failure

The `telegram_api_failure` line in a collector's log is a compact JSON event.
It contains only known operation/failure labels, optional HTTP/API numeric
status codes in the range 100–599, and optional `retry_after_seconds` when the
Bot API explicitly reports error code 429 and provides an integer 0–86,400.
Out-of-range or malformed hints are omitted, so absence is inconclusive.
There is no captured request URL, token, chat identifier, message body,
description, or raw exception.

| Failure | Interpretation |
| --- | --- |
| request_failed | Transport failed or response not obtained; outcome may be unknown |
| invalid_json | HTTP response could not be decoded; HTTP status is only a hint |
| invalid_response | Unexpected Bot API response shape; do not assume success |
| api_rejected | Structured API rejection; numeric code may be present |
| rate_limited | Explicit JSON Bot API error code 429; optional rate-limit hint |

For failed `sendMessage` or `editMessageText` the diagnostic sets
`delivery_review_required`. The indicator is conservative. Neither an HTTP
status, a Bot API rejection, nor an elapsed rate-limit hint proves the absence
of a message in the intended channel. A send claim is still retained in the
journal until independent reconciliation. The preflight parser continues
to receive the same numeric API error strings, such as
`Telegram API error: 403`.

## Emergency stop (authorized operator)

1. Record the UTC time, recent workflow run references and the symptom.
   Inspect the latest send, the intended public destination and the journal.
   Keep the evidence private.
2. Disable **Cloud job aggregator** from the repository Actions workflow
   controls. Do not start a manual dispatch, re-run an old job or merge an
   editorial batch to try to recover a missing post. Pause the independent
   editorial process if needed and check any open editorial PRs. Stopping only
   the editorial supply does not stop the collector's schedule.
3. Inspect active/queued collector runs. Wait for in-flight attempts when it
   is safe to do so. If an urgent incident requires stopping an active run,
   cancellation does not reverse an accepted Telegram send; treat the
   interrupted publication as uncertain. An emergency stop is not confirmed
   until no collector run can still send. In a serious incident, authorized
   channel permission revocation is a separate operator decision.
4. Keep **Read-only aggregator health** available. Inspect destination preflight,
   journal health and confirmed sends. An intentionally disabled publisher can
   produce scheduling warnings; do not re-enable it solely to clear a warning.
   Setting `PRODUCTION_ENABLED` to false or empty is not a full stop: the
   current cloud workflow can fall back to the private test path and the
   production health workflow skips its job unless that variable is true.
   Disabling the publisher workflow is the explicit operational stop.
5. For a trusted private snapshot, the offline
   [publication report](publication-report.md) distinguishes confirmed sends,
   unresolved claims and legacy flags without displaying destination IDs.
   Use [backup and recovery](backup-recovery.md) to verify freshness and
   reconcile against the actual channel. A stale snapshot cannot settle
   an uncertain send; any production data or state change is a distinct
   authorized operator action.

## Reconciliation after a failed send

The journal's existing `sending` marker intentionally blocks subsequent
publishing. Do not automatically clear it because a rate-limit window elapsed,
a scheduled run failed, or the Telegram channel appears quiet. Inspect the
specific intended post and destination independently and reconcile its
state with the authoritative journal. A positive verified message ID and
a confirmed absence are different outcomes. If neither can be established,
keep the attempt unresolved and the publisher paused. The existing
`tools.recover_publication` command mutates state when resolving an attempt;
use it only for the independently established outcome with operator review
and the publisher stopped. Its inspect-only invocation currently initializes
the database, so use the read-only health/report tools for a read-only probe.

If recovery involves schema/queue changes, complete the actual production
backup/isolated restore evidence first. Before restarting, verify credentials,
destination permissions, journal reconciliation and the current job review
date/expiry. Explicitly re-enable the publisher only after those checks.
Observe the next normal cycle and its journal record; do not use a test send
to the public channel.

## Validation

The new module tests simulate responses and transport failures without
network access:

```powershell
python -m unittest discover -s tests -p test_telegram_api_diagnostics.py -v
```

These tests verify one request only, safe numeric hints, preflight-compatible
exception text, redaction, and fail-closed response handling. They do not prove
that a live emergency-stop drill or external rate-limit recovery has been
performed.
