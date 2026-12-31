"""Offline seven-day MVP target check from private, reconciled observations."""
import argparse
from datetime import UTC, date, datetime
import json
from pathlib import Path

from tools.source_weekly import summarize, unique_pairs
from tools.cycle_reconciliation import reconcile

FIELDS = ("new_verified_vacancies", "delivery_attempts", "confirmed_deliveries",
          "duplicate_publications")


def read_json(path, max_bytes=1_048_576):
    with Path(path).open("rb") as stream:
        raw = stream.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError("Input too large.")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs)


def assess(start, reviews, daily_evidence, cycles=None):
    """Check reported targets without authenticating evidence or permitting release.

    A daily value must be null if the respective population was not completely
    reconciled. All dates and attempt cohorts use UTC. Counts of new vacancies
    must be deduplicated across sources and days by the reviewer.
    """
    week = summarize(reviews, start)
    if date.fromisoformat(week["end_utc"]) >= datetime.now(UTC).date():
        raise ValueError("Use seven completed UTC days.")
    if not isinstance(daily_evidence, list) or len(daily_evidence) > 7:
        raise ValueError("Expected up to seven daily evidence rows.")
    by_day = {}
    for row in daily_evidence:
        if not isinstance(row, dict) or set(row) != {"utc_date", *FIELDS}:
            raise ValueError("Invalid daily evidence fields.")
        day = row["utc_date"]
        if day not in week["daily"] or day in by_day:
            raise ValueError("Unexpected or duplicate date.")
        for field in FIELDS:
            n = row[field]
            if n is not None and (type(n) is not int or not 0 <= n <= 10**6):
                raise ValueError("Invalid count.")
        v, a, c, d = (row[k] for k in FIELDS)
        observed = week["daily"][day]["verified_observations"]
        if v is not None and (observed is None or v > observed):
            raise ValueError("Unique count exceeds observed verified candidates.")
        # Attempt and confirmation cohorts must be reported together, with
        # each send attributed to the day its original attempt started.
        if (a is None) != (c is None) or (a is not None and c > a):
            raise ValueError("Invalid delivery cohort.")
        if d is not None and (c is None or d > c):
            raise ValueError("Invalid duplicate count.")
        by_day[day] = row

    daily = []
    for day, source in week["daily"].items():
        evidence = by_day.get(day, dict.fromkeys(FIELDS))
        daily.append({"utc_date": day, **source,
                      **{k: evidence[k] for k in FIELDS}})

    def total(key):
        values = [row[key] for row in daily]
        return sum(values) if all(v is not None for v in values) else None

    count, attempts, confirms, duplicates = (total(k) for k in FIELDS)
    average = count / 7 if count is not None else None
    success_pct = 100 * confirms / attempts if attempts else None

    def check(value, passes):
        return "unknown" if value is None else "met" if passes(value) else "not_met"

    targets = {
        "mean_new_verified_at_least_20_per_day": check(average, lambda v: v >= 20),
        "delivery_success_at_least_95_percent": check(success_pct, lambda v: v >= 95),
        "zero_duplicate_publications": check(duplicates, lambda v: v == 0),
    }
    totals = {k: total(k) for k in FIELDS}
    # Cycle observations have independent time/scope and are never substituted
    # for delivery-attempt data. In particular eligible != attempted.
    cycle_report = reconcile(cycles) if cycles is not None else None
    return {"schema_version": 1, "start_utc": week["start_utc"],
            "end_utc": week["end_utc"], "observed_days": week["observed_days"],
            "source_observation_totals": {"reviewed": week["reviewed"],
                                          "verified": week["verified_observations"]},
            "source_breakdown": week["sources"],
            "daily": daily, "reconciled_reported_totals": totals,
            "mean_new_verified_per_day": average,
            "delivery_success_percent": success_pct,
            "reported_targets": targets,
            "all_count_targets_reported_met": all(v == "met" for v in targets.values()),
            "cycle_diagnostics": cycle_report,
            "production_ready_verified": False, "release_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--start", required=True)
    parser.add_argument("--reviews", required=True)
    parser.add_argument("--daily-evidence", required=True)
    parser.add_argument("--cycles", help="Optional independent normalized cycle observations")
    args = parser.parse_args()
    try:
        start = date.fromisoformat(args.start)
        if start.isoformat() != args.start:
            raise ValueError("Canonical date required.")
        result = assess(start, read_json(args.reviews), read_json(args.daily_evidence),
                        read_json(args.cycles, 262144) if args.cycles else None)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        parser.exit(1, "Invalid private readiness evidence.\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
