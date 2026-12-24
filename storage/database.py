import sqlite3
from datetime import date
from contextlib import closing


def initialize_database(db_path="jobs.db"):
    with closing(sqlite3.connect(db_path)) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY,
                source TEXT NOT NULL,
                source_id TEXT NOT NULL,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                city TEXT,
                expires_at TEXT NOT NULL,
                application_url TEXT,
                is_published INTEGER NOT NULL DEFAULT 0,
                UNIQUE(source, source_id)
            )
        """)

        columns = {
            row[1] for row in db.execute("PRAGMA table_info(jobs)")
        }

        if "application_url" not in columns:
            db.execute(
                "ALTER TABLE jobs ADD COLUMN application_url TEXT"
            )

        db.commit()


def ingest_jobs(jobs, db_path="jobs.db"):
    stats = {
        "inserted": 0,
        "duplicate": 0,
        "expired": 0
    }

    with closing(sqlite3.connect(db_path)) as db:
        for job in jobs:
            if date.fromisoformat(job[5]) < date.today():
                stats["expired"] += 1
                continue

            cursor = db.execute("""
                INSERT INTO jobs (
                    source, source_id, title,
                    company, city, expires_at, application_url
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source, source_id) DO NOTHING
            """, job)

            if cursor.rowcount == 1:
                stats["inserted"] += 1
            else:
                stats["duplicate"] += 1

        db.commit()

    return stats


def get_pending_jobs(db_path="jobs.db", source="demo"):
    with closing(sqlite3.connect(db_path)) as db:
        return db.execute("""
            SELECT id, title, company, city,
                   expires_at, source, application_url
            FROM jobs
            WHERE is_published = 0
            AND expires_at >= ?
            AND source = ?
            ORDER BY id
        """, (date.today().isoformat(), source)).fetchall()


def mark_published(job_id, db_path="jobs.db"):
    with closing(sqlite3.connect(db_path)) as db:
        db.execute(
            "UPDATE jobs SET is_published = 1 WHERE id = ?",
            (job_id,)
        )

        db.commit()