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
                origin_url TEXT,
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

        if "origin_url" not in columns:
            db.execute("ALTER TABLE jobs ADD COLUMN origin_url TEXT")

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

            # A Telegram repost has a new message ID but may have identical
            # job details. Check stored rows (including published jobs)
            # atomically with the insert, without deleting existing records.
            if len(job) == 7:
                job = (*job, None)
            fields = dict(zip(
                ("source", "source_id", "title", "company", "city",
                 "expires_at", "application_url", "origin_url"), job, strict=True
            ))
            cursor = db.execute("""
                INSERT INTO jobs (
                    source, source_id, title,
                    company, city, expires_at, application_url, origin_url
                )
                SELECT :source, :source_id, :title,
                       :company, :city, :expires_at, :application_url, :origin_url
                WHERE NOT EXISTS (
                    SELECT 1 FROM jobs
                    WHERE :source = 'telegram' AND source = :source
                    AND title = :title AND company = :company
                    AND city IS :city AND expires_at = :expires_at
                    AND application_url IS :application_url
                )
                ON CONFLICT(source, source_id) DO NOTHING
            """, fields)

            if cursor.rowcount == 1:
                stats["inserted"] += 1
            else:
                stats["duplicate"] += 1

        db.commit()

    return stats


def get_pending_jobs(db_path="jobs.db", source="demo", allowed_chat_ids=None):
    params = [date.today().isoformat(), source]
    source_filter = ""
    if source == "telegram" and allowed_chat_ids is not None:
        ids = sorted(str(chat_id) for chat_id in allowed_chat_ids)
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        source_filter = (
            f"AND substr(source_id, 1, instr(source_id, ':') - 1) IN ({placeholders})"
        )
        params.extend(ids)

    with closing(sqlite3.connect(db_path)) as db:
        return db.execute(f"""
            SELECT id, title, company, city,
                   expires_at, source, application_url, origin_url
            FROM jobs
            WHERE is_published = 0
            AND expires_at >= ?
            AND source = ?
            {source_filter}
            ORDER BY id
        """, params).fetchall()


def mark_published(job_id, db_path="jobs.db"):
    with closing(sqlite3.connect(db_path)) as db:
        db.execute(
            "UPDATE jobs SET is_published = 1 WHERE id = ?",
            (job_id,)
        )

        db.commit()