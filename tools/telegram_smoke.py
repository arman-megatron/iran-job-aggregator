"""Non-consuming live Telegram preflight; optional synthetic test publication."""

import argparse
import os
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from clients.telegram_api import telegram_request
from publishers.telegram import publish_jobs
from publishers.production import (
    preflight_failure, preflight_request, production_settings, verify_public_destination,
)
from storage.database import initialize_database, ingest_jobs, get_pending_jobs


def verify_connection(production=False):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    try:
        if production:
            intake, output, _ = production_settings()
        else:
            intake = int(os.environ["TELEGRAM_SOURCE_CHAT_ID"])
            output = int(os.environ["TELEGRAM_CHAT_ID"])
    except (KeyError, ValueError):
        preflight_failure("CONFIG", "Missing or invalid Telegram channel configuration.")
    if not token or intake >= 0 or output >= 0 or intake == output:
        preflight_failure("CONFIG", "Telegram requires a token and two distinct negative channel IDs.")

    bot = preflight_request(telegram_request, "AUTH", token, "getMe", {})
    if not bot.get("is_bot") or not isinstance(bot.get("id"), int):
        preflight_failure("AUTH_IDENTITY", "Telegram bot identity could not be verified.")
    print("Bot authentication: OK", flush=True)

    if production:
        verify_public_destination(token)
        channels = (("Intake", intake),)
        print("Public destination access: OK", flush=True)
    else:
        channels = (("Intake", intake), ("Destination", output))
    for label, chat_id in channels:
        chat = preflight_request(telegram_request, label.upper() + "_CHAT", token, "getChat", {"chat_id": chat_id})
        if (chat.get("id") != chat_id or chat.get("type") != "channel"
                or chat.get("username") or chat.get("active_usernames")):
            preflight_failure(label.upper() + "_IDENTITY", f"{label} must be the configured private channel.")
        if label == "Destination" and chat.get("title") != "Iran Job Aggregator - Test":
            preflight_failure("DESTINATION_TITLE", "Destination is not the private test channel.")
        member = preflight_request(telegram_request, label.upper() + "_MEMBER", token, "getChatMember", {
            "chat_id": chat_id, "user_id": bot["id"],
        })
        if member.get("status") not in ("member", "administrator", "creator"):
            preflight_failure(label.upper() + "_MEMBERSHIP", f"Bot is not a member of the {label.lower()} channel.")
        if label == "Destination" and not (
            member.get("status") == "creator"
            or (member.get("status") == "administrator" and member.get("can_post_messages") is True)
        ):
            preflight_failure("DESTINATION_POST_PERMISSION", "Bot lacks destination posting permission.")
        print(f"{label} channel access: OK", flush=True)

    webhook = preflight_request(telegram_request, "WEBHOOK", token, "getWebhookInfo", {})
    if webhook.get("url"):
        preflight_failure("WEBHOOK_ACTIVE", "Bot has an active webhook; polling requires separate review.")
    print("Polling configuration: OK (no intake updates consumed)", flush=True)
    return webhook.get("pending_update_count")


def publish_synthetic_test():
    # A fresh temporary DB tests the real publisher and replay behavior
    # without reading or acknowledging intake messages.
    job = ("demo", "cloud-smoke", "Cloud integration check (SYNTHETIC TEST)",
           "Example Employer", "Not a real vacancy",
           (date.today() + timedelta(days=1)).isoformat(), None)
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "smoke.db"
        initialize_database(db)
        ingest_jobs([job], db)
        first = publish_jobs(get_pending_jobs(db), db)
        ingest_jobs([job], db)
        second = publish_jobs(get_pending_jobs(db), db)
        if (first, second) != (1, 0):
            raise SystemExit("Synthetic publication or replay verification failed.")
        print("Cloud publication: 1 sent; same-database replay: 0 sent", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--publish-test", action="store_true")
    args = parser.parse_args()
    verify_connection()
    if args.publish_test:
        publish_synthetic_test()


if __name__ == "__main__":
    main()

