"""Offline batch inventory or validation of a separate manual source review."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from collectors.listing_links import TELEGRAM_CHANNELS, listing_link

BATCH = Path(__file__).resolve().parents[1] / "editorial" / "batch.json"
SOURCES = ("jobinja", "linkedin:post", *(f"telegram:{name}" for name in sorted(TELEGRAM_CHANNELS)))
REASONS = {"stale", "date_unknown", "duplicate", "out_of_scope", "no_apply",
           "ambiguous", "suspicious", "not_shareable", "inaccessible"}
STATUSES = ("unchecked", "search_only", "blocked", "no_verified", "verified")
MAX_PER_SOURCE = 4
MAX_PER_REVIEW = 12


def coverage(items):
    """Count unique allowed source links, independent of publication status."""
    if not isinstance(items, list) or len(items) > 10:
        raise ValueError("Invalid editorial batch size")
    counts = dict.fromkeys(SOURCES, 0)
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Expected editorial object")
        key, _, _ = listing_link(item.get("link"))
        source = key.rsplit(":", 1)[0]
        if source not in counts:
            raise ValueError("Source outside editorial scope")
        if key not in seen:
            counts[source] += 1
            seen.add(key)
    return counts


def template():
    """Initialize a private one-pass record. No network activity."""
    return {
        "utc_date": datetime.now(timezone.utc).date().isoformat(),
        "sources": {name: {"status": "unchecked", "reviewed": 0, "verified": 0,
                           "rejected": {}} for name in SOURCES},
    }


def review_summary(record):
    """Validate reported outcomes without inferring access from the batch."""
    if not isinstance(record, dict) or set(record) != {"utc_date", "sources"}:
        raise ValueError("Expected one review")
    day, rows = record["utc_date"], record["sources"]
    if not isinstance(day, str) or datetime.strptime(day, "%Y-%m-%d").date().isoformat() != day:
        raise ValueError("Expected an ISO date")
    if day > datetime.now(timezone.utc).date().isoformat():
        raise ValueError("Future review")
    if not isinstance(rows, dict) or set(rows) != set(SOURCES):
        raise ValueError("Expected all approved sources")
    totals = dict.fromkeys(STATUSES, 0)
    reviewed = verified = 0
    for name in SOURCES:
        row = rows[name]
        if not isinstance(row, dict) or set(row) != {"status", "reviewed", "verified", "rejected"}:
            raise ValueError("Invalid row")
        status, rejected = row["status"], row["rejected"]
        if status not in STATUSES or not isinstance(rejected, dict) or set(rejected) - REASONS:
            raise ValueError("Unknown status or reason")
        checked, accepted = row["reviewed"], row["verified"]
        if any(type(n) is not int or n < 0 for n in (checked, accepted, *rejected.values())):
            raise ValueError("Expected nonnegative counts")
        if checked > MAX_PER_SOURCE or checked != accepted + sum(rejected.values()):
            raise ValueError("Inconsistent review counts")
        if (status == "verified") != (accepted > 0) or (
                status in ("unchecked", "search_only", "blocked") and checked):
            raise ValueError("Inconsistent review status")
        totals[status] += 1
        reviewed += checked
        verified += accepted
    if reviewed > MAX_PER_REVIEW:
        raise ValueError("Review limit exceeded")
    return {"utc_date": day, "statuses": totals, "reviewed": reviewed,
            "verified": verified, "sources": rows}


def _unique_keys(pairs):
    # Reject ambiguous records instead of silently taking the last status.
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate review key")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--template", action="store_true", help="Print blank UTC review JSON")
    mode.add_argument("--review", type=Path, help="Validate local review JSON without reading the batch")
    args = parser.parse_args(argv)
    if args.template:
        print(json.dumps(template(), indent=2))
        return
    if args.review:
        try:
            with args.review.open("rb") as stream:
                raw = stream.read(16385)
            if len(raw) > 16384:
                raise ValueError("Oversized review")
            record = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
            summary = review_summary(record)
        except (OSError, ValueError, RecursionError):
            parser.exit(1, "Invalid or inaccessible review. See docs/editorial-source-playbook.md.\n")
        print(json.dumps(summary, indent=2))
        return
    try:
        counts = coverage(json.loads(BATCH.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        raise SystemExit("Cannot read batch or unsupported editorial link") from None
    print("Batch inventory only. Source checks and publication status are unknown.")
    for source, count in counts.items():
        print(f"{source}: {count} unique links" if count else f"{source}: absent from batch")


if __name__ == "__main__":
    main()
