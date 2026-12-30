"""Count publication journal states from a private, standalone SQLite snapshot."""

import argparse
from contextlib import closing
from datetime import UTC, date, datetime
import json
import os
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tools.database_backup import SNAPSHOT, digest, inspect, read_only, standalone, verify_backup


TIMEZONE = "Asia/Tehran"


def _local_day(value, zone):
    # CURRENT_TIMESTAMP in the journal produces a UTC SQLite timestamp
    # without an offset. Also accept an explicit ISO-8601 offset.
    if not isinstance(value, str) or len(value) < 19:
        return None
    try:
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        return timestamp.astimezone(zone).date()
    except (ValueError, OverflowError):
        return None


def publication_report(path, day, destination_id=None):
    """Return counts only for a sealed local file, not live queue eligibility."""
    if type(day) is not date:
        raise ValueError("A report calendar day is required.")
    if destination_id is not None and (
        not isinstance(destination_id, str)
        or not destination_id
        or str(int(destination_id)) != destination_id
    ):
        raise ValueError("Invalid destination selector.")
    zone = ZoneInfo(TIMEZONE)
    path = Path(path).resolve(strict=True)
    standalone(path)
    checksum = digest(path)
    # Verify required schema, SQLite integrity and journal consistency. This also
    # distinguishes older published flags without journal provenance.
    totals = inspect(path)

    scoped_sent = scoped_uncertain = sent_today = uncertain_started_today = 0
    undated_sent = undated_uncertain = 0
    with closing(read_only(path)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        query = "SELECT status, started_at, completed_at FROM publication_attempts"
        params = ()
        if destination_id is not None:
            query += " WHERE destination_id = ?"
            params = (destination_id,)
        for status, started_at, completed_at in db.execute(query, params):
            if status == "sent":
                scoped_sent += 1
                local_day = _local_day(completed_at, zone)
                if local_day is None:
                    undated_sent += 1
                elif local_day == day:
                    sent_today += 1
            elif status == "sending":
                scoped_uncertain += 1
                local_day = _local_day(started_at, zone)
                if local_day is None:
                    undated_uncertain += 1
                elif local_day == day:
                    uncertain_started_today += 1
            else:
                raise ValueError("Unexpected journal status.")
        db.rollback()

    # Reject changed snapshots rather than combine counts from different states.
    standalone(path)
    if digest(path) != checksum:
        raise ValueError("Snapshot changed during report.")
    return {
        "report_day": day.isoformat(),
        "timezone": TIMEZONE,
        "journal_scope": "selected_destination" if destination_id is not None else "all_recorded_destinations",
        "confirmed_sent_on_day": sent_today,
        "confirmed_sent_snapshot": scoped_sent,
        "confirmed_sent_unknown_day": undated_sent,
        "unresolved_started_on_day": uncertain_started_today,
        "unresolved_snapshot": scoped_uncertain,
        "unresolved_unknown_day": undated_uncertain,
        # A claim at ANY destination can block the existing production publisher.
        "global_unresolved_snapshot": totals["uncertain_attempts"],
        # Older flags without a journal cannot be assigned a destination or day.
        "global_legacy_published_without_journal": totals["published_without_journal"],
        "global_unpublished_without_journal_snapshot": (
            totals["jobs"] - totals["published"] - totals["uncertain_attempts"]
        ),
        "global_jobs_snapshot": totals["jobs"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source", type=Path, help="Private standalone SQLite file")
    source.add_argument("--bundle", type=Path, help="Private verified F05 backup bundle")
    parser.add_argument("--day", required=True, help="Tehran calendar date (YYYY-MM-DD)")
    parser.add_argument("--production-only", action="store_true",
                        help="Scope journal counts using TELEGRAM_PRODUCTION_CHAT_ID")
    args = parser.parse_args()
    try:
        day = date.fromisoformat(args.day)
        if day.isoformat() != args.day:
            raise ValueError("Use the ISO calendar date.")
        destination = None
        if args.production_only:
            # No ID in process arguments or output. Fail closed if misconfigured.
            raw_destination = os.environ.get("TELEGRAM_PRODUCTION_CHAT_ID", "").strip()
            destination = str(int(raw_destination))
            if int(destination) >= 0:
                raise ValueError("Invalid production destination.")
        backup_metadata = verify_backup(args.bundle) if args.bundle else None
        path = args.bundle / SNAPSHOT if args.bundle else args.source
        result = publication_report(path, day, destination)
        if backup_metadata is not None and digest(path) != backup_metadata["sha256"]:
            raise ValueError("Backup snapshot changed.")
    except (OSError, sqlite3.Error, ValueError, TypeError, ZoneInfoNotFoundError, OverflowError):
        parser.exit(1, "Publication report failed. Check private snapshot, day, timezone data and destination configuration.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
