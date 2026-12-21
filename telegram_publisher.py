import os
import sqlite3
import requests
from datetime import date

token = os.getenv("TELEGRAM_BOT_TOKEN")
chat_id = os.getenv("TELEGRAM_CHAT_ID")

if not token or not chat_id:
    raise SystemExit("Telegram configuration is missing.")


def telegram_request(method, payload):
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


channel = telegram_request("getChat", {"chat_id": chat_id})

if (
    channel["type"] != "channel"
    or channel["title"] != "Iran Job Aggregator - Test"
    or channel.get("username")
    or channel.get("active_usernames")
):
    raise SystemExit("Destination is not the private test channel.")


connection = sqlite3.connect("jobs.db")

jobs = connection.execute("""
    SELECT id, title, company, city, expires_at
    FROM jobs
    WHERE is_published = 0
    AND expires_at >= ?
    AND source = 'demo'
    ORDER BY id
""", (date.today().isoformat(),)).fetchall()

for job_id, title, company, city, expires_at in jobs:

    message = (
        f"[TEST - SYNTHETIC JOB]\n\n"
        f"Job Title: {title}\n"
        f"Company: {company}\n"
        f"Location: {city}\n"
        f"Deadline: {expires_at}"
    )

    result = telegram_request("sendMessage", {
        "chat_id": chat_id,
        "text": message
    })

    connection.execute(
        "UPDATE jobs SET is_published = 1 WHERE id = ?",
        (job_id,)
    )

    connection.commit()

    print(f"Published: {title}")
    print(f"Message ID: {result['message_id']}")

connection.close()

print(f"Published jobs: {len(jobs)}")