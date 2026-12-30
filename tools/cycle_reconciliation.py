"""Reconcile bounded, operator-supplied production observations offline."""

import argparse
from collections import Counter
import json
import re
import sys
from datetime import datetime, UTC

MAX_RUNS = 200
MAX_BYTES = 256 * 1024
MAX_PUBLICATIONS = 20  # cloud_cycle.py candidate examination cap, not send quota.
SCHEDULE_WARN_MINUTES = 75  # same thresholds as tools/ops_health.py
SCHEDULE_ERROR_MINUTES = 180
FIELDS = (
    "telegram_pending", "editorial_current", "editorial_batch_total",
    "editorial_stale_review", "editorial_deadline_expired", "editorial_inserted",
    "editorial_duplicate", "editorial_expired", "curated_pending",
    "web_sources_configured", "web_sources_failed",
    "candidates_before_public_checks", "public_policy_excluded",
    "message_length_excluded", "eligibility_excluded", "candidate_limit_excluded",
    "eligible", "sent", "eligible_without_confirmed_send",
)
STATUSES = ("success", "failed", "cancelled", "in_progress", "unknown")
EVENTS = ("schedule", "push", "workflow_dispatch")
CLASSES = (
    "preview", "no_pending_candidates_observed", "all_candidates_excluded",
    "eligible_no_confirmed_send", "sent_with_unconfirmed_observations",
    "sent_all_eligible_observations", "successful_missing_summary",
    "non_success_with_summary", "non_success_missing_summary",
)


def _require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def _keys(value, keys):
    return isinstance(value, dict) and set(value) == set(keys)


def _timestamp(value):
    _require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})",
        value,
    ), "timestamps require an explicit offset")
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except (ValueError, OverflowError):
        raise ValueError("invalid timestamp") from None


