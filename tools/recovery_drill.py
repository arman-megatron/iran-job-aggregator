"""Create, restore and reconcile an isolated, sealed SQLite export offline."""
import argparse
from contextlib import closing
from itertools import zip_longest
import json
from pathlib import Path
import sqlite3
from time import monotonic

from tools.database_backup import (create_backup, digest, inspect, read_only,
                                   restore_backup, standalone)

# Exact rows are compared rather than counts alone. Other tables are outside
# the project's recovery-data contract; schema objects are compared globally.
TABLES = ("jobs", "publication_attempts")


def compare_export(source, restored):
    source, restored = Path(source).resolve(strict=True), Path(restored).resolve(strict=True)
    if source == restored or source.samefile(restored):
        raise ValueError("Independent restore required.")
    for path in (source, restored):
        standalone(path)
    before = tuple(digest(path) for path in (source, restored))
    counts = inspect(source)
    if counts != inspect(restored):
        raise ValueError("Recovery count mismatch.")
    with closing(read_only(source)) as left, closing(read_only(restored)) as right:
        for db in (left, right):
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
        schema = "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
        if left.execute(schema).fetchall() != right.execute(schema).fetchall():
            raise ValueError("Recovery schema mismatch.")
        missing = object()
        for table in TABLES:
            query = f"SELECT * FROM {table} ORDER BY 1"
            if any(a != b for a, b in zip_longest(left.execute(query), right.execute(query),
                                                  fillvalue=missing)):
                raise ValueError("Recovery row mismatch.")
    for path in (source, restored):
        standalone(path)
    if before != tuple(digest(path) for path in (source, restored)):
        raise ValueError("Export or restore changed.")
    return counts


def drill(source, bundle, destination):
    source = Path(source).resolve(strict=True)
    standalone(source)
    original = digest(source)
    started = monotonic()
    metadata = create_backup(source, bundle)
    backup_seconds = monotonic() - started
    started = monotonic()
    restore_backup(bundle, destination)
    restore_seconds = monotonic() - started
    counts = compare_export(source, destination)
    standalone(source)
    if digest(source) != original or counts != metadata["counts"]:
        raise ValueError("Export changed during drill.")
    return {"status": "verified_local_drill", "counts": counts,
            "schema_equal": True, "jobs_and_journal_rows_equal": True,
            "backup_seconds": round(backup_seconds, 3),
            "restore_seconds": round(restore_seconds, 3),
            "snapshot_freshness_verified": False, "production_recovery_verified": False,
            "release_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--export", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = drill(args.export, args.bundle, args.destination)
    except (OSError, sqlite3.Error, ValueError, TypeError):
        parser.exit(1, "Recovery drill failed; retain private files and investigate.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
