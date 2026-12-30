"""Offline count-only KPI rows for local review and BI import."""

import argparse
import csv
from datetime import date
import json
from pathlib import Path
import sys

from tools.source_coverage import SOURCES, STATUSES
from tools.source_weekly import summarize, unique_pairs

MAX_BYTES = 1_048_576
SCOPES = ("all_recorded_destinations", "selected_destination")
PUBLICATION_COUNTS = (
    "confirmed_sent_on_day", "confirmed_sent_snapshot", "confirmed_sent_unknown_day",
    "unresolved_started_on_day", "unresolved_snapshot", "unresolved_unknown_day",
    "global_unresolved_snapshot", "global_legacy_published_without_journal",
    "global_unpublished_without_journal_snapshot", "global_jobs_snapshot",
)
COLUMNS = ("group", "source", "day", "metric", "numerator", "denominator", "value", "unit")


def _day(value):
    """Return canonical calendar date or reject the supplied value."""
    if type(value) is not str:
        raise ValueError("Expected date text.")
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Expected canonical date.")
    return parsed


def _validate_publication(record):
    """Validate shape and basic count invariants; not proof of snapshot provenance."""
    if not isinstance(record, dict) or set(record) != {
        "report_day", "timezone", "journal_scope", *PUBLICATION_COUNTS
    }:
        raise ValueError("Expected unmodified count-only publication report.")
    _day(record["report_day"])
    if record["timezone"] != "Asia/Tehran" or record["journal_scope"] not in SCOPES:
        raise ValueError("Unexpected report scope or timezone.")
    if any(type(record[k]) is not int or record[k] < 0 for k in PUBLICATION_COUNTS):
        raise ValueError("Expected nonnegative report counts.")
    for day, unknown, total in (
        ("confirmed_sent_on_day", "confirmed_sent_unknown_day", "confirmed_sent_snapshot"),
        ("unresolved_started_on_day", "unresolved_unknown_day", "unresolved_snapshot"),
    ):
        if record[day] + record[unknown] > record[total]:
            raise ValueError("Inconsistent report counts.")
    if record["unresolved_snapshot"] > record["global_unresolved_snapshot"]:
        raise ValueError("Inconsistent global unresolved count.")
    retained_without_confirmed_journal = sum(
        record[k] for k in (
            "global_unresolved_snapshot", "global_legacy_published_without_journal",
            "global_unpublished_without_journal_snapshot",
        )
    )
    global_confirmed = record["global_jobs_snapshot"] - retained_without_confirmed_journal
    if global_confirmed < record["confirmed_sent_snapshot"]:
        raise ValueError("Inconsistent retained job partition.")
    if record["journal_scope"] == "all_recorded_destinations" and (
        global_confirmed != record["confirmed_sent_snapshot"]
        or record["unresolved_snapshot"] != record["global_unresolved_snapshot"]
    ):
        raise ValueError("Inconsistent global journal partition.")


