"""Aggregate completed private source reviews for a seven-day UTC window."""

import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re

from tools.source_coverage import SOURCES, REASONS, STATUSES, review_summary

MAX_RUNS = 100
WEEK_DAYS = 7


def unique_pairs(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key.")
    return result


def blank_counts():
    return {"reviewed": 0, "verified_observations": 0,
            "statuses": dict.fromkeys(STATUSES, 0),
            "rejected": dict.fromkeys(sorted(REASONS), 0)}


def summarize(records, start):
    """Count observations, not unique jobs or confirmed publications."""
    if type(start) is not date or not isinstance(records, list) or len(records) > MAX_RUNS:
        raise ValueError("Invalid reporting window or run count.")
    end = start + timedelta(days=WEEK_DAYS - 1)
    if end > datetime.now(timezone.utc).date():
        raise ValueError("Report only on elapsed or current UTC dates.")
    days = {(start + timedelta(days=i)).isoformat(): {
        "runs": 0, "reviewed": 0, "verified_observations": 0
    } for i in range(WEEK_DAYS)}
    sources = {key: blank_counts() for key in SOURCES}
    seen = set()
    for entry in records:
        if not isinstance(entry, dict) or set(entry) != {"run_id", "review"}:
            raise ValueError("Expected one review and an opaque run ID.")
        run_id = entry["run_id"]
        if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", run_id):
            raise ValueError("Invalid run ID.")
        if run_id in seen:
            raise ValueError("Repeated run ID.")
        seen.add(run_id)
        result = review_summary(entry["review"])
        day = result["utc_date"]
        if day not in days:
            raise ValueError("Review falls outside the selected week.")
        daily = days[day]
        daily["runs"] += 1
        daily["reviewed"] += result["reviewed"]
        daily["verified_observations"] += result["verified"]
        for source, row in result["sources"].items():
            total = sources[source]
            total["reviewed"] += row["reviewed"]
            total["verified_observations"] += row["verified"]
            total["statuses"][row["status"]] += 1
            for reason, count in row["rejected"].items():
                total["rejected"][reason] += count
    for total in sources.values():
        reviewed = total["reviewed"]
        total["verification_percent_of_reviewed"] = (
            round(100 * total["verified_observations"] / reviewed, 2) if reviewed else None)
    observed = [day for day, counts in days.items() if counts["runs"]]
    missing = [day for day in days if day not in observed]
    reviewed = sum(day["reviewed"] for day in days.values())
    verified = sum(day["verified_observations"] for day in days.values())
    # A missing record is not an observed zero-candidate review.
    for day in missing:
        days[day]["reviewed"] = None
        days[day]["verified_observations"] = None
    return {"start_utc": start.isoformat(), "end_utc": end.isoformat(),
            "end_is_current_utc_day": end == datetime.now(timezone.utc).date(),
            "run_count": len(records), "observed_days": len(observed),
            "missing_days": missing,
            "all_days_observed": len(observed) == WEEK_DAYS,
            "reviewed": reviewed if observed else None,
            "verified_observations": verified if observed else None,
            "daily": days, "sources": sources,
            "unique_vacancies": None, "published": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--start", required=True, help="First UTC day, YYYY-MM-DD")
    parser.add_argument("--input", type=Path, required=True, help="Private JSON list of source reviews")
    args = parser.parse_args()
    try:
        start = date.fromisoformat(args.start)
        if start.isoformat() != args.start:
            raise ValueError("Expected canonical date.")
        with args.input.open("rb") as stream:
            raw = stream.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("Oversized history.")
        records = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs)
        result = summarize(records, start)
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        parser.exit(1, "Invalid source review history or reporting window.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
