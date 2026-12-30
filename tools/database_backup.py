"""Private, offline SQLite snapshot and isolated restore. No cloud or bot calls."""

import argparse
from contextlib import closing
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3

FORMAT_VERSION = 1
SNAPSHOT = "snapshot.sqlite3"
MANIFEST = "manifest.json"
REQUIRED = {
    "jobs": {"id", "source", "source_id", "title", "company", "city",
             "expires_at", "application_url", "origin_url", "is_published",
             "card_json", "application_fingerprint", "origin_fingerprint"},
    "publication_attempts": {"job_id", "destination_id", "status", "started_at",
                             "message_id", "completed_at"},
}


def read_only(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("An existing local SQLite file is required.")
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def private_create(path):
    # Exclusive creation prevents accidentally replacing any existing file.
    return os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb")


def digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def standalone(path):
    # Our snapshot is a single file, not a live database with unsealed sidecars.
    if any(os.path.lexists(str(path) + suffix) for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("Snapshot must be standalone.")


def inspect(path):
    """Read-only integrity and journal invariant checks; return counts only."""
    with closing(read_only(path)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed.")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("Foreign key check failed.")
        for table, columns in REQUIRED.items():
            kind = db.execute("SELECT type FROM sqlite_master WHERE name=?", (table,)).fetchone()
            if kind != ("table",):
                raise ValueError("Required table missing.")
            actual = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
            if not columns <= actual:
                raise ValueError("Required column missing.")
        invalid = db.execute("""
            SELECT COUNT(*) FROM publication_attempts AS a
            LEFT JOIN jobs AS j ON j.id = a.job_id
            WHERE j.id IS NULL OR j.is_published IS NULL
               OR a.status IS NULL OR a.status NOT IN ('sent', 'sending')
               OR (a.status = 'sent' AND (j.is_published <> 1
                    OR a.message_id IS NULL OR a.message_id <= 0
                    OR a.completed_at IS NULL))
               OR (a.status = 'sending' AND (j.is_published <> 0
                    OR a.message_id IS NOT NULL OR a.completed_at IS NOT NULL))
        """).fetchone()[0]
        if invalid or db.execute(
            "SELECT COUNT(*) FROM jobs WHERE is_published IS NULL OR is_published NOT IN (0, 1)"
        ).fetchone()[0]:
            raise ValueError("Publication journal inconsistent.")
        jobs, published = db.execute(
            "SELECT COUNT(*), COALESCE(SUM(is_published), 0) FROM jobs"
        ).fetchone()
        sent, sending = db.execute("""
            SELECT COALESCE(SUM(status = 'sent'), 0),
                   COALESCE(SUM(status = 'sending'), 0) FROM publication_attempts
        """).fetchone()
        return {"jobs": jobs, "published": published, "sent_attempts": sent,
                "uncertain_attempts": sending, "published_without_journal": published - sent}


def create_backup(source, bundle):
    """Use SQLite's online backup API, including committed WAL data."""
    bundle = Path(bundle)
    bundle.mkdir(mode=0o700)  # Parent must already exist and be private.
    snapshot = bundle / SNAPSHOT
    manifest = bundle / MANIFEST
    # A failed run leaves an incomplete private bundle. Never overwrite or
    # delete it automatically; verification requires a valid manifest.
    with closing(read_only(source)) as src:
        with private_create(snapshot):
            pass
        with closing(sqlite3.connect(snapshot)) as dst:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")
    standalone(snapshot)
    counts = inspect(snapshot)
    metadata = {"format_version": FORMAT_VERSION,
                "created_utc": datetime.now(UTC).isoformat(),
                "sha256": digest(snapshot), "counts": counts}
    # Manifest last: an incomplete bundle has no valid completion record.
    with private_create(manifest) as stream:
        stream.write((json.dumps(metadata, indent=2) + "\n").encode())
    return metadata


def verify_backup(bundle):
    bundle = Path(bundle)
    snapshot = bundle / SNAPSHOT
    manifest = bundle / MANIFEST
    if manifest.is_symlink() or snapshot.is_symlink():
        raise ValueError("Bundle files cannot be symlinks.")
    if manifest.stat().st_size > 8192:
        raise ValueError("Invalid manifest.")
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict) or metadata.get("format_version") != FORMAT_VERSION:
        raise ValueError("Unsupported backup format.")
    standalone(snapshot)
    if digest(snapshot) != metadata.get("sha256"):
        raise ValueError("Snapshot checksum mismatch.")
    if inspect(snapshot) != metadata.get("counts") or digest(snapshot) != metadata["sha256"]:
        raise ValueError("Snapshot verification failed.")
    standalone(snapshot)
    return metadata


def restore_backup(bundle, destination):
    """Restore a sealed snapshot into a new local file; never switch production."""
    metadata = verify_backup(bundle)
    destination = Path(destination)
    if destination.suffix.lower() not in (".db", ".sqlite", ".sqlite3"):
        raise ValueError("Choose a new SQLite filename.")
    standalone(destination)
    with private_create(destination) as out, open(Path(bundle) / SNAPSHOT, "rb") as source:
        shutil.copyfileobj(source, out)
    standalone(destination)
    if digest(destination) != metadata["sha256"] or inspect(destination) != metadata["counts"]:
        raise ValueError("Restored file failed verification. Do not use it.")
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("create")
    create.add_argument("--source", required=True, type=Path)
    create.add_argument("--bundle", required=True, type=Path)
    verify = sub.add_parser("verify")
    verify.add_argument("--bundle", required=True, type=Path)
    restore = sub.add_parser("restore")
    restore.add_argument("--bundle", required=True, type=Path)
    restore.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.action == "create":
            result = create_backup(args.source, args.bundle)
        elif args.action == "verify":
            result = verify_backup(args.bundle)
        else:
            result = restore_backup(args.bundle, args.destination)
    except (OSError, sqlite3.Error, ValueError, TypeError):
        # Do not expose paths, credentials, row contents or dependency errors.
        parser.exit(1, "Backup or restore failed verification; keep existing data unchanged.\n")
    print(json.dumps({"action": args.action, "status": "verified",
                      "counts": result["counts"]}))


if __name__ == "__main__":
    main()
