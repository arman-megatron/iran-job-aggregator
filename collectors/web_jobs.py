"""Convert authorized job-detail previews into the existing storage format."""

import json
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, unquote_plus

from collectors.web_page import inspect_page, string_value, validate_page_url


EXCLUDED_DOMAINS = ("jobvision.ir", "irantalent.com")


def canonical_listing_url(value):
    if not isinstance(value, str) or not value.strip() or any(
        c.isspace() or ord(c) < 32 for c in value
    ):
        raise ValueError("A valid listing URL is required.")
    validate_page_url(value)
    parsed = urlsplit(value)
    host = parsed.hostname.lower().rstrip(".")
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host):
        raise ValueError("A public domain name is required.")
    if any(host == domain or host.endswith("." + domain)
           for domain in EXCLUDED_DOMAINS):
        raise ValueError("This source is excluded from the MVP.")
    # Keep meaningful query parameters in their original order and encoding.
    query = "&".join(
        part for part in parsed.query.split("&")
        if not unquote_plus(part.split("=", 1)[0]).lower().startswith("utm_")
    )
    port = parsed.port
    if port not in (None, 80 if parsed.scheme == "http" else 443):
        raise ValueError("Nonstandard web ports are not supported.")
    return urlunsplit((parsed.scheme, host, parsed.path or "/", query, ""))


def normalize_deadline(value):
    if not isinstance(value, str):
        raise ValueError("Missing deadline.")
    try:
        # Keep the calendar date stated by the provider, not a converted
        # UTC date. The existing pipeline operates on whole Gregorian days.
        if len(value) == 10:
            return date.fromisoformat(value).isoformat()
        if len(value) > 10 and value[10] == "T":
            return datetime.fromisoformat(value).date().isoformat()
    except ValueError:
        pass
    raise ValueError("Invalid ISO deadline.")


def normalize_job(record):
    if not isinstance(record, dict):
        raise ValueError("Expected a job object.")
    title = string_value(record.get("title"))
    company = string_value(record.get("company"))
    if not title or not company:
        raise ValueError("Missing title or company.")
    origin = canonical_listing_url(record.get("source_url"))
    source = "web:" + urlsplit(origin).hostname
    deadline = normalize_deadline(record.get("deadline"))
    city = string_value(record.get("city"))
    # The original listing is the destination for readers; no separate
    # direct application URL was supplied by the inspector.
    return (source, origin, title, company, city, deadline, None, origin)


def normalize_records(records):
    if not isinstance(records, list) or not records:
        raise ValueError("Expected a nonempty JSON array of job previews.")
    jobs = []
    skipped = 0
    for record in records:
        try:
            jobs.append(normalize_job(record))
        except ValueError:
            skipped += 1
    return jobs, skipped


def collect_web_json(path):
    # Supports Windows PowerShell UTF-8/UTF-8 BOM exports.
    records = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return normalize_records(records)


def collect_web_url(url, headed=False):
    requested = canonical_listing_url(url)
    records = inspect_page(url, headed=headed)
    if len(records) != 1:
        raise ValueError("Expected exactly one JobPosting on the detail page.")
    final = canonical_listing_url(records[0].get("source_url"))
    if urlsplit(requested).hostname != urlsplit(final).hostname:
        raise ValueError("Redirected to a different source; review permission first.")
    return normalize_records(records)


def current_web_jobs(jobs, db_path, get_pending_jobs):
    """Only select listings in the current authorized input batch."""
    # Match the stored snapshot as well as the URL. A changed or expired
    # input must not make an older queued listing eligible for publication.
    snapshots = {
        (job[2], job[3], job[4], job[5], job[0], job[6], job[7])
        for job in jobs if date.fromisoformat(job[5]) >= date.today()
    }
    sources = sorted({job[0] for job in jobs})
    return [
        row for source in sources
        for row in get_pending_jobs(db_path, source)
        if tuple(row[1:]) in snapshots
    ]
