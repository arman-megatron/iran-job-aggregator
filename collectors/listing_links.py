"""Curated public vacancy links; no network requests or copied descriptions."""
import re
from datetime import date, timedelta
from urllib.parse import urlsplit, unquote

TELEGRAM_CHANNELS = frozenset({
    "forte_openpositions", "ce_job", "biemp", "lianjob", "mondjobs",
    "welinkup", "remotejobs_ir", "sharif_welding", "tonhunt",
})


def listing_link(value):
    """Return (stable identity, canonical direct link, attribution)."""
    if not isinstance(value, str) or len(value) > 2500 or any(
        c.isspace() or ord(c) < 32 or c == "\\" for c in value
    ):
        raise ValueError("Invalid vacancy link")
    parts = urlsplit(value)
    host = parts.hostname
    if (parts.scheme != "https" or parts.username is not None
            or parts.password is not None or parts.port is not None
            or parts.fragment):
        raise ValueError("Expected a direct HTTPS link")
    path = parts.path.rstrip("/")
    if re.search(r"%(?:2f|5c|00|25|3f|23)", path, re.I) or any(
        segment in (".", "..") for segment in unquote(path).split("/")
    ):
        raise ValueError("Invalid vacancy path")
    if host in ("jobinja.ir", "www.jobinja.ir"):
        match = re.fullmatch(r"/companies/([A-Za-z0-9_-]+)/jobs/([A-Za-z0-9]+)(?:/([^/]+))?", path)
        if match:
            return "jobinja:" + match[2], "https://jobinja.ir" + path, "جابینجا"
    if host in ("linkedin.com", "www.linkedin.com", "ir.linkedin.com"):
        match = re.fullmatch(r"/jobs/view/(?:[A-Za-z0-9%-]+-)?([0-9]+)", path)
        if match:
            return "linkedin:job:" + match[1], "https://www.linkedin.com/jobs/view/" + match[1], "لینکدین"
        match = re.fullmatch(r"/feed/update/urn:li:activity:([0-9]+)", path)
        if match:
            return "linkedin:post:" + match[1], "https://www.linkedin.com" + path + "/", "لینکدین"
        match = re.fullmatch(r"/posts/[A-Za-z0-9_%.-]+-activity-([0-9]+)-[A-Za-z0-9_-]+", path)
        if match:
            return "linkedin:post:" + match[1], "https://www.linkedin.com" + path, "لینکدین"
    if host == "t.me":
        match = re.fullmatch(r"/(?:s/)?([A-Za-z0-9_]+)/([1-9][0-9]*)", path)
        if match and match[1].lower() in TELEGRAM_CHANNELS:
            channel = match[1].lower()
            return f"telegram:{channel}:{match[2]}", f"https://t.me/{channel}/{match[2]}", f"تلگرام (@{channel})"
    raise ValueError("Unsupported direct vacancy link")


def parse_curated_links(post):
    if (post.get("forward_origin") or post.get("has_protected_content")
            or post["chat"].get("has_protected_content")):
        raise ValueError("Expected an original intake submission")
    lines = [line.strip() for line in (post.get("text") or "").splitlines() if line.strip()]
    if (not 2 <= len(lines) <= 11 or lines[0] != "Publish: yes"
            or not all(line.startswith("Link: ") for line in lines[1:])):
        raise ValueError("Expected Publish: yes followed by one to ten Link: lines")
    jobs = []
    # Internal freshness window, NOT a deadline stated by the advertiser.
    expiry = (date.today() + timedelta(days=1)).isoformat()
    for line in lines[1:]:
        key, url, _ = listing_link(line.removeprefix("Link: "))
        jobs.append(("curated-link", f"{post['chat']['id']}:{key}",
                     "Link-only vacancy", "", None, expiry, None, url))
    return jobs
