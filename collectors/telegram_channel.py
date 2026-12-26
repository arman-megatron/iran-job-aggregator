import os
import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlparse

from clients.telegram_api import telegram_request
from collectors.listing_links import parse_curated_links


@dataclass(frozen=True)
class TelegramBatch:
    jobs: list[tuple]
    next_offset: int | None
    skipped: int


def parse_channel_post(post):
    """Convert a structured channel post into the existing job record format."""
    required = {"title", "company", "city", "deadline", "apply"}
    fields = {}
    aliases = {
        "عنوان شغلی": "title", "شرکت": "company", "شهر": "city",
        "مهلت": "deadline", "لینک درخواست": "apply",
    }

    for line in (post.get("text") or "").splitlines():
        key, separator, value = line.partition(":")
        key = key.strip().lower()
        key = aliases.get(key, key)
        if separator and key in required:
            if key in fields:
                raise ValueError(f"Duplicate field: {key}")
            fields[key] = value.strip()

    if any(not fields.get(key) for key in required):
        raise ValueError("Missing required job fields")

    digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    expiry = date.fromisoformat(fields["deadline"].translate(digits)).isoformat()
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
    def __init__(self, token, source_chat_id, partner_chat_ids=(), quiet=False, production=False):
        self.token = token
        self.quiet = quiet
        self.production = production
        self.source_chat_id = source_chat_id
        self.partner_chat_ids = frozenset(partner_chat_ids) - {source_chat_id}
        self.source_chat_ids = self.partner_chat_ids | {source_chat_id}

    @classmethod
    def from_environment(cls, quiet=False, production=False):
        token = os.getenv("TELEGRAM_BOT_TOKEN")
        source = os.getenv("TELEGRAM_PRODUCTION_SOURCE_CHAT_ID" if production else "TELEGRAM_SOURCE_CHAT_ID")

        if not token or not source:
            raise SystemExit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_SOURCE_CHAT_ID.")

        try:
            source_id = int(source)
            destination = os.getenv("TELEGRAM_PRODUCTION_CHAT_ID" if production else "TELEGRAM_CHAT_ID")
            raw_partners = os.getenv("TELEGRAM_PARTNER_CHAT_IDS", "").strip()
            partners = {int(value.strip()) for value in raw_partners.split(",")} if raw_partners else set()
            sources = partners | {source_id}
            if any(chat_id >= 0 for chat_id in sources):
                raise ValueError
            if destination and int(destination) in sources:
                raise SystemExit("Intake and output channels must be different.")
        except ValueError:
            raise SystemExit("Telegram channel IDs must be negative numeric IDs.") from None

        return cls(token, source_id, partners, quiet=quiet, production=production)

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
            if not post or post.get("chat", {}).get("id") not in self.source_chat_ids:
                continue

            try:
                if (self.production and post["chat"]["id"] == self.source_chat_id
                        and "Publish: yes" not in (post.get("text") or "").splitlines()):
                    raise ValueError("Direct submission requires explicit publication approval")
                if (self.production and post["chat"]["id"] == self.source_chat_id
                        and any(line.startswith("Link:") for line in (post.get("text") or "").splitlines())):
                    jobs.extend(parse_curated_links(post))
                    continue
                job = parse_channel_post(post)
                chat = post["chat"]
                if chat["id"] in self.partner_chat_ids:
                    # Only configured, public, original partner posts are
                    # accepted. Do not copy protected or forwarded content.
                    username = chat.get("username", "")
                    if (not re.fullmatch(r"[A-Za-z0-9_]{5,32}", username)
                            or post.get("has_protected_content")
                            or chat.get("has_protected_content")
                            or post.get("forward_origin")):
                        raise ValueError("Partner post must be public, original and shareable")
                    job += (f"https://t.me/{username}/{post['message_id']}",)
                jobs.append(job)
            except (ValueError, KeyError) as error:
                skipped += 1
                if not self.quiet:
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
