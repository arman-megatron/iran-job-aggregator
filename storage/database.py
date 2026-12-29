import json
from datetime import date

from storage.dedup import fingerprints
from storage.connection import database_connection


# Exact curated source ID or canonical URL takes precedence over metadata.
# For other cross-source matches retain existing conservative fingerprints.
# No migration; NULL fields never match.
_CROSS_MATCH = """
    (other.source = 'curated-link' AND jobs.source = 'curated-link'
       AND substr(other.source_id, instr(other.source_id, ':') + 1)
           = substr(jobs.source_id, instr(jobs.source_id, ':') + 1))
    OR (other.source = 'curated-link' AND jobs.source <> 'demo'
        AND other.origin_url IN (jobs.application_url, jobs.origin_url))
    OR (jobs.source = 'curated-link' AND other.source <> 'demo'
        AND jobs.origin_url IN (other.application_url, other.origin_url))
    OR (other.source <> jobs.source
        AND (other.application_fingerprint IN (jobs.application_fingerprint, jobs.origin_fingerprint)
             OR other.origin_fingerprint IN (jobs.application_fingerprint, jobs.origin_fingerprint)))
"""


def initialize_database(db_path="jobs.db"):
    with database_connection(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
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
            row[1] for row in db.execute("PRAGMA table_info(jobs)").fetchall()
        }

        if "card_json" not in columns:
            db.execute("ALTER TABLE jobs ADD COLUMN card_json TEXT")

        if "application_url" not in columns:
            db.execute(
                "ALTER TABLE jobs ADD COLUMN application_url TEXT"
            )

        if "origin_url" not in columns:
            db.execute("ALTER TABLE jobs ADD COLUMN origin_url TEXT")

        # Atomic migration: fingerprint historical records without deleting
        # them or altering their original metadata/publication status.
        needs_backfill = False
        for column in ("application_fingerprint", "origin_fingerprint"):
            if column not in columns:
                db.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT")
                needs_backfill = True
        if needs_backfill:
            rows = db.execute("""
                SELECT id, source, title, company, city, expires_at,
                       application_url, origin_url FROM jobs
            """).fetchall()
            if rows:
                db.executemany("""
                    UPDATE jobs SET application_fingerprint = ?, origin_fingerprint = ?
                    WHERE id = ?
                """, [(*fingerprints(*row[1:]), row[0]) for row in rows])
        db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_application_fp ON jobs(application_fingerprint)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_origin_fp ON jobs(origin_fingerprint)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS publication_attempts (
                job_id INTEGER PRIMARY KEY,
                destination_id TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('sending', 'sent')),
                started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                message_id INTEGER,
                completed_at TEXT,
                FOREIGN KEY(job_id) REFERENCES jobs(id)
            )
        """)

        db.commit()


def ingest_jobs(jobs, db_path="jobs.db", *, refresh_verified=False):
    stats = {
        "inserted": 0,
        "duplicate": 0,
        "expired": 0
    }

    with database_connection(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
        for job in jobs:
            if date.fromisoformat(job[5]) < date.today():
                stats["expired"] += 1
                continue

            # A Telegram repost has a new message ID but may have identical
            # job details. Check stored rows (including published jobs)
            # atomically with the insert, without deleting existing records.
            card = None
            if len(job) == 9 and job[0] == "curated-link":
                job, card = job[:8], job[8]
            if len(job) == 7:
                job = (*job, None)
            fields = dict(zip(
                ("source", "source_id", "title", "company", "city",
                 "expires_at", "application_url", "origin_url"), job, strict=True
            ))
            fields["application_fingerprint"], fields["origin_fingerprint"] = fingerprints(
                fields["source"], fields["title"], fields["company"], fields["city"],
                fields["expires_at"], fields["application_url"], fields["origin_url"]
            )
            cursor = db.execute("""
                INSERT INTO jobs (
                    source, source_id, title,
                    company, city, expires_at, application_url, origin_url,
                    application_fingerprint, origin_fingerprint
                )
                SELECT ?1, ?2, ?3,
                       ?4, ?5, ?6, ?7, ?8,
                       ?9, ?10
                WHERE NOT EXISTS (
                    SELECT 1 FROM jobs
                    WHERE ?1 = 'telegram' AND source = ?1
                    AND title = ?3 AND company = ?4
                    AND city IS ?5 AND expires_at = ?6
                    AND application_url IS ?7
                )
                AND NOT EXISTS (
                    SELECT 1 FROM jobs
                    WHERE source <> ?1
                    AND (application_fingerprint IN (?9, ?10)
                         OR origin_fingerprint IN (?9, ?10))
                )
                AND NOT EXISTS (
                    SELECT 1 FROM jobs WHERE
                      (source = 'curated-link' AND ?1 = 'curated-link'
                       AND substr(source_id, instr(source_id, ':') + 1)
                           = substr(?2, instr(?2, ':') + 1))
                      OR (source = 'curated-link' AND ?1 <> 'demo' AND origin_url IN (?7, ?8))
                      OR (?1 = 'curated-link' AND source <> 'demo' AND ?8 IN (application_url, origin_url))
                )
                ON CONFLICT(source, source_id) DO NOTHING
                RETURNING id
            """, tuple(fields[key] for key in ('source', 'source_id', 'title', 'company', 'city', 'expires_at', 'application_url', 'origin_url', 'application_fingerprint', 'origin_fingerprint')))

            inserted = cursor.fetchall()
            if card:
                # An earlier link-only submission may be enriched before publication.
                db.execute("""UPDATE jobs SET card_json=?, title=?, company=?, city=?, expires_at=?
                    WHERE source='curated-link' AND source_id=? AND is_published=0
                    AND origin_url=? AND card_json IS NULL
                    AND NOT EXISTS (SELECT 1 FROM publication_attempts WHERE job_id=jobs.id)""",
                    (json.dumps(card, ensure_ascii=False), job[2], job[3], job[4], job[5], job[1], job[7]))
            if card and refresh_verified:
                # Current-day editorial re-verification can renew an unsent record.
                # Never alter a published or uncertain attempt, and never extend a
                # card simply because a scheduler replayed yesterday's batch.
                db.execute("""UPDATE jobs SET card_json=?, title=?, company=?, city=?, expires_at=?
                    WHERE source='curated-link' AND source_id=? AND is_published=0
                    AND origin_url=? AND expires_at < ?
                    AND NOT EXISTS (SELECT 1 FROM publication_attempts WHERE job_id=jobs.id)""",
                    (json.dumps(card, ensure_ascii=False), job[2], job[3], job[4], job[5], job[1], job[7], job[5]))
            if inserted:
                stats["inserted"] += 1
            else:
                stats["duplicate"] += 1

        db.commit()

    return stats


def get_pending_jobs(db_path="jobs.db", source="demo", allowed_chat_ids=None):
    params = [date.today().isoformat(), source]
    source_filter = ""
    if source in ("telegram", "curated-link") and allowed_chat_ids is not None:
        ids = sorted(str(chat_id) for chat_id in allowed_chat_ids)
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        source_filter = (
            f"AND substr(source_id, 1, instr(source_id, ':') - 1) IN ({placeholders})"
        )
        params.extend(ids)

    with database_connection(db_path) as db:
        rows = db.execute(f"""
            SELECT id, title, company, city,
                   expires_at, source, application_url, origin_url, card_json
            FROM jobs
            WHERE is_published = 0
            AND expires_at >= ?
            AND source = ?
            {source_filter}
            AND NOT EXISTS (
                SELECT 1 FROM jobs AS other
                WHERE other.is_published = 1 AND ({_CROSS_MATCH})
            )
            ORDER BY id
        """, tuple(params)).fetchall()
        return [row[:8] + (json.loads(row[8]),) if row[8] else row[:8] for row in rows]


def is_pending_for_publication(job_id, db_path="jobs.db"):
    """Recheck a queued row immediately before sending (including legacy rows)."""
    with database_connection(db_path) as db:
        return db.execute(f"""
            SELECT 1 FROM jobs
            WHERE id = ? AND is_published = 0 AND expires_at >= ?
            AND NOT EXISTS (
                SELECT 1 FROM jobs AS other
                WHERE other.is_published = 1 AND ({_CROSS_MATCH})
            )
        """, (job_id, date.today().isoformat())).fetchone() is not None


def mark_published(job_id, db_path="jobs.db"):
    with database_connection(db_path) as db:
        db.execute(
            "UPDATE jobs SET is_published = 1 WHERE id = ?",
            (job_id,)
        )

        db.commit()
