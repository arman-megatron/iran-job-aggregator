"""Conservative cross-source fingerprints; original display values stay intact."""

import hashlib
import json
import unicodedata
from urllib.parse import unquote_plus, urlsplit, urlunsplit


_TRANSLATION = str.maketrans(
    "يك۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "یک01234567890123456789"
)
_GENERIC_PATHS = {"", "/", "/jobs", "/careers", "/apply", "/vacancies"}


def normalize_text(value):
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFC", value).translate(_TRANSLATION).casefold().split())


def matching_url(value):
    """Remove only known tracking parameters, preserving vacancy identifiers."""
    if not isinstance(value, str) or not value or any(
        c.isspace() or ord(c) < 32 or c == "\\" for c in value
    ):
        return None
    try:
        parts = urlsplit(value)
        if (parts.scheme not in ("http", "https") or not parts.hostname
                or parts.username is not None or parts.password is not None):
            return None
        host = parts.hostname.lower()
        if ":" in host:
            host = f"[{host}]"
        port = parts.port
        if port is not None and port != (443 if parts.scheme == "https" else 80):
            host += f":{port}"
        query = "&".join(
            part for part in parts.query.split("&")
            if not unquote_plus(part.split("=", 1)[0]).lower().startswith("utm_")
        )
        if parts.path.rstrip("/").lower() in _GENERIC_PATHS and not query and not parts.fragment:
            return None
        return urlunsplit((parts.scheme, host, parts.path or "/", query, parts.fragment))
    except ValueError:
        return None


def fingerprints(source, title, company, city, expires_at, application_url, origin_url):
    """Require matching title, employer, city, deadline AND a specific URL."""
    fields = [normalize_text(value) for value in (title, company, city)]
    if source == "demo" or not all(fields) or not expires_at:
        return (None, None)

    def fingerprint(url):
        url = matching_url(url)
        if not url:
            return None
        encoded = json.dumps([*fields, expires_at, url], ensure_ascii=False,
                             separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    return fingerprint(application_url), fingerprint(origin_url)
