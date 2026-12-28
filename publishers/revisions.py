"""Edit only journal-confirmed posts in the verified production channel."""
import hashlib
from clients.telegram_api import telegram_request
from collectors.listing_links import listing_link
from publishers.cards import HTML_OPTIONS, public_message, reviewed
from publishers.production import verify_public_destination
from storage.connection import database_connection


def refresh_cards(token, intake, db_path):
    destination = verify_public_destination(token)
    with database_connection(db_path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS card_revisions (
            job_id INTEGER PRIMARY KEY, digest TEXT NOT NULL)""")
        db.commit()
        rows = db.execute("""
            SELECT j.id,j.title,j.company,j.city,j.expires_at,j.source,j.application_url,
                   j.origin_url,j.source_id,p.message_id,r.digest
            FROM jobs j JOIN publication_attempts p ON j.id=p.job_id
            LEFT JOIN card_revisions r ON j.id=r.job_id
            WHERE j.source='curated-link' AND j.card_json IS NULL AND j.is_published=1 AND p.status='sent'
            AND p.destination_id=? AND p.message_id IS NOT NULL
        """, (str(destination),)).fetchall()
        count = 0
        for row in rows:
            url, identity, mid, previous = row[7:]
            if not reviewed(url) or identity != f"{intake}:{listing_link(url)[0]}":
                continue
            text = public_message(row[:8])
            digest = hashlib.sha256(text.encode()).hexdigest()
            if previous == digest:
                continue
            result = telegram_request(token, "editMessageText", {
                "chat_id": destination, "message_id": mid, "text": text, **HTML_OPTIONS})
            if result.get("message_id") != mid:
                raise RuntimeError("Unexpected edit response")
            db.execute("INSERT OR REPLACE INTO card_revisions VALUES (?,?)", (row[0], digest))
            db.commit()
            count += 1
        print(f"Public cards updated: {count}", flush=True)