def _minutes(delta):
    return int(delta.total_seconds() // 60)


def _validate_summary(summary):
    _require(_keys(summary, (*FIELDS, "event", "outcome")), "summary fields differ from production schema")
    _require(summary["event"] == "production_cycle_summary", "not a production cycle summary")
    _require(all(type(summary[k]) is int and 0 <= summary[k] <= 10**9 for k in FIELDS),
             "summary counts must be bounded nonnegative integers")
    s = summary
    _require(s["editorial_batch_total"] == (
        s["editorial_current"] + s["editorial_stale_review"] + s["editorial_deadline_expired"]
    ), "editorial batch disposition mismatch")
    _require(s["editorial_current"] == (
        s["editorial_inserted"] + s["editorial_duplicate"] + s["editorial_expired"]
    ), "editorial ingestion disposition mismatch")
    _require(s["web_sources_failed"] <= s["web_sources_configured"], "source failure count mismatch")
    _require(s["eligibility_excluded"] == s["public_policy_excluded"] + s["message_length_excluded"]
             and s["candidates_before_public_checks"] == s["eligibility_excluded"] + s["eligible"],
             "candidate eligibility mismatch")
    _require(s["sent"] <= min(1, s["eligible"]) and
             s["eligible_without_confirmed_send"] == s["eligible"] - s["sent"],
             "send count mismatch")
    if s["outcome"] == "preview":
        _require(s["sent"] == 0 and s["candidate_limit_excluded"] == 0, "preview count mismatch")
    else:
        _require(s["candidate_limit_excluded"] == max(0, s["eligible"] - MAX_PUBLICATIONS),
                 "candidate limit mismatch")
        expected = "sent" if s["sent"] else "no_eligible" if not s["eligible"] else "deferred_or_resolved"
        _require(s["outcome"] == expected, "cycle outcome mismatch")


def _classification(status, summary):
    if status != "success":
        return "non_success_with_summary" if summary is not None else "non_success_missing_summary"
    if summary is None:
        return "successful_missing_summary"
    if summary["outcome"] == "preview":
        return "preview"
    if not summary["eligible"]:
        return ("all_candidates_excluded" if summary["candidates_before_public_checks"]
                else "no_pending_candidates_observed")
    if not summary["sent"]:
        return "eligible_no_confirmed_send"
    if summary["eligible_without_confirmed_send"]:
        return "sent_with_unconfirmed_observations"
    return "sent_all_eligible_observations"


def _schedule_status(age, prefix):
    if age is None:
        return "no_" + prefix + "_observed"
    if age >= SCHEDULE_ERROR_MINUTES:
        return "observed_" + prefix + "_stale"
    if age >= SCHEDULE_WARN_MINUTES:
        return "observed_" + prefix + "_delayed"
    return "recent_" + prefix + "_observation"


def reconcile(document):
    _require(_keys(document, ("observed_utc", "runs")), "invalid report input fields")
    observed = _timestamp(document["observed_utc"])
    runs = document["runs"]
    _require(isinstance(runs, list) and len(runs) <= MAX_RUNS, "invalid observation list size")
    seen = set()
    eligible_totals = Counter({k: 0 for k in FIELDS})
    classifications = Counter({k: 0 for k in CLASSES})
    run_statuses = Counter({k: 0 for k in STATUSES})
    scheduled = []
    observed_non_success_sends = non_success_summaries = 0
    successful_summaries = preview_summaries = missing_summaries = 0
    for run in runs:
        _require(_keys(run, ("run_id", "event", "created_utc", "status", "summary")), "invalid run fields")
        run_id = run["run_id"]
        _require(isinstance(run_id, str) and re.fullmatch(r"[1-9][0-9]{0,24}", run_id),
                 "run id must be a positive decimal string")
        _require(run_id not in seen, "duplicate run id")
        seen.add(run_id)
        event, status, summary = run["event"], run["status"], run["summary"]
        _require(event in EVENTS and status in STATUSES, "invalid event or run status")
        created = _timestamp(run["created_utc"])
        _require(created <= observed, "run timestamp after observation")
        run_statuses[status] += 1
        if event == "schedule":
            scheduled.append((created, status))
        if summary is not None:
            _validate_summary(summary)
            _require(status != "success" or not summary["web_sources_failed"],
                     "successful run reports source failure")
        kind = _classification(status, summary)
        classifications[kind] += 1
        if summary is None:
            missing_summaries += 1
        elif status != "success":
            observed_non_success_sends += summary["sent"]
            non_success_summaries += 1
        elif kind == "preview":
            preview_summaries += 1
        else:
            successful_summaries += 1
            eligible_totals.update({k: summary[k] for k in FIELDS})

    scheduled.sort()
    triggers = [created for created, _ in scheduled]
    successes = [created for created, status in scheduled if status == "success"]
    trigger_age = _minutes(observed - triggers[-1]) if triggers else None
    success_age = _minutes(observed - successes[-1]) if successes else None
    gaps = [_minutes(right - left) for left, right in zip(triggers, triggers[1:])]

    return {
        "observed_utc": observed.isoformat(),
        "run_observations": len(runs),
        "run_status_counts": dict(run_statuses),
        "schedule": {
            "scheduled_run_observations": len(triggers),
            "successful_scheduled_run_observations": len(successes),
            "latest_observed_scheduled_trigger_utc": triggers[-1].isoformat() if triggers else None,
            "latest_observed_successful_scheduled_trigger_utc": successes[-1].isoformat() if successes else None,
            "latest_observed_trigger_age_minutes": trigger_age,
            "latest_observed_successful_trigger_age_minutes": success_age,
            "trigger_recency": _schedule_status(trigger_age, "schedule"),
            "success_recency": _schedule_status(success_age, "successful_schedule"),
            "largest_observed_trigger_gap_minutes": max(gaps, default=None),
            "observed_gaps_at_least_75_minutes": sum(gap >= SCHEDULE_WARN_MINUTES for gap in gaps),
        },
        "cycle_class_counts": dict(classifications),
        "successful_sending_mode_summaries": successful_summaries,
        "successful_preview_summaries": preview_summaries,
        "missing_summary_observations": missing_summaries,
        "successful_sending_mode_counter_observation_totals": (
            dict(eligible_totals) if successful_summaries else None
        ),
        "non_success_summaries": non_success_summaries,
        "non_success_summary_reported_send_total": (
            observed_non_success_sends if non_success_summaries else None
        ),
        # No run list (even perfectly spaced) supplies the publication journal or queue.
        "history_complete": False,
        "publication_cadence_proven": False,
        "live_queue_size": None,
        "retry_authorized": False,
    }


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("input", help="local JSON file with manually reviewed, normalized run observations")
    args = parser.parse_args()
    try:
        with open(args.input, "rb") as source:
            raw = source.read(MAX_BYTES + 1)
        _require(len(raw) <= MAX_BYTES, "input exceeds byte limit")
        document = json.loads(raw, object_pairs_hook=_unique_pairs)
        print(json.dumps(reconcile(document), indent=2, allow_nan=False))
    except (ValueError, TypeError, OSError, RecursionError):
        # Never echo untrusted input or filenames into operational output.
        print("Invalid observation input; review schema, timestamps, and count arithmetic.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
