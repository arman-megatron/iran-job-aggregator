"""Reconcile a sealed local export, verified bundle and isolated restored file.

This never attests to cloud freshness or authorizes production changes.
"""

import argparse
from contextlib import closing
from datetime import UTC, datetime
from itertools import zip_longest
import json
from pathlib import Path
import sqlite3
from time import monotonic

from tools.database_backup import (
    SNAPSHOT, digest, private_create, standalone, verify_backup,
)

_TABLE_KEYS = {"jobs": "id", "publication_attempts": "job_id"}


def _sealed(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("A sealed regular SQLite file is required.")
    standalone(path)
    return path.resolve(strict=True)


def _open_sealed(path):
    # The operator must supply static, fully checkpointed files. The immutable
    # URI avoids recovery writes/sidecars; never use it for an active database.
    return sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)


def _schema(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed.")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("Foreign key check failed.")
    objects = db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master "
                         "ORDER BY type, name, tbl_name").fetchall()
    if {row[1] for row in objects if row[0] == "table"} != set(_TABLE_KEYS):
        raise ValueError("Unrecognized table layout; manual schema review required.")
    for table, key in _TABLE_KEYS.items():
        primary_keys = [row[1] for row in db.execute(f"PRAGMA table_info({table})") if row[5]]
        if primary_keys != [key]:
            raise ValueError("Stable primary key required for reconciliation.")
    return objects


def _compare_rows(left, right, table, key):
    # Fixed allowlist identifiers; stream and compare exact stored values and
    # SQLite value types. Neither records nor disagreements leave this function.
    query = f"SELECT * FROM {table} ORDER BY {key}"
    a, b = left.execute(query), right.execute(query)
    missing = object()
    count = 0
    for one, two in zip_longest(a, b, fillvalue=missing):
        if one is missing or two is missing or one != two or any(
            type(x) is not type(y) for x, y in zip(one, two)
        ):
            raise ValueError("Source and restored data differ.")
        count += 1
    return count


def reconcile(source, bundle, restored):
    """Verify local byte integrity and full row equivalence without emitting IDs.

    Source must be an independent, sealed export. Local equality alone does
    not prove that the provided export was fresh or obtained from production.
    """
    started = monotonic()
    source, restored = _sealed(source), _sealed(restored)
    bundle = Path(bundle)
    snapshot = _sealed(bundle / SNAPSHOT)
    # Reject aliases (including hard links) and comparing the bundle to itself.
    if any(a.samefile(b) for a, b in ((source, restored), (source, snapshot),
                                     (restored, snapshot))):
        raise ValueError("Use three distinct files: export, snapshot, restored copy.")
    source_hash = digest(source)
    metadata = verify_backup(bundle)
    if digest(restored) != metadata["sha256"]:
        raise ValueError("Restored file does not match the verified snapshot.")
    with closing(_open_sealed(source)) as left, closing(_open_sealed(restored)) as right:
        if _schema(left) != _schema(right):
            raise ValueError("Source and restored schema differ.")
        rows = {table: _compare_rows(left, right, table, key)
                for table, key in _TABLE_KEYS.items()}
    counts = metadata["counts"]
    if rows["jobs"] != counts["jobs"] or rows["publication_attempts"] != (
        counts["sent_attempts"] + counts["uncertain_attempts"]
    ):
        raise ValueError("Row counts do not match the verified manifest.")
    if any(digest(path) != expected for path, expected in (
        (source, source_hash), (snapshot, metadata["sha256"]),
        (restored, metadata["sha256"]),
    )):
        raise ValueError("A file changed during reconciliation.")
    for path in (source, snapshot, restored):
        standalone(path)
    return {
        "format_version": 1,
        "checked_utc": datetime.now(UTC).isoformat(),
        "elapsed_seconds": round(monotonic() - started, 3),
        "local_reconciliation": "verified",
        "source_sha256": source_hash,
        "snapshot_sha256": metadata["sha256"],
        "identical_schema": True,
        "identical_table_rows": rows,
        "counts": counts,
        "source_freshness": "not_verified",
        "production_recovery": "not_verified",
        "production_change_authorized": False,
        "operator_checks_pending": ["source_identity_and_quiescence", "cloud_export_freshness",
                                    "independent_journal_and_destination_reconciliation",
                                    "approved_private_storage_and_retention"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--restored", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path,
                        help="New private JSON file outside the repository")
    args = parser.parse_args(argv)
    try:
        if args.receipt.suffix.lower() != ".json":
            raise ValueError("Choose a new JSON receipt filename.")
        # Do not overwrite any file; write receipt only after verification.
        result = reconcile(args.source, args.bundle, args.restored)
        with private_create(args.receipt) as out:
            out.write((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
        # Never leak rows, paths or internal exception text.
        parser.exit(1, "Local reconciliation failed; keep files private and unchanged.\n")
    print("Local reconciliation verified. Production checks remain pending.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