def build_report(records, start, publication=None):
    """Return a versioned, allowlisted aggregate; no cross-population rates."""
    week = summarize(records, start)
    if publication is not None:
        _validate_publication(publication)
    rows = []

    def add(group, metric, numerator, denominator=None, *, source=None, day=None, rate=False):
        if rate:
            value = (
                round(100 * numerator / denominator, 2)
                if numerator is not None and denominator else None
            )
        else:
            value = numerator
        rows.append(dict(zip(COLUMNS, (
            group, source, day, metric, numerator, denominator, value,
            "percent" if rate else "count",
        ), strict=True)))

    def count(metric, value):
        add("source_week", metric, value)

    def percent(metric, value, total):
        add("source_week", metric, value, total, rate=True)

    run_count = week["run_count"]
    reviewed = week["reviewed"]
    verified = week["verified_observations"]
    attempted_slots = run_count * len(SOURCES)
    # These are labels on private review records; not automatically probed reachability.
    status_counts = {
        status: sum(row["statuses"][status] for row in week["sources"].values())
        for status in STATUSES
    }
    source_reasons = ("duplicate", "date_unknown", "no_apply")
    reject_counts = {
        reason: sum(row["rejected"][reason] for row in week["sources"].values())
        for reason in source_reasons
    }

    count("review_runs_recorded", run_count)
    count("source_slots_recorded", attempted_slots)
    percent("observed_calendar_days_percent", week["observed_days"], 7)
    count("reviewed_candidate_observations", reviewed)
    count("verified_candidate_observations", verified)
    percent("verified_percent_of_reviewed", verified, reviewed)
    for status in STATUSES:
        count("status_" + status, status_counts[status] if run_count else None)
    percent(
        "direct_review_outcome_percent_of_recorded_slots",
        (status_counts["no_verified"] + status_counts["verified"]) if run_count else None,
        attempted_slots if run_count else None,
    )
    for reason in source_reasons:
        n = reject_counts[reason] if run_count else None
        count("rejected_" + reason + "_observations", n)
        percent("rejected_" + reason + "_percent_of_reviewed", n, reviewed)
    # Observations are not unique jobs; these are deliberately unknown.
    count("unique_verified_vacancies", None)
    percent("missing_field_job_percent", None, None)
    percent("true_duplicate_vacancy_percent", None, None)

    for day, daily in week["daily"].items():
        add("source_day", "review_runs_recorded", daily["runs"], day=day)
        add("source_day", "reviewed_candidate_observations", daily["reviewed"], day=day)
        add("source_day", "verified_candidate_observations", daily["verified_observations"], day=day)
        add("source_day", "verified_percent_of_reviewed",
            daily["verified_observations"], daily["reviewed"], day=day, rate=True)

    for source in SOURCES:
        record = week["sources"][source]
        checked = record["reviewed"] if run_count else None
        passed = record["verified_observations"] if run_count else None
        add("sources", "reviewed_candidate_observations", checked, source=source)
        add("sources", "verified_candidate_observations", passed, source=source)
        add("sources", "verified_percent_of_reviewed", passed, checked, source=source, rate=True)
        add("sources", "share_of_reviewed_observations", checked, reviewed, source=source, rate=True)
        add("sources", "share_of_verified_observations", passed, verified, source=source, rate=True)
        for status in STATUSES:
            add("sources", "status_" + status, record["statuses"][status] if run_count else None,
                source=source)
        for reason in source_reasons:
            n = record["rejected"][reason] if run_count else None
            add("sources", "rejected_" + reason + "_observations", n, source=source)
            add("sources", "rejected_" + reason + "_percent_of_reviewed", n, checked,
                source=source, rate=True)

    # Count-only journal series deliberately independent of UTC reviewed observations.
    publication_meta = None
    if publication is not None:
        publication_meta = {
            "day_tehran": publication["report_day"],
            "scope": publication["journal_scope"],
        }
    for metric in PUBLICATION_COUNTS:
        add("publication_day", metric, publication[metric] if publication is not None else None,
            day=publication_meta["day_tehran"] if publication_meta is not None else None)
    return {
        "schema_version": 1,
        "source_window": {key: week[key] for key in (
            "start_utc", "end_utc", "observed_days", "run_count",
            "all_days_observed", "end_is_current_utc_day",
        )},
        "publication_day": publication_meta,
        "rows": rows,
    }


def _read(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized history.")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--start", required=True, help="First UTC day, YYYY-MM-DD")
    parser.add_argument("--reviews", type=Path, required=True, help="Private JSON source review history")
    parser.add_argument("--publication", type=Path, help="Optional private count-only publication report")
    # JSON retains calendar and scope metadata; CSV contains only tidy rows.
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    args = parser.parse_args(argv)
    try:
        publication = _read(args.publication) if args.publication else None
        if args.publication and publication is None:
            raise ValueError("Publication input cannot be null.")
        report = build_report(_read(args.reviews), _day(args.start), publication)
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        parser.exit(1, "Invalid private reports or reporting window.\n")
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        writer = csv.DictWriter(sys.stdout, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(report["rows"])


if __name__ == "__main__":
    main()
