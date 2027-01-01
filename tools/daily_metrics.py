"""Count-only UTC journal observations and bounded source-review performance."""
from collections import Counter
from datetime import UTC, datetime, timedelta

from tools.source_attempt_audit import audit_attempts
from tools.source_coverage import SOURCES, MAX_PER_REVIEW


def journal_window(db, today, destination):
    """Use one aggregate SELECT. Include today as an explicitly partial day."""
    start = today - timedelta(days=7)
    days = {(start + timedelta(days=i)).isoformat(): {
        "closed_utc_day": i < 7, "retained_claims": 0, "confirmed": 0,
        "distinct_receipts": 0, "unresolved": 0, "invalid": 0,
    } for i in range(8)}
    rows = db.execute("""
        SELECT date(started_at), COUNT(*),
               SUM(CASE WHEN status='sent' AND typeof(message_id)='integer'
                         AND message_id>0 AND julianday(completed_at)>=julianday(started_at)
                        THEN 1 ELSE 0 END),
               COUNT(DISTINCT CASE WHEN status='sent' AND typeof(message_id)='integer'
                         AND message_id>0 AND julianday(completed_at)>=julianday(started_at)
                        THEN message_id END),
               SUM(CASE WHEN status='sending' AND message_id IS NULL
                         AND completed_at IS NULL THEN 1 ELSE 0 END)
        FROM publication_attempts
        WHERE destination_id=? AND (date(started_at)>=? OR date(started_at) IS NULL)
        GROUP BY date(started_at)
    """, (destination, start.isoformat())).fetchall()
    unassigned = 0
    for day, n, confirmed, distinct, unresolved in rows:
        if day not in days:
            unassigned += n
            continue
        days[day].update(retained_claims=n, confirmed=confirmed,
                         distinct_receipts=distinct, unresolved=unresolved,
                         invalid=n-confirmed-unresolved)
    return dict(days=days, unassigned=unassigned, complete_attempt_history=False)


def source_day(entries, day):
    """One UTC day of manual reviews, with opaque integer run IDs."""
    if day > datetime.now(UTC).date():
        raise ValueError("Future day")
    if not isinstance(entries, list) or len(entries) > 24:
        raise ValueError("Invalid review set")
    totals = {key: Counter() for key in SOURCES}
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"id", "review", "attempts", "selected"}:
            raise ValueError("Invalid review fields")
        key = entry["id"]
        if type(key) is not int or key <= 0 or key in seen:
            raise ValueError("Expected distinct positive review IDs")
        seen.add(key)
        result = audit_attempts(entry["review"], entry["attempts"])
        selected = entry["selected"]
        if (result["utc_date"] != day.isoformat() or not isinstance(selected, dict)
                or set(selected) - set(SOURCES)
                or any(type(v) is not int or v < 0 for v in selected.values())
                or sum(selected.values()) > 3):
            raise ValueError("Invalid review selection")
        for name, row in result["sources"].items():
            count = selected.get(name, 0)
            if count > row["verified"]:
                raise ValueError("Selection exceeds verified observations")
            bucket = totals[name]
            bucket.update(attempts=row["attempted"], readable=row["reviewed"],
                          accepted=row["verified"], selections=count)
            bucket["status_" + row["status"]] += 1
            for reason, value in row["rejected"].items():
                bucket["rejected_" + reason] += value
    for bucket in totals.values():
        n = bucket["attempts"]
        bucket["accepted_per_attempt"] = bucket["accepted"] / n if n else None
    return dict(utc_date=day.isoformat(), reviews=len(seen),
                direct_capacity=len(seen)*MAX_PER_REVIEW, selection_capacity=len(seen)*3,
                sources=totals if seen else None, unique_new_vacancies=None,
                publication_authorized=False)


if __name__ == "__main__":
    import argparse
    import json
    from datetime import date
    from tools.stability_report import read_json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviews", required=True)
    parser.add_argument("--day", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(source_day(read_json(args.reviews), args.day), indent=2))
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        parser.exit(2, "Invalid private daily observations.\n")
