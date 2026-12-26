"""Verify persistence and replay across independent runners, without Telegram."""

import argparse
import re

from storage.connection import CLOUD_DB, database_connection
from storage.database import initialize_database, ingest_jobs, get_pending_jobs, mark_published


def record(run_id, source_prefix="cloud-smoke"):
    if not re.fullmatch(r"[0-9]{1,30}", run_id):
        raise ValueError("Expected a numeric workflow run ID.")
    return (
        f"{source_prefix}:{run_id}", "synthetic", "SYNTHETIC CLOUD STORAGE TEST",
        "Example Employer", "Tehran", "2099-12-31",
        f"https://example.com/cloud-smoke/{run_id}", None,
    )


def stored_status(job, db_path):
    with database_connection(db_path) as db:
        return db.execute(
            "SELECT id, is_published FROM jobs WHERE source = ? AND source_id = ?",
            job[:2],
        ).fetchone()


def seed(run_id, db_path=CLOUD_DB):
    job = record(run_id)
    initialize_database(db_path)
    stats = ingest_jobs([job], db_path)
    if stats not in ({"inserted": 1, "duplicate": 0, "expired": 0},
                     {"inserted": 0, "duplicate": 1, "expired": 0}):
        raise RuntimeError("Unexpected synthetic insertion result.")
    status = stored_status(job, db_path)
    if status is None:
        raise RuntimeError("Synthetic record was not persisted.")
    if not status[1]:
        pending = get_pending_jobs(db_path, job[0])
        if len(pending) != 1 or pending[0][0] != status[0]:
            raise RuntimeError("Synthetic record was not queued correctly.")
        # Simulate the published state solely for this isolated synthetic row.
        # No Telegram message is sent.
        mark_published(status[0], db_path)
    if get_pending_jobs(db_path, job[0]):
        raise RuntimeError("Synthetic state update failed.")
    print("Cloud storage: synthetic record committed; test publication state saved.")


def verify(run_id, db_path=CLOUD_DB):
    job = record(run_id)
    initialize_database(db_path)
    status = stored_status(job, db_path)
    if status is None or status[1] != 1:
        raise RuntimeError("Persistent test record or state is missing.")
    replay = ingest_jobs([job, record(run_id, "cloud-smoke-replay")], db_path)
    if replay != {"inserted": 0, "duplicate": 2, "expired": 0}:
        raise RuntimeError("Persistent duplicate detection failed.")
    if get_pending_jobs(db_path, job[0]):
        raise RuntimeError("Stored synthetic record unexpectedly pending.")
    print("Independent runner: persisted record and state verified; both replays deduplicated.")
    # Remove only this run's known synthetic test record, never real data.
    with database_connection(db_path) as db:
        db.execute(
            "DELETE FROM jobs WHERE source = ? AND source_id = ? AND title = ?",
            (job[0], job[1], job[2]),
        )
        db.commit()
    print("Synthetic test record cleaned up.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("phase", choices=("seed", "verify"))
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    (seed if args.phase == "seed" else verify)(args.run_id)


if __name__ == "__main__":
    main()
