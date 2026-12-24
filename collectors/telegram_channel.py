import os
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlparse

from clients.telegram_api import telegram_request


@dataclass(frozen=True)
class TelegramBatch:
    jobs: list[tuple]
    next_offset: int | None
    skipped: int


def parse_channel_post(post):
    """Convert a structured channel post into the existing job record format."""
    required = {"title", "company", "city", "deadline", "apply"}
    fields = {}

    for line in (post.get("text") or "").splitlines():
        key, separator, value = line.partition(":")
        key = key.strip().lower()
        if separator and key in required:
            if key in fields:
                raise ValueError(f"Duplicate field: {key}")
            fields[key] = value.strip()

    if any(not fields.get(key) for key in required):
        raise ValueError("Missing required job fields")

    expiry = date.fromisoformat(fields["deadline"]).isoformat()
    url = urlparse(fields["apply"])
    if url.scheme not in ("http", "https") or not url.netloc:
        raise ValueError("Invalid application URL")

    return (
        "telegram",
        f"{post['chat']['id']}:{post['message_id']}",
        fields["title"],
        fields["company"],
        fields["city"],
        expiry,
        fields["apply"],
    )


class TelegramCollector:
    def __init__(self, token, source_chat_id):
        self.token = token
        self.source_chat_id = source_chat_id

    @classmethod
    def from_environment(cls):
        token = os.getenv("TELEGRAM_BOT_TOKEN")
        source = os.getenv("TELEGRAM_SOURCE_CHAT_ID")

        if not token or not source:
            raise SystemExit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_SOURCE_CHAT_ID.")

        try:
            source_id = int(source)
            destination = os.getenv("TELEGRAM_CHAT_ID")
            if source_id >= 0:
                raise ValueError
            if destination and source_id == int(destination):
                raise SystemExit("Intake and output channels must be different.")
        except ValueError:
            raise SystemExit("Telegram channel IDs must be negative numeric IDs.") from None

        return cls(token, source_id)

    def collect(self):
        updates = telegram_request(self.token, "getUpdates", {
            "allowed_updates": ["channel_post"],
            "limit": 100,
            "timeout": 0,
        })

        jobs = []
        skipped = 0

        for update in updates:
            post = update.get("channel_post")
            if not post or post.get("chat", {}).get("id") != self.source_chat_id:
                continue

            try:
                jobs.append(parse_channel_post(post))
            except (ValueError, KeyError) as error:
                skipped += 1
                print(f"Skipped intake message {post.get('message_id')}: {error}")

        offset = max((u["update_id"] for u in updates), default=None)
        return TelegramBatch(jobs, offset + 1 if offset is not None else None, skipped)

    def acknowledge(self, next_offset):
        # Acknowledge only updates already processed and stored. The next update
        # returned by this call is not acknowledged and remains available.
        if next_offset is not None:
            telegram_request(self.token, "getUpdates", {
                "offset": next_offset,
                "allowed_updates": ["channel_post"],
                "limit": 1,
                "timeout": 0,
            })
