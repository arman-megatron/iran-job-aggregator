"""Explicit, fail-closed configuration for a separate public destination."""
import os
import re
from urllib.parse import urlsplit

from clients.telegram_api import telegram_request
from collectors.listing_links import listing_link
from publishers.cards import reviewed


class PreflightFailure(SystemExit):
    """Carry the internal diagnostic separately from any error message."""

    def __init__(self, stage, message):
        super().__init__(message)
        self.stage = stage


def preflight_failure(code, message):
    """Emit only internal codes before cloud_cycle suppresses exception details."""
    print(f"telegram_preflight status=failed code={code}", flush=True)
    raise PreflightFailure(code, message) from None


def preflight_request(request, stage, token, method, payload):
    """Log the failed check without leaking request URLs, IDs or API text."""
    try:
        result = request(token, method, payload)
    except (Exception, SystemExit) as exc:
        # telegram_request uses a fixed string for a rejected Bot API call.
        # Preserve numeric status only, never raw exception text.
        match = re.fullmatch(r"Telegram API error: ([1-5][0-9]{2})", str(exc))
        suffix = f"_API_{match[1]}" if match else "_REQUEST"
        preflight_failure(stage + suffix, "Telegram preflight request failed.")
    if not isinstance(result, dict):
        preflight_failure(stage + "_RESPONSE", "Unexpected Telegram response.")
    return result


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
        preflight_failure("PUBLIC_CONFIG", "Production requires a distinct private intake and public destination.")
    return intake, output, username


def verify_public_destination(token):
    _, output, username = production_settings()
    bot = preflight_request(telegram_request, "PUBLIC_BOT", token, "getMe", {})
    if not bot.get("is_bot") or not isinstance(bot.get("id"), int):
        preflight_failure("PUBLIC_BOT_IDENTITY", "Telegram bot identity could not be verified.")
    channel = preflight_request(telegram_request, "PUBLIC_CHAT", token, "getChat", {"chat_id": output})
    if (channel.get("id") != output or channel.get("type") != "channel"
            or not isinstance(channel.get("username"), str)
            or channel["username"].casefold() != username.casefold()):
        preflight_failure("PUBLIC_IDENTITY", "Production channel identity could not be verified.")
    member = preflight_request(telegram_request, "PUBLIC_MEMBER", token, "getChatMember",
                               {"chat_id": output, "user_id": bot["id"]})
    if not (bot.get("is_bot") and (
        member.get("status") == "creator" or
        (member.get("status") == "administrator" and member.get("can_post_messages") is True)
    )):
        preflight_failure("PUBLIC_POST_PERMISSION", "Production posting permission could not be verified.")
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

