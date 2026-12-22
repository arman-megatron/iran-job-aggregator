import os
import requests

from storage.database import mark_published


def telegram_request(token, method, payload):
    url = f"https://api.telegram.org/bot{token}/{method}"

    try:
        response = requests.post(url, json=payload, timeout=20)
        data = response.json()
    except (requests.RequestException, ValueError):
        raise SystemExit("Telegram connection failed.") from None

    if not data.get("ok"):
        raise SystemExit(
            f"Telegram API error: {data.get('error_code')}"
        )

    return data["result"]


def format_job(job):
    job_id, title, company, city, expires_at, source, application_url = job

    message = (
        f"[TEST CHANNEL]\n\n"
        f"Job Title: {title}\n"
        f"Company: {company}\n"
        f"Location: {city}\n"
        f"Deadline: {expires_at}\n"
        f"Source: {source}"
    )

    if application_url:
        message += f"\nApply: {application_url}"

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
        result = telegram_request(token, "sendMessage", {
            "chat_id": chat_id,
            "text": format_job(job)
        })

        mark_published(job[0], db_path)

        published_count += 1
        print(f"Published: {job[1]}")
        print(f"Message ID: {result['message_id']}")

    return published_count