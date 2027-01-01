"""Durable send-before-ack journal; uncertainty stops automatic publication."""

import sqlite3
from datetime import date

from storage.connection import database_connection
from storage.database import _CROSS_MATCH


class PublicationReviewRequired(sqlite3.OperationalError):
    pass


def unresolved_attempts(db_path):
    with database_connection(db_path) as db:
        return db.execute("""
            SELECT job_id, started_at FROM publication_attempts
            WHERE status = 'sending' ORDER BY job_id
        """).fetchall()


def require_no_uncertain_publication(db_path):
    if unresolved_attempts(db_path):
        raise PublicationReviewRequired(
            "Uncertain previous publication; review the destination before resuming."
        )


def claim_publication(job_id, destination_id, db_path, min_gap_minutes=0):
    """Commit a durable marker before making a potentially irreversible send."""
    if type(min_gap_minutes) is not int or not 0 <= min_gap_minutes <= 60:
        raise ValueError("Invalid publication interval")
    result = False
    review = False
    with database_connection(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
        review = db.execute(
            "SELECT 1 FROM publication_attempts WHERE status = 'sending' LIMIT 1"
        ).fetchone() is not None
        # Same transaction as the claim: a push, dispatch or scheduled run cannot
        # publish too soon after a confirmed send to this destination.
        paced = min_gap_minutes and db.execute("""
            SELECT 1 FROM publication_attempts
            WHERE destination_id = ? AND status = 'sent'
              AND (completed_at IS NULL OR datetime(completed_at) IS NULL
                   OR datetime(completed_at) > datetime('now', ?)) LIMIT 1
        """, (str(destination_id), f"-{min_gap_minutes} minutes")).fetchone()
        if not review and not paced:
            eligible = db.execute(f"""
                SELECT 1 FROM jobs WHERE id = ? AND is_published = 0 AND expires_at >= ?
                AND NOT EXISTS (
                    SELECT 1 FROM jobs AS other
                    WHERE other.is_published = 1 AND ({_CROSS_MATCH})
                )
            """, (job_id, date.today().isoformat())).fetchone()
            if eligible:
                inserted = db.execute("""
                    INSERT INTO publication_attempts (job_id, destination_id, status)
                    VALUES (?, ?, 'sending')
                    ON CONFLICT(job_id) DO NOTHING RETURNING job_id
                """, (job_id, str(destination_id))).fetchall()
                result = bool(inserted)
        db.commit()
    if review:
        raise PublicationReviewRequired("Uncertain previous publication; manual review required.")
    return result


def complete_publication(job_id, message_id, db_path):
    if type(message_id) is not int or message_id <= 0:
        raise PublicationReviewRequired("Telegram message ID was not verified.")
    with database_connection(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
        # Telegram message IDs are unique only inside their destination.
        # Keep the original claim unresolved if a receipt is already in use.
        collision = db.execute("""
            SELECT 1 FROM publication_attempts AS pending
            JOIN publication_attempts AS prior
              ON prior.destination_id = pending.destination_id
            WHERE pending.job_id = ? AND pending.status = 'sending'
              AND prior.status = 'sent' AND prior.message_id = ?
            LIMIT 1
        """, (job_id, message_id)).fetchone()
        if collision:
            db.rollback()
            raise PublicationReviewRequired("Receipt already recorded. Manual review required.")
        updated = db.execute("""
            UPDATE publication_attempts
            SET status = 'sent', message_id = ?, completed_at = CURRENT_TIMESTAMP
            WHERE job_id = ? AND status = 'sending' RETURNING job_id
        """, (message_id, job_id)).fetchall()
        if not updated:
            raise sqlite3.OperationalError("No matching publication attempt.")
        db.execute("UPDATE jobs SET is_published = 1 WHERE id = ?", (job_id,))
        db.commit()


def release_confirmed_not_sent(job_id, db_path):
    """Only call after independent review confirms the destination lacks the post."""
    with database_connection(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
        deleted = db.execute("""
            DELETE FROM publication_attempts
            WHERE job_id = ? AND status = 'sending' RETURNING job_id
        """, (job_id,)).fetchall()
        if not deleted:
            raise sqlite3.OperationalError("No unresolved publication attempt.")
        db.commit()
