import os
from clients.telegram_api import telegram_request
from publishers.cards import public_message, HTML_OPTIONS

from storage.connection import CLOUD_DB
from publishers.production import verify_public_destination, eligible_for_publication
from storage.publication import claim_publication, complete_publication, require_no_uncertain_publication

PUBLIC_MIN_GAP_MINUTES = 15


def format_job(job, production=False):
    job_id, title, company, city, expires_at, source, application_url, origin_url = job[:8]

    if production:
        return public_message(job)
    source_label = source.removeprefix("web:")
    message = (
        f"[TEST CHANNEL]\n\n"
        f"Job Title: {title}\n"
        f"Company: {company}\n"
        f"Location: {city or 'Not specified'}\n"
        f"Deadline: {expires_at}\n"
        f"Source: {source_label}"
    )

    if application_url:
        message += f"\nApply: {application_url}"

    if origin_url:
        label = "Original listing" if source.startswith("web:") else "Original post"
        message += f"\n{label}: {origin_url}"

    return message

def publish_jobs(jobs, db_path="jobs.db", production=False):
    require_no_uncertain_publication(db_path)
    if not jobs:
        return 0

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_PRODUCTION_CHAT_ID" if production else "TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        raise SystemExit("Telegram configuration is missing.")

    if production:
        if not all(eligible_for_publication(job) and len(format_job(job, True).encode("utf-16-le")) // 2 <= 4000 for job in jobs):
            raise SystemExit("Public publication batch contains an ineligible record.")
        chat_id = verify_public_destination(token)
    else:
        channel = telegram_request(token, "getChat", {"chat_id": chat_id})
        if (channel["type"] != "channel"
                or channel["title"] != "Iran Job Aggregator - Test"
                or channel.get("username") or channel.get("active_usernames")):
            raise SystemExit("Destination is not the private test channel.")

    published_count = 0

    for job in jobs:
        options = {"min_gap_minutes": PUBLIC_MIN_GAP_MINUTES} if production else {}
        if not claim_publication(job[0], chat_id, db_path, **options):
            continue
        result = telegram_request(token, "sendMessage", {
            "chat_id": chat_id,
            "text": format_job(job, production),
            **(HTML_OPTIONS if production else {})
        })

        complete_publication(job[0], result.get("message_id"), db_path)

        published_count += 1
        if db_path != CLOUD_DB:
            print(f"Published: {job[1]}")
            print(f"Message ID: {result['message_id']}")
        if production:
            break  # One confirmed public delivery per cycle; leave remaining jobs queued.

    return published_count
