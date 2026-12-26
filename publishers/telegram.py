import os
from clients.telegram_api import telegram_request

from storage.database import is_pending_for_publication, mark_published


def format_job(job):
    job_id, title, company, city, expires_at, source, application_url, origin_url = job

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

def publish_jobs(jobs, db_path="jobs.db"):
    if not jobs:
        return 0

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        raise SystemExit("Telegram configuration is missing.")

    channel = telegram_request(
        token, "getChat", {"chat_id": chat_id}
    )

    if (
        channel["type"] != "channel"
        or channel["title"] != "Iran Job Aggregator - Test"
        or channel.get("username")
        or channel.get("active_usernames")
    ):
        raise SystemExit("Destination is not the private test channel.")

    published_count = 0

    for job in jobs:
        if not is_pending_for_publication(job[0], db_path):
            continue
        result = telegram_request(token, "sendMessage", {
            "chat_id": chat_id,
            "text": format_job(job)
        })

        mark_published(job[0], db_path)

        published_count += 1
        print(f"Published: {job[1]}")
        print(f"Message ID: {result['message_id']}")

    return published_count
