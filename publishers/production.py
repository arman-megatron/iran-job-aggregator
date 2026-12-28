"""Explicit, fail-closed configuration for a separate public destination."""
import os
import re
from urllib.parse import urlsplit

from clients.telegram_api import telegram_request
from collectors.listing_links import listing_link
from publishers.cards import reviewed


def production_settings():
    try:
        intake = int(os.environ["TELEGRAM_PRODUCTION_SOURCE_CHAT_ID"])
        output = int(os.environ["TELEGRAM_PRODUCTION_CHAT_ID"])
        test_ids = {int(os.environ[name]) for name in
                    ("TELEGRAM_SOURCE_CHAT_ID", "TELEGRAM_CHAT_ID")}
        username = os.environ["TELEGRAM_PRODUCTION_USERNAME"].removeprefix("@")
        partners = {int(value.strip()) for value in
                    os.getenv("TELEGRAM_PARTNER_CHAT_IDS", "").split(",") if value.strip()}
        if (intake >= 0 or output >= 0 or intake == output
                or {intake, output} & (test_ids | partners)
                or test_ids & partners or any(value >= 0 for value in partners)
                or not re.fullmatch(r"[A-Za-z0-9_]{5,32}", username)):
            raise ValueError
    except (KeyError, ValueError):
        raise SystemExit("Production requires a distinct private intake and public destination.") from None
    return intake, output, username


def verify_public_destination(token):
    _, output, username = production_settings()
    bot = telegram_request(token, "getMe", {})
    channel = telegram_request(token, "getChat", {"chat_id": output})
    if (channel.get("id") != output or channel.get("type") != "channel"
            or channel.get("username", "").casefold() != username.casefold()):
        raise SystemExit("Production channel identity could not be verified.")
    member = telegram_request(token, "getChatMember",
                              {"chat_id": output, "user_id": bot["id"]})
    if not (bot.get("is_bot") and (
        member.get("status") == "creator" or
        (member.get("status") == "administrator" and member.get("can_post_messages") is True)
    )):
        raise SystemExit("Production posting permission could not be verified.")
    return output


def eligible_for_publication(job):
    """Reject synthetic/unlinked records before any irreversible public send."""
    _, title, company, city, _, source, application_url, origin_url = job[:8]
    if source == "curated-link":
        try:
            _, canonical, _ = listing_link(origin_url)
            if len(job) == 9:
                card = job[8]
                return (canonical == origin_url and application_url is None
                        and title == card.get("title") and company == card.get("company")
                        and bool(title and company and (card.get("location") or card.get("work")))
                        and bool(card.get("skills") or card.get("duties") or card.get("experience"))
                        and not any(x in (title + " " + company).casefold()
                                    for x in ("[test", "synthetic", "example company", "example employer")))
            return (canonical == origin_url and reviewed(origin_url) is not None
                    and application_url is None
                    and title == "Link-only vacancy" and company == "" and city is None)
        except ValueError:
            return False
    if source != "telegram" and not source.startswith("web:"):
        return False
    urls = [url for url in (application_url, origin_url) if url]
    if not urls:
        return False
    for url in urls:
        try:
            parts = urlsplit(url)
            host = parts.hostname or ""
            if (parts.scheme not in ("https", "http") or not host
                    or any(host == domain or host.endswith("." + domain)
                           for domain in ("example.com", "example.org", "example.net", "localhost"))):
                return False
        except ValueError:
            return False
    return not any(marker in " ".join((title, company, city or "")).casefold()
                   for marker in ("synthetic", "[test", "example company", "example employer"))
